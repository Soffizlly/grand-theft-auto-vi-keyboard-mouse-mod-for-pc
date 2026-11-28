"""Persist Windows keyboard and mouse assignments for the GTA controller profile."""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import tempfile


SHARED = "Ambos modos"
FOOT = "A pie"
DRIVE = "Conducción"
MOUSE_LEFT_CODE = 0x101
MOUSE_RIGHT_CODE = 0x102
MOUSE_MIDDLE_CODE = 0x103

_SCOPES = (SHARED, FOOT, DRIVE)
_MOUSE_CODES = {MOUSE_LEFT_CODE, MOUSE_RIGHT_CODE, MOUSE_MIDDLE_CODE}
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
} - {0x77, 0x78}


def normalize(physical: int) -> int:
    """Treat either Shift or either Ctrl key as the same assignment."""
    return _NORMALIZED_KEYS.get(physical, physical)


def is_bindable(physical: int) -> bool:
    return type(physical) is int and normalize(physical) in _SUPPORTED_KEYS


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
    def __init__(self, path: str | Path, defaults: dict[str, set[int]]):
        self.path = Path(path)
        self._defaults = {
            scope: {key: normalize(key) for key in sorted(defaults.get(scope, ()))}
            for scope in _SCOPES
        }
        self._assignments = self._defaults
        self._lookups = self._build_lookups(self._defaults)

        saved = self._load_overrides()
        try:
            lookups = self._build_lookups(saved)
        except ValueError:
            # Falling back avoids ambiguity if a damaged file created duplicate inputs.
            return
        self._assignments = saved
        self._lookups = lookups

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
            if scope == SHARED or other_scope == SHARED or other_scope == scope
            for other_key, value in entries.items()
            if (other_scope, other_key) != (scope, canonical) and value == physical
        )

    def assign(self, scope: str, canonical: int, new_physical: int, swap: bool = False) -> None:
        if canonical not in self._defaults.get(scope, {}):
            raise ValueError("Este control no admite reasignación.")
        if not is_bindable(new_physical):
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
            updated[other_scope][other_key] = previous
        lookups = self._build_lookups(updated)
        self._save(updated)
        self._assignments = updated
        self._lookups = lookups

    def _build_lookups(self, assignments: dict[str, dict[int, int]]) -> dict[bool, dict[int, int]]:
        lookups = {}
        for driving, mode in ((False, FOOT), (True, DRIVE)):
            lookup = {}
            for scope in (SHARED, mode):
                for canonical, physical in assignments[scope].items():
                    if physical in lookup:
                        raise ValueError(f"El cambio repetiría {key_name(physical)} en {mode.lower()}.")
                    lookup[physical] = canonical
            lookups[driving] = lookup
        return lookups

    def _load_overrides(self) -> dict[str, dict[int, int]]:
        assignments = {scope: entries.copy() for scope, entries in self._defaults.items()}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return assignments
        if not isinstance(saved, dict):
            return assignments

        for scope, entries in assignments.items():
            overrides = saved.get(scope)
            if not isinstance(overrides, dict):
                continue
            for canonical in entries:
                value = overrides.get(str(canonical))
                if is_bindable(value):
                    entries[canonical] = normalize(value)
        return assignments

    def _save(self, assignments: dict[str, dict[int, int]]) -> None:
        overrides = {
            scope: {
                str(canonical): physical
                for canonical, physical in entries.items()
                if physical != self._defaults[scope][canonical]
            }
            for scope, entries in assignments.items()
        }

        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=f".{self.path.name}.", suffix=".tmp", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                json.dump(
                    {scope: entries for scope, entries in overrides.items() if entries},
                    stream, ensure_ascii=False, indent=2,
                )
                stream.write("\n")
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
