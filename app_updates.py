"""Check the project's latest stable GitHub release on demand."""

from http.client import HTTPException
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import Request, urlopen


_REPOSITORY = "Soffizlly/grand-theft-auto-vi-keyboard-mouse-mod-for-pc"
_API_URL = f"https://api.github.com/repos/{_REPOSITORY}/releases/latest"
_RELEASE_URL = f"https://github.com/{_REPOSITORY}/releases/tag/"
_TIMEOUT_SECONDS = 5
_MAX_RESPONSE_BYTES = 512 * 1024
_VERSION_PATTERN = re.compile(
    r"v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)


def _version_key(version: str) -> tuple[int, int, int, bool]:
    if not isinstance(version, str) or len(version) > 100:
        raise ValueError("Invalid version")
    match = _VERSION_PATTERN.fullmatch(version)
    if match is None:
        raise ValueError("Invalid version")
    major, minor, patch, prerelease = match.groups()
    return int(major), int(minor), int(patch), prerelease is None


def _read_app_version() -> str:
    try:
        version = Path(__file__).with_name("version.txt").read_text(encoding="utf-8-sig").strip()
        _version_key(version)
    except (OSError, ValueError):
        return "development"
    return version.removeprefix("v")


APP_VERSION = _read_app_version()


def find_update() -> str | None:
    """Return the exact stable tag when newer, or raise if the check fails."""
    installed = _version_key(APP_VERSION)
    request = Request(_API_URL, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "GTA-Chiaki-Controls",
    })
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            body = response.read(_MAX_RESPONSE_BYTES + 1)
    except HTTPException as error:
        raise OSError("Could not read the release response") from error

    if len(body) > _MAX_RESPONSE_BYTES:
        raise ValueError("Release response is too large")
    try:
        release = json.loads(body)
    except RecursionError as error:
        raise ValueError("Invalid release response") from error
    if not isinstance(release, dict):
        raise ValueError("Invalid release response")
    draft, prerelease = release.get("draft"), release.get("prerelease")
    if type(draft) is not bool or type(prerelease) is not bool:
        raise ValueError("Invalid release status")
    if draft or prerelease:
        return None
    tag = release.get("tag_name")
    latest = _version_key(tag)
    return tag if latest[-1] and latest > installed else None


def release_url(tag: str) -> str:
    """Build a release link confined to the project's GitHub repository."""
    _version_key(tag)
    return _RELEASE_URL + quote(tag, safe="")
