"""Persist Windows keyboard and mouse assignments for the GTA controller profile."""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path

from settings_storage import (
    DEFAULT_SENSITIVITY, profile_document, read_profile, valid_sensitivity, write_json,
)


SHARED = "Ambos modos"
FOOT = "A pie"
DRIVE = "Conducción"
SHORTCUTS = "Atajos"
TOGGLE_KEY = 0x77
MODE_KEY = 0x78
MOUSE_LEFT_CODE = 0x101
MOUSE_RIGHT_CODE = 0x102
MOUSE_MIDDLE_CODE = 0x103

_SCOPES = (SHARED, FOOT, DRIVE, SHORTCUTS)
_ALL_MODE_SCOPES = {SHARED, SHORTCUTS}
_MOUSE_CODES = {MOUSE_LEFT_CODE, MOUSE_RIGHT_CODE, MOUSE_MIDDLE_CODE}
_UNSUPPORTED_SHORTCUTS = _MOUSE_CODES | {0x11}
_NORMALIZED_KEYS = {0xA0: 0x10, 0xA1: 0x10, 0xA2: 0x11, 0xA3: 0x11}
_KEY_NAMES = {
    0x08: "Retroceso",
    0x09: "Tab",
    0x0D: "Enter",
    0x10: "Mayús",
    0x11: "Ctrl",
    0x13: "Pausa",
    0x14: "Bloq Mayús",
    0x1B: "Esc",
    0x20: "Espacio",
    0x21: "Re Pág",
    0x22: "Av Pág",
    0x23: "Fin",
    0x24: "Inicio (Home)",
    0x25: "Flecha izquierda",
    0x26: "Flecha arriba",
    0x27: "Flecha derecha",
    0x28: "Flecha abajo",
    0x2D: "Insert",
    0x2E: "Supr",
    0x6A: "Num *",
    0x6B: "Num +",
    0x6C: "Num separador",
    0x6D: "Num −",
    0x6E: "Num decimal",
    0x6F: "Num /",
    MOUSE_LEFT_CODE: "Clic izquierdo",
    MOUSE_RIGHT_CODE: "Clic derecho",
    MOUSE_MIDDLE_CODE: "Clic central",
}
_OEM_KEYS = {*range(0xBA, 0xC1), *range(0xDB, 0xE0), 0xE2}
_SUPPORTED_KEYS = {
    *_KEY_NAMES,
    *range(0x30, 0x3A),
    *range(0x41, 0x5B),
    *range(0x60, 0x6A),
    *range(0x70, 0x88),
    *_OEM_KEYS,
}


def normalize(physical: int) -> int:
    """Treat either Shift or either Ctrl key as the same assignment."""
    return _NORMALIZED_KEYS.get(physical, physical)


def is_bindable(physical: int, scope: str = SHARED) -> bool:
    if type(physical) is not int:
        return False
    key = normalize(physical)
    return key in _SUPPORTED_KEYS and (scope != SHORTCUTS or key not in _UNSUPPORTED_SHORTCUTS)


if os.name == "nt":
    _user32 = ctypes.WinDLL("user32")
    _keyboard_layout = _user32.GetKeyboardLayout
    _keyboard_layout.argtypes = (wintypes.DWORD,)
    _keyboard_layout.restype = wintypes.HANDLE
    _map_virtual_key = _user32.MapVirtualKeyExW
    _map_virtual_key.argtypes = (wintypes.UINT, wintypes.UINT, wintypes.HANDLE)
    _map_virtual_key.restype = wintypes.UINT
    _to_unicode = _user32.ToUnicodeEx
    _to_unicode.argtypes = (
        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte), wintypes.LPWSTR,
        ctypes.c_int, wintypes.UINT, wintypes.HANDLE,
    )
    _to_unicode.restype = ctypes.c_int


