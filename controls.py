import ctypes as ct
import faulthandler
from ctypes import wintypes as wt
import math
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import traceback
import webbrowser
import winsound

if __name__ == "__main__" and "--bundle-check" in sys.argv:
    bundle_check_log = os.environ.get("GTA_BUNDLE_CHECK_LOG")
    if bundle_check_log:
        sys.stderr = open(bundle_check_log, "w", encoding="utf-8", buffering=1)
        sys.stderr.write("The frozen Python entry point started.\n")

from app_updates import APP_VERSION, find_update, release_url
from control_reference import DEFAULT_BINDINGS, add_control_reference
from i18n import LANGUAGE_NAMES, Language
from key_bindings import (
    KeyBindings, MODE_KEY, MOUSE_LEFT_CODE, MOUSE_MIDDLE_CODE, MOUSE_RIGHT_CODE,
    SHORTCUTS, TOGGLE_KEY, key_name, normalize,
)
from profile import GAME_KEYS, MOUSE_RIGHT, make_report
from settings_storage import MAX_SENSITIVITY, MIN_SENSITIVITY, ProfileStore, load_preferences, write_json
from vgamepad import VDS4Gamepad


user32 = ct.WinDLL("user32", use_last_error=True)
kernel32 = ct.WinDLL("kernel32", use_last_error=True)
winmm = ct.WinDLL("winmm")
LRESULT = ct.c_ssize_t
HOOKPROC = ct.WINFUNCTYPE(LRESULT, ct.c_int, wt.WPARAM, wt.LPARAM)
WNDPROC = ct.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

WM_INPUTLANGCHANGE = 0x0051
WM_INPUT = 0x00FF
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
VK_ALT, VK_WIN_LEFT, VK_WIN_RIGHT = 0x12, 0x5B, 0x5C
CTRL_KEYS = {0x11, 0xA2, 0xA3}
MOVEMENT_KEYS = {ord(key) for key in "WASD"}
MOUSE_BUTTONS = {
    0x0201: (MOUSE_LEFT_CODE, True), 0x0202: (MOUSE_LEFT_CODE, False),
    0x0204: (MOUSE_RIGHT_CODE, True), 0x0205: (MOUSE_RIGHT_CODE, False),
    0x0207: (MOUSE_MIDDLE_CODE, True), 0x0208: (MOUSE_MIDDLE_CODE, False),
}
CHIAKI_EXECUTABLES = {"chiaki.exe", "chiaki-ng.exe"}
APP_DATA = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "GTA-Chiaki-Controls"
PULSE_SECONDS = 0.045
MOVEMENT_PULSE_SECONDS = 0.034
TICK_SECONDS = 0.005


class KeyboardEvent(ct.Structure):
    _fields_ = [
        ("key", wt.DWORD), ("scan", wt.DWORD), ("flags", wt.DWORD),
        ("time", wt.DWORD), ("extra", ct.c_size_t),
    ]


class RawDevice(ct.Structure):
    _fields_ = [
        ("page", wt.USHORT), ("usage", wt.USHORT),
        ("flags", wt.DWORD), ("target", wt.HWND),
    ]


class RawHeader(ct.Structure):
    _fields_ = [
        ("kind", wt.DWORD), ("size", wt.DWORD),
        ("device", wt.HANDLE), ("param", wt.WPARAM),
    ]


class RawMouse(ct.Structure):
    _fields_ = [
        ("flags", wt.USHORT), ("buttons", wt.ULONG), ("raw_buttons", wt.ULONG),
        ("x", wt.LONG), ("y", wt.LONG), ("extra", wt.ULONG),
    ]


def bind(dll, name, restype, *argtypes):
    fn = getattr(dll, name)
    fn.restype = restype
    fn.argtypes = argtypes
    return fn


