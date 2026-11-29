"""Read user preferences and write profile JSON atomically."""

import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


MIN_SENSITIVITY = 0.35
MAX_SENSITIVITY = 2.50
DEFAULT_SENSITIVITY = 1.0
DEFAULT_PROFILE = "Default"
PROFILE_SUFFIX = ".gtk"
_PROFILE_FORMAT = "GTA-Chiaki-Controls"
_PROFILE_VERSION = 1
_MAX_PROFILE_BYTES = 256 * 1024
_INVALID_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DEVICE_NAMES = {
    "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
    *(f"{prefix}{number}" for prefix in ("COM", "LPT") for number in "123456789¹²³"),
}


def valid_sensitivity(value) -> bool:
    return type(value) in (int, float) and MIN_SENSITIVITY <= value <= MAX_SENSITIVITY


def profile_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or not 1 <= len(name) <= 80
        or name.strip() != name
        or name.startswith(".")
        or name.endswith(".")
        or _INVALID_NAME.search(name)
        or name.split(".", 1)[0].rstrip().upper() in _DEVICE_NAMES
    ):
        raise ValueError("Invalid profile name.")
    return name


def load_preferences(path: Path) -> dict:
    preferences = {"sensitivity": DEFAULT_SENSITIVITY, "view": "tabs", "profile": DEFAULT_PROFILE}
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return preferences
    if isinstance(saved, dict):
        sensitivity = saved.get("sensitivity")
        if valid_sensitivity(sensitivity):
            preferences["sensitivity"] = sensitivity
        if saved.get("view") in ("tabs", "list"):
            preferences["view"] = saved["view"]
        saved_profile = saved.get("profile", DEFAULT_PROFILE)
        try:
            preferences["profile"] = profile_name(saved_profile)
        except ValueError:
            pass
    return preferences


def profile_document(sensitivity: float, bindings: dict) -> dict:
    return {
        "format": _PROFILE_FORMAT,
        "version": _PROFILE_VERSION,
        "sensitivity": sensitivity,
        "bindings": bindings,
    }


def read_profile(path: Path) -> dict:
    if path.suffix.casefold() != PROFILE_SUFFIX:
        raise ValueError("Expected a .gtk profile.")
    with path.open("rb") as stream:
        contents = stream.read(_MAX_PROFILE_BYTES + 1)
    if len(contents) > _MAX_PROFILE_BYTES:
        raise ValueError("Profile file exceeds the size limit.")
    try:
        saved = json.loads(contents.decode("utf-8-sig"))
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ValueError("Invalid .gtk profile.") from error
    return _validated_document(saved)


def _validated_document(saved: dict) -> dict:
    if (
        not isinstance(saved, dict)
        or saved.get("format") != _PROFILE_FORMAT
        or type(saved.get("version")) is not int
        or saved["version"] != _PROFILE_VERSION
        or not valid_sensitivity(saved.get("sensitivity"))
        or not isinstance(saved.get("bindings"), dict)
    ):
        raise ValueError("Invalid or unsupported .gtk profile.")
    return profile_document(saved["sensitivity"], saved["bindings"])


class ProfileStore:
    default_name = DEFAULT_PROFILE

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def names(self) -> tuple[str, ...]:
        try:
            files = tuple(self.directory.iterdir())
        except FileNotFoundError:
            return ()
        names = []
        for path in files:
            if path.suffix.casefold() != PROFILE_SUFFIX or not path.is_file():
                continue
            try:
                names.append(profile_name(path.stem))
            except ValueError:
                continue
        return tuple(sorted(names, key=str.casefold))

    def path(self, name: str) -> Path:
        return self.directory / f"{profile_name(name)}{PROFILE_SUFFIX}"

    def create(self, name: str, *, source: Path | dict | None = None) -> Path:
        path = self.path(name)
        if name.casefold() in {existing.casefold() for existing in self.names()}:
            raise FileExistsError(path)
        if source is None:
            data = profile_document(DEFAULT_SENSITIVITY, {})
        elif isinstance(source, dict):
            data = _validated_document(source)
        else:
            data = read_profile(source)
        write_json(path, data, replace=False)
        return path

    def export(self, source: Path, destination: Path) -> None:
        if destination.suffix.casefold() != PROFILE_SUFFIX:
            raise ValueError("Expected a .gtk profile.")
        directory = self.directory.resolve()
        if destination.parent.resolve().is_relative_to(directory) or destination.resolve().is_relative_to(directory):
            raise ValueError("Cannot export over a managed .gtk profile.")
        write_json(destination, read_profile(source))


def write_json(path: Path, value: dict, *, replace: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        if replace:
            os.replace(temporary, path)
        elif os.name == "nt":
            # Windows rename fails if the destination already exists.
            os.rename(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
