"""Application language selection and translated interface text."""

import ctypes
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from translations import STRINGS


LANGUAGE_NAMES = {"en": "English", "es": "Español", "ru": "Русский"}


def windows_language():
    if os.name != "nt":
        return "en"
    # A Windows LANGID stores its primary language in the low 10 bits.
    language = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x03FF
    return {0x0A: "es", 0x19: "ru"}.get(language, "en")


class Language:
    def __init__(self, path: Path, selected: str | None = None):
        self.path = path
        self.callbacks = []
        try:
            saved = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            saved = ""
        self.code = next(
            (code for code in (selected, saved) if code in LANGUAGE_NAMES),
            windows_language(),
        )

    def text(self, message, **parameters):
        if self.code != "es" and message in STRINGS:
            message = STRINGS[message][0 if self.code == "en" else 1]
        return message.format(**parameters) if parameters else message

    def select(self, code):
        if code not in LANGUAGE_NAMES or code == self.code:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=".language.", suffix=".tmp", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                stream.write(code + "\n")
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
        self.code = code
        for callback in self.callbacks:
            callback()

    def on_change(self, callback):
        self.callbacks.append(callback)

    def label(self, widget, message):
        def update():
            widget.configure(text=self.text(message))

        update()
        self.on_change(update)
        return widget