foreground_window = bind(user32, "GetForegroundWindow", wt.HWND)
window_pid = bind(user32, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ct.POINTER(wt.DWORD))
async_key = bind(user32, "GetAsyncKeyState", ct.c_short, ct.c_int)
set_hook = bind(user32, "SetWindowsHookExW", wt.HHOOK, ct.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD)
next_hook = bind(user32, "CallNextHookEx", LRESULT, wt.HHOOK, ct.c_int, wt.WPARAM, wt.LPARAM)
unset_hook = bind(user32, "UnhookWindowsHookEx", wt.BOOL, wt.HHOOK)
clip_cursor = bind(user32, "ClipCursor", wt.BOOL, ct.POINTER(wt.RECT))
client_rect = bind(user32, "GetClientRect", wt.BOOL, wt.HWND, ct.POINTER(wt.RECT))
point_to_screen = bind(user32, "ClientToScreen", wt.BOOL, wt.HWND, ct.POINTER(wt.POINT))
set_window_proc = bind(user32, "SetWindowLongPtrW", ct.c_void_p, wt.HWND, ct.c_int, ct.c_void_p)
call_window_proc = bind(user32, "CallWindowProcW", LRESULT, ct.c_void_p, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
register_raw = bind(user32, "RegisterRawInputDevices", wt.BOOL, ct.POINTER(RawDevice), wt.UINT, wt.UINT)
get_raw = bind(user32, "GetRawInputData", wt.UINT, wt.HANDLE, wt.UINT, ct.c_void_p, ct.POINTER(wt.UINT), wt.UINT)
get_module = bind(kernel32, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)
open_process = bind(kernel32, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
process_path = bind(kernel32, "QueryFullProcessImageNameW", wt.BOOL, wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD))
close_handle = bind(kernel32, "CloseHandle", wt.BOOL, wt.HANDLE)
create_mutex = bind(kernel32, "CreateMutexW", wt.HANDLE, ct.c_void_p, wt.BOOL, wt.LPCWSTR)


def is_chiaki(hwnd):
    pid = wt.DWORD()
    window_pid(hwnd, ct.byref(pid))
    process = open_process(0x1000, False, pid.value)
    if not process:
        return False
    try:
        path = ct.create_unicode_buffer(1024)
        size = wt.DWORD(len(path))
        if not process_path(process, 0, path, ct.byref(size)):
            return False
        return Path(path.value).name.casefold() in CHIAKI_EXECUTABLES
    finally:
        close_handle(process)


def stick_axis(value):
    return round((max(-1.0, min(1.0, value)) + 1.0) * 127.5)


def mouse_stick(dx, dy, interval, sensitivity, aiming):
    distance = math.hypot(dx, dy)
    if distance == 0:
        return 0.0, 0.0
    speed = distance / max(interval, TICK_SECONDS)
    gain = sensitivity * (0.62 if aiming else 1.0)
    strength = min(1.0, 0.11 + 0.89 * (speed * gain / 4300.0) ** 0.85)
    return dx / distance * strength, dy / distance * strength


def button_values(held, pulses, now):
    expired = [button for button, deadline in pulses.items() if deadline <= now]
    for button in expired:
        del pulses[button]
    return held | pulses.keys()


class Mapper:
    def __init__(self, root, language=None, *, data_dir=APP_DATA, legacy_bindings=None):
        self.root = root
        self.data_dir = data_dir
        self.language = language if language is not None else Language(data_dir / "language.txt")
        self.layout_changed = False
        self.preferences_path = data_dir / "settings.json"
        self.saved_preferences = load_preferences(self.preferences_path)
        self.profiles = ProfileStore(data_dir / "profiles")
        current_bindings = data_dir / "bindings.json"
        if current_bindings.exists() or legacy_bindings is None:
            legacy_bindings = current_bindings
        self.profile_name, self.bindings = self.open_current_profile(legacy_bindings)
        self.sensitivity_job = None
        self.gamepad = None
        self.enabled = False
        self.driving = False
        self.game_window = None
        self.last_foreground = None
        self.keys = set()
        self.key_pulses = {}
        self.hotkeys = set()
        self.toggle_requested = False
        self.mode_requested = False
        self.ctrl_start = None
        self.ctrl_used = False
        self.dx = self.dy = 0
        self.last_motion = 0.0
        self.look_x = self.look_y = 0.0
        self.last_tick = time.perf_counter()
        self.last_report = None
        self.hook_handles = []
        self.old_proc = None
        self.raw_buffer = ct.create_string_buffer(96)
        self.key_proc = HOOKPROC(self.on_keyboard)
        self.mouse_proc = HOOKPROC(self.on_mouse)
        self.win_proc = WNDPROC(self.on_window)

        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        padding = 18
        frame = ttk.Frame(root, padding=padding)
        frame.grid(sticky="nsew")
        self.status = tk.StringVar(master=root)
        self.sensitivity = tk.DoubleVar(master=root, value=self.bindings.sensitivity)
        self.view = tk.StringVar(master=root, value=self.saved_preferences["view"])
        frame.columnconfigure(0, weight=1)

        localized = self.language.label
        header = ttk.Frame(frame)
        header.grid(sticky="ew")
        localized(ttk.Label(header, font=("Segoe UI", 16, "bold")), "Controles de GTA VI").pack(side="left")
        ttk.Label(header, textvariable=self.status, font=("Segoe UI", 10, "bold")).pack(side="right")
        self.activate_hint = ttk.Label(frame)
        self.activate_hint.grid(sticky="w", pady=(6, 2))
        self.mode_hint = ttk.Label(frame)
        self.mode_hint.grid(sticky="w")
        localized(ttk.Label(frame), "Doble clic o F2 para cambiar una asignación.").grid(sticky="w", pady=(4, 0))

        language_row = ttk.Frame(frame)
        language_row.grid(sticky="ew", pady=(8, 0))
        localized(ttk.Label(language_row), "Idioma").pack(side="left", padx=(0, 10))
        self.language_picker = ttk.Combobox(
            language_row, values=tuple(LANGUAGE_NAMES.values()), state="readonly", width=12
        )
        self.language_picker.set(LANGUAGE_NAMES[self.language.code])
        self.language_picker.pack(side="left")
        self.language_picker.bind("<<ComboboxSelected>>", self.select_language)
        localized(ttk.Label(language_row), "Hecho por @Soffizlly").pack(side="right")

        profile_row = ttk.Frame(frame)
        profile_row.grid(sticky="ew", pady=(10, 2))
        localized(ttk.Label(profile_row), "Perfil").pack(side="left", padx=(0, 10))
        self.profile_picker = ttk.Combobox(profile_row, state="readonly", width=23)
        self.profile_picker.pack(side="left", padx=(0, 8), fill="x", expand=True)
        self.profile_picker.bind("<<ComboboxSelected>>", self.select_profile)
        for label, command in (
            ("Nuevo", self.new_profile), ("Importar", self.import_profile), ("Exportar", self.export_profile),
        ):
            localized(ttk.Button(profile_row, command=command), label).pack(side="left", padx=(0, 4))
        self.refresh_profiles()

        reference, extra_table_height, self.refresh_reference = add_control_reference(
            frame, lambda: self.bindings, self.language, self.view, on_saved=self.refresh_shortcuts,
        )
        localized(ttk.Label(frame), "Las acciones varían según el esquema de mando de GTA VI.").grid(sticky="w")

        footer = ttk.Frame(frame)
        footer.grid(sticky="ew", pady=(12, 0))
        localized(ttk.Label(footer), "Sensibilidad del mouse").pack(side="left")
        ttk.Scale(
            footer, from_=MIN_SENSITIVITY, to=MAX_SENSITIVITY, variable=self.sensitivity, length=160,
        ).pack(side="left", padx=10)
        localized(ttk.Button(footer, command=self.close), "Cerrar").pack(side="right")
        self.update_button = localized(
            ttk.Button(footer, command=self.check_for_updates), "Buscar actualizaciones",
        )
        self.update_button.pack(side="right", padx=(0, 8))
        self.sensitivity.trace_add("write", self.schedule_sensitivity_save)
        self.view.trace_add("write", self.save_view)

        def update_minimum():
            root.update_idletasks()
            fixed_width = max(widget.winfo_reqwidth() for widget in frame.winfo_children() if widget is not reference)
            root.minsize(fixed_width + 2 * padding, root.winfo_reqheight() - extra_table_height)

        root.protocol("WM_DELETE_WINDOW", self.close)
        self.update_status()
        self.refresh_shortcuts()
        self.language.on_change(self.update_status)
        self.language.on_change(self.refresh_shortcuts)
        update_minimum()
        self.language.on_change(update_minimum)
        screen_width = max(root.minsize()[0], root.winfo_screenwidth() - 48)
        screen_height = max(root.minsize()[1], root.winfo_screenheight() - 72)
        root.geometry(f"{min(root.winfo_reqwidth(), screen_width)}x{min(root.winfo_reqheight(), screen_height)}")
        self.hwnd = root.winfo_id()

    def open_current_profile(self, legacy_bindings):
        selected = self.saved_preferences["profile"]
        default = self.profiles.default_name
        name = default
        if selected != default:
            try:
                return selected, KeyBindings(self.profiles.path(selected), DEFAULT_BINDINGS)
            except (OSError, ValueError):
                pass
        try:
            bindings = KeyBindings(
                self.profiles.path(default), DEFAULT_BINDINGS, legacy_path=legacy_bindings,
                legacy_sensitivity=self.saved_preferences["sensitivity"],
            )
        except ValueError:
            existing = {name.casefold() for name in self.profiles.names()}
            number = 1
            name = "Recovered"
            while name.casefold() in existing:
                number += 1
                name = f"Recovered {number}"
            bindings = KeyBindings(
                self.profiles.path(name), DEFAULT_BINDINGS, legacy_path=legacy_bindings,
                legacy_sensitivity=self.saved_preferences["sensitivity"],
            )
        if name != selected:
            self.save_preference("profile", name)
            self.root.after_idle(lambda: self.show_error("No se pudo abrir el perfil anterior."))
        return name, bindings

    def save_preference(self, key, value):
        preferences = {**self.saved_preferences, key: value}
        write_json(self.preferences_path, preferences)
        self.saved_preferences = preferences

    def save_view(self, *_):
        view = self.view.get()
        if view != self.saved_preferences["view"]:
            try:
                self.save_preference("view", view)
            except OSError:
                self.view.set(self.saved_preferences["view"])
                self.show_error("No se pudieron guardar los ajustes.")

    def schedule_sensitivity_save(self, *_):
        if self.sensitivity_job is not None:
            self.root.after_cancel(self.sensitivity_job)
            self.sensitivity_job = None
        if self.sensitivity.get() != self.bindings.sensitivity:
            self.sensitivity_job = self.root.after(180, self.save_sensitivity)

    def save_sensitivity(self):
        if self.sensitivity_job is not None:
            self.root.after_cancel(self.sensitivity_job)
            self.sensitivity_job = None
        try:
            self.bindings.set_sensitivity(self.sensitivity.get())
        except OSError:
            self.show_error("No se pudieron guardar los ajustes.")
            return False
        return True

    def refresh_shortcuts(self):
        text = self.language.text
        self.activate_hint.configure(text=text(
            "Con chiaki-ng al frente, pulsa {key} para activar o pausar el perfil.",
            key=key_name(self.bindings.physical(SHORTCUTS, TOGGLE_KEY), text),
        ))
        self.mode_hint.configure(text=text(
            "{key} alterna entre a pie y conducción · Alt+Tab libera el mouse",
            key=key_name(self.bindings.physical(SHORTCUTS, MODE_KEY), text),
        ))

    def show_error(self, message):
        text = self.language.text
        messagebox.showerror(text("GTA · Teclado y mouse"), text(message), parent=self.root)

    def refresh_profiles(self):
        self.profile_picker.configure(values=self.profiles.names())
        self.profile_picker.set(self.profile_name)

    def use_profile(self, name):
        bindings = KeyBindings(self.profiles.path(name), DEFAULT_BINDINGS)
        self.save_preference("profile", name)
        self.set_enabled(False)
        self.toggle_requested = self.mode_requested = False
        self.bindings = bindings
        self.profile_name = name
        self.sensitivity.set(bindings.sensitivity)
        self.refresh_shortcuts()
        self.refresh_reference()

    def select_profile(self, _event=None):
        name = self.profile_picker.get()
        if name == self.profile_name:
            return
        try:
            if self.save_sensitivity():
                self.use_profile(name)
        except (OSError, ValueError):
            self.show_error("No se pudo abrir el perfil.")
        finally:
            self.refresh_profiles()

    def add_profile(self, source, initial_name=""):
        text = self.language.text
        while (name := simpledialog.askstring(
            text("Perfil"), text("Nombre del perfil"), initialvalue=initial_name, parent=self.root,
        )) is not None:
            try:
                destination = self.profiles.create(name.strip(), source=source)
            except FileExistsError:
                self.show_error("Ya existe un perfil con ese nombre.")
            except ValueError:
                self.show_error("Escribe un nombre válido para el perfil.")
            except OSError:
                self.show_error("No se pudo guardar el perfil.")
                return
            else:
                try:
                    self.use_profile(destination.stem)
                except (OSError, ValueError):
                    self.show_error("No se pudo abrir el perfil.")
                self.refresh_profiles()
                return
            initial_name = name

    def new_profile(self):
        if self.save_sensitivity():
            self.add_profile(self.bindings.snapshot())

    def import_profile(self):
        text = self.language.text
        filename = filedialog.askopenfilename(
            parent=self.root, title=text("Importar perfil"), filetypes=[(text("Perfil GTA"), "*.gtk")],
        )
        if not filename or not self.save_sensitivity():
            return
        source = Path(filename)
        try:
            profile = KeyBindings(source, DEFAULT_BINDINGS).snapshot()
        except (OSError, ValueError):
            self.show_error("No se pudo importar este archivo .gtk.")
            return
        self.add_profile(profile, initial_name=source.stem)

    def export_profile(self):
        if not self.save_sensitivity():
            return
        text = self.language.text
        filename = filedialog.asksaveasfilename(
            parent=self.root, title=text("Exportar perfil"), defaultextension=".gtk",
            initialfile=self.profile_name + ".gtk", filetypes=[(text("Perfil GTA"), "*.gtk")],
        )
        if filename:
            try:
                self.profiles.export(self.bindings.path, Path(filename))
            except (OSError, ValueError):
                self.show_error("No se pudo exportar el perfil.")

    def check_for_updates(self):
        self.update_button.state(["disabled"])
        result = SimpleQueue()

        def check():
            try:
                result.put((True, find_update()))
            except (OSError, ValueError):
                result.put((False, None))

        def show_result():
            try:
                ok, tag = result.get_nowait()
            except Empty:
                self.root.after(100, show_result)
                return
            self.update_button.state(["!disabled"])
            text = self.language.text
            title = text("Buscar actualizaciones")
            if not ok:
                messagebox.showerror(
                    title, text("No se pudo consultar GitHub. Inténtalo de nuevo."), parent=self.root,
                )
            elif tag is None:
                messagebox.showinfo(
                    title, text("Ya tienes la versión {version} al día.", version=APP_VERSION), parent=self.root,
                )
            elif messagebox.askyesno(
                title, text("Está disponible la versión {version}. ¿Abrir la descarga en GitHub?", version=tag),
                parent=self.root,
            ):
                webbrowser.open(release_url(tag))

        Thread(target=check, daemon=True).start()
        self.root.after(100, show_result)

    def select_language(self, _event=None):
        selection = self.language_picker.current()
        if selection < 0:
            return
        try:
            self.language.select(tuple(LANGUAGE_NAMES)[selection])
        except OSError:
            self.language_picker.set(LANGUAGE_NAMES[self.language.code])
            text = self.language.text
            messagebox.showerror(text("GTA · Teclado y mouse"), text("No se pudo guardar el idioma."), parent=self.root)

    def update_status(self):
        mode = ("Conducción" if self.driving else "A pie") if self.enabled else "Pausado"
        text = self.language.text
        self.status.set(text(mode))
        self.root.title(text("GTA · Teclado y mouse — {mode}", mode=text(mode)))

    def start(self):
        self.old_proc = set_window_proc(self.hwnd, -4, ct.cast(self.win_proc, ct.c_void_p))
        if not self.old_proc:
            raise ct.WinError(ct.get_last_error())
        mouse = RawDevice(1, 2, 0x100, self.hwnd)
        if not register_raw(ct.byref(mouse), 1, ct.sizeof(mouse)):
            raise ct.WinError(ct.get_last_error())
        module = get_module(None)
        for kind, callback in ((13, self.key_proc), (14, self.mouse_proc)):
            hook = set_hook(kind, callback, module, 0)
            if not hook:
                raise ct.WinError(ct.get_last_error())
            self.hook_handles.append(hook)
        winmm.timeBeginPeriod(1)
        self.root.after(5, self.tick)

    def target(self):
        hwnd = foreground_window()
        if hwnd != self.last_foreground:
            self.last_foreground = hwnd
            self.game_window = hwnd if hwnd and is_chiaki(hwnd) else None
        return self.game_window

    def set_enabled(self, enabled, hwnd=None):
        if enabled:
            bounds = wt.RECT()
            if not hwnd or not client_rect(hwnd, ct.byref(bounds)):
                return
            center = wt.POINT((bounds.left + bounds.right) // 2, (bounds.top + bounds.bottom) // 2)
            if not point_to_screen(hwnd, ct.byref(center)):
                return
            box = wt.RECT(center.x, center.y, center.x + 1, center.y + 1)
            if not clip_cursor(ct.byref(box)):
                return
            try:
                if self.gamepad is None:
                    self.gamepad = VDS4Gamepad()
            except Exception as error:
                clip_cursor(None)
                self.root.after_idle(lambda detail=str(error): self.fail(detail))
                return
            self.enabled = True
        elif self.enabled:
            self.enabled = False
            clip_cursor(None)
            self.keys.clear()
            self.key_pulses.clear()
            self.ctrl_start = None
            self.ctrl_used = False
            self.dx = self.dy = 0
            self.look_x = self.look_y = 0.0
            self.last_motion = 0.0
            self.last_report = None
            if self.gamepad:
                self.gamepad.reset()
                self.gamepad.update()
        self.update_status()

    def on_keyboard(self, code, message, data):
        if code < 0:
            return next_hook(None, code, message, data)
        event = ct.cast(data, ct.POINTER(KeyboardEvent)).contents
        key = event.key
        down = message in (WM_KEYDOWN, WM_SYSKEYDOWN)
        if key in self.hotkeys:
            if not down:
                self.hotkeys.remove(key)
            return 1
        target = self.target()
        if not target:
            return next_hook(None, code, message, data)
        if async_key(VK_ALT) < 0 or async_key(VK_WIN_LEFT) < 0 or async_key(VK_WIN_RIGHT) < 0:
            return next_hook(None, code, message, data)
        physical = normalize(key)
        if physical == self.bindings.physical(SHORTCUTS, TOGGLE_KEY) and down and not any(
            async_key(ctrl) < 0 for ctrl in CTRL_KEYS
        ):
            self.hotkeys.add(key)
            self.toggle_requested = True
            return 1
        if not self.enabled:
            return next_hook(None, code, message, data)
        now = time.perf_counter()
        if key in CTRL_KEYS:
            if down and self.ctrl_start is None:
                self.ctrl_start = now
                self.ctrl_used = False
            elif not down and self.ctrl_start is not None:
                if not self.ctrl_used:
                    self.key_pulses[0x11] = now + PULSE_SECONDS
                self.ctrl_start = None
            return next_hook(None, code, message, data)
        if self.ctrl_start is not None and down:
            self.ctrl_used = True
            return next_hook(None, code, message, data)
        if physical == self.bindings.physical(SHORTCUTS, MODE_KEY) and down:
            self.hotkeys.add(key)
            self.mode_requested = True
            return 1
        mapped = self.bindings.lookup(key, self.driving)
        if mapped is None:
            # Keep Chiaki from also applying its built-in mapping for an old key.
            return 1 if key in GAME_KEYS else next_hook(None, code, message, data)
        self.record_input(key, mapped, down, now)
        return 1

    def record_input(self, physical, mapped, down, now):
        if down:
            if physical not in self.keys:
                # Let a brief tap reach Chiaki across at least one game frame.
                pulse = MOVEMENT_PULSE_SECONDS if mapped in MOVEMENT_KEYS else PULSE_SECONDS
                self.key_pulses[physical] = now + pulse
            self.keys.add(physical)
        else:
            self.keys.discard(physical)

    def on_mouse(self, code, message, data):
        if code < 0 or not self.enabled or not self.target():
            return next_hook(None, code, message, data)
        binding = MOUSE_BUTTONS.get(message)
        if binding is not None:
            button, down = binding
            if (mapped := self.bindings.lookup(button, self.driving)) is not None:
                self.record_input(button, mapped, down, time.perf_counter())
            return 1
        # Suppress wheel inside the game so Chiaki cannot send a duplicate touch gesture.
        if message in (0x020A, 0x020E):
            return 1
        return next_hook(None, code, message, data)

    def on_window(self, hwnd, message, wparam, lparam):
        if message == WM_INPUTLANGCHANGE:
            self.layout_changed = True
        if message == WM_INPUT and self.enabled and self.target():
            bytes_available = wt.UINT(ct.sizeof(self.raw_buffer))
            received = get_raw(lparam, 0x10000003, self.raw_buffer, ct.byref(bytes_available), ct.sizeof(RawHeader))
            if ct.sizeof(RawHeader) + ct.sizeof(RawMouse) <= received <= ct.sizeof(self.raw_buffer):
                header = RawHeader.from_buffer(self.raw_buffer)
                raw = RawMouse.from_buffer(self.raw_buffer, ct.sizeof(RawHeader))
                if header.kind == 0 and not (raw.flags & 1) and (raw.x or raw.y):
                    self.dx += raw.x
                    self.dy += raw.y
                    self.last_motion = time.perf_counter()
        return call_window_proc(self.old_proc, hwnd, message, wparam, lparam)

    def tick(self):
        try:
            if self.layout_changed:
                self.layout_changed = False
                self.refresh_reference()
                self.refresh_shortcuts()
            target = self.target()
            if self.enabled and not target:
                self.set_enabled(False)
            if self.toggle_requested:
                self.toggle_requested = False
                if target:
                    self.set_enabled(not self.enabled, target)
                    winsound.MessageBeep()
            if self.mode_requested:
                self.mode_requested = False
                if self.enabled:
                    self.driving = not self.driving
                    self.keys.clear()
                    self.key_pulses.clear()
                    self.update_status()
                    winsound.MessageBeep(winsound.MB_ICONASTERISK if self.driving else winsound.MB_OK)
            now = time.perf_counter()
            interval = now - self.last_tick
            self.last_tick = now
            if self.enabled:
                held = button_values(self.keys, self.key_pulses, now)
                if self.ctrl_start is not None and not self.ctrl_used and now - self.ctrl_start > 0.07:
                    held.add(0x11)
                keys, mouse = self.bindings.translate(held, self.driving)
                if self.dx or self.dy:
                    self.look_x, self.look_y = mouse_stick(
                        self.dx, self.dy, interval, self.sensitivity.get(), MOUSE_RIGHT in mouse
                    )
                elif now - self.last_motion > 0.009:
                    self.look_x = self.look_y = 0.0
                self.dx = self.dy = 0
                lx, ly, lt, rt, buttons, touch, ps = make_report(keys, mouse, self.driving)
                values = (
                    stick_axis(lx), stick_axis(-ly), stick_axis(self.look_x), stick_axis(self.look_y),
                    round(255 * lt), round(255 * rt), buttons, (2 if touch else 0) | (1 if ps else 0),
                )
                if values != self.last_report:
                    report = self.gamepad.report
                    (report.bThumbLX, report.bThumbLY, report.bThumbRX, report.bThumbRY,
                     report.bTriggerL, report.bTriggerR, report.wButtons, report.bSpecial) = values
                    self.gamepad.update()
                    self.last_report = values
            self.root.after(5, self.tick)
        except Exception:
            self.fail(traceback.format_exc())

    def clean_up(self):
        if self.enabled:
            clip_cursor(None)
            self.enabled = False
        for hook in self.hook_handles:
            unset_hook(hook)
        self.hook_handles.clear()
        if self.old_proc:
            mouse = RawDevice(1, 2, 1, None)
            register_raw(ct.byref(mouse), 1, ct.sizeof(mouse))
            set_window_proc(self.hwnd, -4, self.old_proc)
            self.old_proc = None
        winmm.timeEndPeriod(1)
        if self.gamepad:
            pad, self.gamepad = self.gamepad, None
            pad.reset()
            try:
                pad.update()
            except Exception:
                pass

    def close(self):
        if self.save_sensitivity():
            self.clean_up()
            self.root.destroy()

    def fail(self, detail):
        self.clean_up()
        (self.data_dir / "error.log").write_text(detail, encoding="utf-8")
        text = self.language.text
        messagebox.showerror(
            text("GTA · Teclado y mouse"),
            text("No se pudo iniciar o continuar el mando virtual. Revisa error.log."),
            parent=self.root,
        )
        self.root.destroy()


def self_test():
    assert stick_axis(0) == 128
    assert mouse_stick(0, 0, TICK_SECONDS, 1, False) == (0, 0)
    x, y = mouse_stick(4, -3, TICK_SECONDS, 1, False)
    assert 0 < x < 1 and -1 < y < 0
    assert mouse_stick(4, -3, TICK_SECONDS, 1, True)[0] < x
    assert make_report({ord("W")}, set(), False)[:4] == (0, 1, 0, 0)
    assert make_report({ord("W")}, set(), True)[:4] == (0, 0, 0, 1)
    assert ct.sizeof(RawHeader) == 24 and ct.sizeof(RawMouse) == 24
    pad = VDS4Gamepad()
    pad.reset()
    pad.update()
    del pad
    print("Verified movement, camera math, and neutral DualShock 4 report through ViGEmBus.")


def bundle_check():
    """Verify Tk initialization without hooking input or attaching a controller."""
    if APP_VERSION == "development":
        raise RuntimeError("The application version is missing or invalid.")
    with TemporaryDirectory() as directory:
        data_dir = Path(directory)
        root = tk.Tk()
        try:
            root.withdraw()
            for code in LANGUAGE_NAMES:
                Mapper(root, Language(data_dir / "language.txt", selected=code), data_dir=data_dir)
                root.update_idletasks()
                for child in root.winfo_children():
                    child.destroy()
        finally:
            root.destroy()


def main():
    if "--bundle-check" in sys.argv:
        bundle_check()
        return
    if "--self-test" in sys.argv:
        self_test()
        return
    language = Language(APP_DATA / "language.txt")
    text = language.text
    lease = create_mutex(None, False, "Local\\ChiakiGTAKeyboardMouse")
    if not lease or ct.get_last_error() == 183:
        messagebox.showinfo(
            text("GTA · Teclado y mouse"), text("La aplicación ya está abierta.")
        )
        if lease:
            close_handle(lease)
        return
    root = tk.Tk()
    legacy_bindings = APP_DATA.with_name("Chiaki GTA Controls") / "bindings.json"
    try:
        try:
            mapper = Mapper(root, language, legacy_bindings=legacy_bindings)
        except (OSError, ValueError) as error:
            messagebox.showerror(
                text("GTA · Teclado y mouse"), text("No se pudieron abrir los perfiles.\n{error}", error=error),
                parent=root,
            )
            root.destroy()
            return
        try:
            mapper.start()
            root.mainloop()
        except Exception:
            mapper.fail(traceback.format_exc())
    finally:
        close_handle(lease)


if __name__ == "__main__":
    if "--self-test" in sys.argv or "--bundle-check" in sys.argv:
        main()
    else:
        try:
            APP_DATA.mkdir(parents=True, exist_ok=True)
            diagnostic = (APP_DATA / "diagnostico.log").open("w", encoding="utf-8")
        except OSError as error:
            text = Language(APP_DATA / "language.txt").text
            messagebox.showerror(
                text("GTA · Teclado y mouse"),
                text("No se pudo abrir {APP_DATA}.\n{error}", APP_DATA=APP_DATA, error=error),
            )
            raise SystemExit(1)
        with diagnostic:
            faulthandler.enable(diagnostic)
            main()