def _input_character(physical):
    if os.name != "nt":
        return ""
    layout = _keyboard_layout(0)
    scan_code = _map_virtual_key(physical, 0, layout)
    state = (ctypes.c_ubyte * 256)()
    buffer = ctypes.create_unicode_buffer(8)
    # Use the unmodified key and avoid altering Windows' dead-key state.
    count = _to_unicode(physical, scan_code, state, buffer, len(buffer), 0x04, layout)
    if count and buffer.value.isprintable():
        character = buffer.value
        return character.upper() if len(character.upper()) == 1 else character
    return ""


def key_name(physical: int, translate=None) -> str:
    physical = normalize(physical)
    if physical in _KEY_NAMES:
        name = _KEY_NAMES[physical]
        return translate(name) if translate else name
    if 0x30 <= physical <= 0x39 or 0x41 <= physical <= 0x5A:
        return _input_character(physical) or chr(physical)
    if 0x60 <= physical <= 0x69:
        return f"Num {physical - 0x60}"
    if 0x70 <= physical <= 0x87:
        return f"F{physical - 0x6F}"
    if physical in _OEM_KEYS:
        character = _input_character(physical)
        if character:
            return character
    if translate:
        return translate("Tecla 0x{physical:02X}", physical=physical)
    return f"Tecla 0x{physical:02X}"


class KeyBindings:
    def __init__(
        self, path: str | Path, defaults: dict[str, set[int]], *,
        legacy_path: Path | None = None, legacy_sensitivity: float = DEFAULT_SENSITIVITY,
    ):
        self.path = Path(path)
        self._defaults = {
            scope: {key: normalize(key) for key in sorted(defaults.get(scope, ()))}
            for scope in _SCOPES
        }
        self._defaults[SHORTCUTS] = {TOGGLE_KEY: TOGGLE_KEY, MODE_KEY: MODE_KEY}
        self.sensitivity = legacy_sensitivity if valid_sensitivity(legacy_sensitivity) else DEFAULT_SENSITIVITY
        self._assignments = self._load_profile(legacy_path)
        self._lookups = self._build_lookups(self._assignments)

    def _load_profile(self, legacy_path: Path | None) -> dict[str, dict[int, int]]:
        try:
            saved = read_profile(self.path)
        except FileNotFoundError:
            if legacy_path is None:
                raise
            assignments = self._load_legacy(legacy_path)
            try:
                self._save(assignments, self.sensitivity, replace=False)
            except FileExistsError:
                saved = read_profile(self.path)
            else:
                return assignments
        self.sensitivity = saved["sensitivity"]
        return self._apply_overrides(saved["bindings"], strict=True)

    def set_sensitivity(self, value: float) -> None:
        if not valid_sensitivity(value):
            raise ValueError("Invalid mouse sensitivity.")
        if value != self.sensitivity:
            self._save(self._assignments, value)
            self.sensitivity = value

    def snapshot(self) -> dict:
        """Return a complete profile document independent of the file on disk."""
        return self._document(self._assignments, self.sensitivity)

    def physical(self, scope: str, canonical: int) -> int:
        return self._assignments[scope][canonical]

    def lookup(self, raw_physical: int, driving: bool) -> int | None:
        return self._lookups[driving].get(normalize(raw_physical))

    def translate(self, held: set[int], driving: bool) -> tuple[set[int], set[int]]:
        keyboard = set()
        mouse = set()
        lookup = self._lookups[driving]
        for raw in held:
            canonical = lookup.get(normalize(raw))
            if canonical in _MOUSE_CODES:
                mouse.add(canonical - 0x100)
            elif canonical is not None:
                keyboard.add(canonical)
        return keyboard, mouse

    def conflicts(self, scope: str, canonical: int, new_physical: int) -> tuple[tuple[str, int], ...]:
        physical = normalize(new_physical)
        return tuple(
            (other_scope, other_key)
            for other_scope, entries in self._assignments.items()
            if scope in _ALL_MODE_SCOPES or other_scope in _ALL_MODE_SCOPES or other_scope == scope
            for other_key, value in entries.items()
            if (other_scope, other_key) != (scope, canonical) and value == physical
        )

    def assign(self, scope: str, canonical: int, new_physical: int, swap: bool = False) -> None:
        if canonical not in self._defaults.get(scope, {}):
            raise ValueError("Este control no admite reasignación.")
        if not is_bindable(new_physical, scope):
            raise ValueError("Esta tecla está reservada o no se puede asignar.")
        new_physical = normalize(new_physical)
        previous = self.physical(scope, canonical)
        if previous == new_physical:
            return

        conflicts = self.conflicts(scope, canonical, new_physical)
        if conflicts and (not swap or len(conflicts) != 1):
            raise ValueError("Esta tecla ya está asignada en uno o más modos.")

        updated = {name: entries.copy() for name, entries in self._assignments.items()}
        updated[scope][canonical] = new_physical
        if conflicts:
            other_scope, other_key = conflicts[0]
            if not is_bindable(previous, other_scope):
                raise ValueError("Esta tecla está reservada o no se puede asignar.")
            updated[other_scope][other_key] = previous
        lookups = self._build_lookups(updated)
        self._save(updated, self.sensitivity)
        self._assignments = updated
        self._lookups = lookups

    def _build_lookups(self, assignments: dict[str, dict[int, int]]) -> dict[bool, dict[int, int]]:
        lookups = {}
        for driving, mode in ((False, FOOT), (True, DRIVE)):
            used = set()
            lookup = {}
            for scope in (SHORTCUTS, SHARED, mode):
                for canonical, physical in assignments[scope].items():
                    if physical in used:
                        raise ValueError(f"El cambio repetiría {key_name(physical)} en {mode.lower()}.")
                    used.add(physical)
                    if scope != SHORTCUTS:
                        lookup[physical] = canonical
            lookups[driving] = lookup
        return lookups

    def _load_legacy(self, path: Path) -> dict[str, dict[int, int]]:
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, RecursionError):
            return self._defaults
        if not isinstance(saved, dict):
            return self._defaults
        # The previous profile format reserved both shortcut keys.
        assignments = self._apply_overrides(saved, strict=False)
        try:
            self._build_lookups(assignments)
        except ValueError:
            return self._defaults
        return assignments

    def _apply_overrides(self, saved: dict, *, strict: bool) -> dict[str, dict[int, int]]:
        assignments = {scope: entries.copy() for scope, entries in self._defaults.items()}
        for scope, overrides in saved.items():
            entries = assignments.get(scope)
            if entries is None or (not strict and scope == SHORTCUTS):
                if strict:
                    raise ValueError("Invalid profile binding scope.")
                continue
            if not isinstance(overrides, dict):
                if strict:
                    raise ValueError("Invalid profile binding section.")
                continue
            canonical_keys = {str(key): key for key in entries}
            for canonical_string, value in overrides.items():
                canonical = canonical_keys.get(canonical_string)
                supported = canonical is not None and is_bindable(value, scope)
                if supported and (strict or value not in (TOGGLE_KEY, MODE_KEY)):
                    entries[canonical] = normalize(value)
                elif strict:
                    raise ValueError("Invalid key in profile bindings.")
        return assignments

    def _document(self, assignments: dict[str, dict[int, int]], sensitivity: float) -> dict:
        overrides = {
            scope: {
                str(canonical): physical
                for canonical, physical in entries.items()
                if physical != self._defaults[scope][canonical]
            }
            for scope, entries in assignments.items()
        }

        overrides = {scope: entries for scope, entries in overrides.items() if entries}
        return profile_document(sensitivity, overrides)

    def _save(self, assignments: dict[str, dict[int, int]], sensitivity: float, *, replace: bool = True) -> None:
        write_json(self.path, self._document(assignments, sensitivity), replace=replace)
