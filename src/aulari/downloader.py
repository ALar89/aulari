"""Write synced items to disk safely (docs/design.md sections 5 and 6).

- Paths: every component is sanitized and the final path must stay inside
  the destination; total length is limited to MAX_PATH_LENGTH.
- Atomic download: write to <destination>/.aulari-tmp/, check the size,
  then move to the final name without ever overwriting an existing file.
- Mark-of-the-Web: downloads get a Zone.Identifier stream (Windows, NTFS)
  so that Office opens them in Protected View; on macOS, the quarantine
  attribute, as browsers do, so that the system warns before opening them.
- Links are written as .url shortcuts (.webloc on macOS) with the exact
  safe format. Links written before as .url keep that format.
- Existing files are only checked by name and size, never read, so cloud
  placeholders (Proton Drive, OneDrive) are not downloaded by accident.
The app never opens or runs what it downloads.
"""

import ctypes
import hashlib
import logging
import os
import secrets
import sys
import time
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from aulari import organizer
from aulari.moodle_client import MoodleClient
from aulari.moodle_items import KIND_URL, SyncItem

TEMP_DIR_NAME = ".aulari-tmp"
TEMP_SUFFIX = ".part"
MAX_PATH_LENGTH = 240
MIN_FILENAME_LENGTH = 20
URL_SUFFIX = ".url"
WEBLOC_SUFFIX = ".webloc"
# Every link format Aulari writes; a link is unchanged if it matches any of them.
LINK_SUFFIXES = (URL_SUFFIX, WEBLOC_SUFFIX)
FILE_ATTRIBUTE_HIDDEN = 0x2
INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF
ZONE_IDENTIFIER = "[ZoneTransfer]\r\nZoneId=3\r\n"  # 3 = Internet zone
# macOS quarantine: 'flags;hex time;agent;' (no UUID: Aulari writes no entry
# in the system's QuarantineEvents database). 0081: quarantined, downloaded.
QUARANTINE_ATTRIBUTE = b"com.apple.quarantine"
QUARANTINE_FLAGS = "0081"
QUARANTINE_AGENT = "Aulari"
# Characters kept as they are when percent-encoding a URL for a .url file.
URL_SAFE_CHARS = ":/?#[]@!$&'()*+,;=%~"

logger = logging.getLogger(__name__)


class DownloadError(Exception):
    """A download finished but its result is not valid (for example, wrong size)."""


def item_relative_dir(course_folder: str, section_folder: str, item: SyncItem) -> PurePosixPath:
    """Return the folder of an item relative to the destination, sanitized.

    <course folder>/<section folder>/[subfolder]/[filepath parts]

    Raises: ValueError if a Moodle name has no usable characters.
    """
    result = PurePosixPath(course_folder) / section_folder
    if item.subfolder:
        result = result / organizer.sanitize_filename(item.subfolder)
    for part in item.key.filepath.split("/"):
        if part:
            result = result / organizer.sanitize_filename(part)
    return result


def link_suffix() -> str:
    """Return the suffix of new link files: '.webloc' on macOS, '.url' elsewhere."""
    result = WEBLOC_SUFFIX if sys.platform == "darwin" else URL_SUFFIX
    return result


def item_filename(item: SyncItem) -> str:
    """Return the file name of an item before sanitizing (link suffix added for links)."""
    result = item.key.filename
    if item.kind == KIND_URL:
        result = result + link_suffix()
    return result


def plan_target(destination: Path, relative_dir: PurePosixPath, filename: str) -> Path:
    """Return the absolute target path for a file, sanitized and inside destination.

    The file name is shortened (with a hash) if the full path would exceed
    MAX_PATH_LENGTH characters.

    Raises: ValueError if the folder alone is too long, a name is unusable,
    or the path escapes the destination.
    """
    folder = destination.resolve() / relative_dir
    available = MAX_PATH_LENGTH - len(str(folder)) - 1
    if available < MIN_FILENAME_LENGTH:
        raise ValueError(f"Folder path is too long: {relative_dir}")
    max_length = min(organizer.FILE_MAX_LENGTH, available)
    name = organizer.sanitize_filename(filename, max_length)
    result = organizer.ensure_inside(destination, folder / name)
    return result


def _existing_names(folder: Path) -> set[str]:
    """Return the names in folder (empty if it does not exist yet)."""
    result = set()
    if folder.is_dir():
        result = {entry.name for entry in folder.iterdir()}
    return result


def free_unique_name(folder: Path, name: str, style: str = "") -> str:
    """Return name, or 'name (2).ext', 'name (3).ext'... if it is taken in folder.

    name is the original form (with spaces); the check uses its styled form,
    which is the one on disk (RF21).
    """
    result = organizer.unique_name(name, _existing_names(folder), style=style)
    return result


def free_versioned_name(folder: Path, name: str, timemodified: int, style: str = "") -> str:
    """Return a free name for a new version: 'Name (YYYY-MM-DD).ext' (RF7).

    If that is taken, 'Name (YYYY-MM-DD HHMM).ext', and then ' (2)', ' (3)'...
    Dates use Europe/Madrid time. As in free_unique_name(), the original form
    is returned and the styled form is checked against the disk.
    """
    moment = organizer.to_local_time(timemodified)
    existing = _existing_names(folder)
    folded = {item.casefold() for item in existing}
    result = organizer.versioned_filename(name, moment)
    if organizer.apply_space_style(result, style).casefold() in folded:
        result = organizer.versioned_filename(name, moment, include_time=True)
    result = organizer.unique_name(result, existing, style=style)
    return result


def adoptable(path: Path, expected_size: int) -> bool:
    """Return True if a file already at path has the expected size (RF11).

    Only metadata is read, never the content (cloud placeholders stay online).
    """
    result = path.is_file() and path.stat().st_size == expected_size
    return result


def mark_downloaded_from_internet(path: Path) -> None:
    """Mark a download as coming from the internet (no-op on Linux).

    Windows: the Mark-of-the-Web (Zone.Identifier stream). macOS: the
    quarantine attribute. Some file systems (FAT, exFAT, some cloud
    folders) cannot keep the mark: then a warning is logged and the
    download is still valid.
    """
    if sys.platform == "win32":
        stream = Path(f"{path}:Zone.Identifier")
        try:
            with stream.open("w", encoding="ascii", newline="") as zone_file:
                zone_file.write(ZONE_IDENTIFIER)
        except OSError as error:
            logger.warning("Could not add Mark-of-the-Web to %s: %s", path.name, error)
    elif sys.platform == "darwin":
        set_quarantine(path)


def quarantine_value(moment: float) -> bytes:
    """Return the quarantine attribute value for a download made at moment."""
    result = f"{QUARANTINE_FLAGS};{int(moment):08x};{QUARANTINE_AGENT};".encode("ascii")
    return result


def set_quarantine(path: Path) -> None:
    """Give a file the macOS quarantine attribute, as browsers do (macOS only).

    Python's os.setxattr exists only on Linux, so the system's setxattr is
    called through ctypes. A failure is only logged.
    """
    libc = ctypes.CDLL(None, use_errno=True)
    libc.setxattr.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_uint32,
        ctypes.c_int,
    ]
    libc.setxattr.restype = ctypes.c_int
    value = quarantine_value(time.time())
    status = libc.setxattr(os.fsencode(path), QUARANTINE_ATTRIBUTE, value, len(value), 0, 0)
    if status != 0:
        error = ctypes.get_errno()
        logger.warning("Could not quarantine %s: %s", path.name, os.strerror(error))


def _temp_path(destination: Path) -> Path:
    """Return a new, unused temporary file path inside the destination volume."""
    temp_dir = destination / TEMP_DIR_NAME
    if not temp_dir.is_dir():
        temp_dir.mkdir(parents=True)
        mark_hidden(temp_dir)
    result = temp_dir / (secrets.token_hex(8) + TEMP_SUFFIX)
    return result


def mark_hidden(path: Path) -> None:
    """Give a file or folder the Windows 'hidden' attribute (no-op elsewhere).

    Failures (for example on some cloud folders) are only logged.
    """
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        attributes = kernel32.GetFileAttributesW(str(path))
        ok = attributes != INVALID_FILE_ATTRIBUTES and kernel32.SetFileAttributesW(
            str(path), attributes | FILE_ATTRIBUTE_HIDDEN
        )
        if not ok:
            logger.warning("Could not hide %s", path.name)


def remove_empty_temp_dir(destination: Path) -> None:
    """Delete the temporary download folder if it is empty (after a sync).

    Raises: OSError if it cannot be deleted.
    """
    temp_dir = destination / TEMP_DIR_NAME
    if temp_dir.is_dir() and not any(temp_dir.iterdir()):
        temp_dir.rmdir()


def _move_exclusive(source: Path, target: Path) -> None:
    """Move source to target, failing if target exists (never overwrite).

    On Windows, rename already refuses to replace an existing file; the
    explicit check also covers other systems.

    Raises: FileExistsError if target exists; OSError on other errors.
    """
    if target.exists():
        raise FileExistsError(f"Target already exists: {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    source.rename(target)


def download_atomic(
    client: MoodleClient,
    item: SyncItem,
    destination: Path,
    target: Path,
    skip_if_sha256: str = "",
) -> tuple[int, str, bool]:
    """Download an item to target through a temporary file.

    Returns (size, SHA-256, moved). If the content's SHA-256 equals
    skip_if_sha256 (same content as the previous version), the file is not
    moved and moved is False (design.md section 6). The temporary file is
    always removed, also on errors.

    Raises: DownloadError if the size differs from Moodle's; FileExistsError
    if target appeared meanwhile; plus everything MoodleClient.download raises.
    """
    moved = False
    temp = _temp_path(destination)
    try:
        size, sha256 = client.download(item.url, temp)
        if item.filesize and size != item.filesize:
            raise DownloadError(f"Size mismatch for {target.name}: {size} != {item.filesize}")
        if sha256 != skip_if_sha256:
            _move_exclusive(temp, target)
            moved = True
    finally:
        temp.unlink(missing_ok=True)
    if moved:
        mark_downloaded_from_internet(target)
    result = (size, sha256, moved)
    return result


def write_url_shortcut(item: SyncItem, target: Path) -> str:
    """Write a link file for a link item; return the SHA-256 of its text.

    The format follows the suffix of target: .webloc or .url (so a link
    restored to its old .url name stays a .url). Non-ASCII characters in
    the URL are percent-encoded so the file is plain ASCII. The file is
    created exclusively (never overwritten).

    Raises: ValueError for unsafe URLs (see organizer.check_link_url);
    FileExistsError if target exists; OSError on write errors.
    """
    content = url_shortcut_text(item, target.suffix.lower())
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="ascii", newline="") as url_file:
        url_file.write(content)
    mark_downloaded_from_internet(target)
    result = sha256_text(content)
    return result


def url_shortcut_text(item: SyncItem, suffix: str = URL_SUFFIX) -> str:
    """Return the exact link text for a link item (non-ASCII percent-encoded).

    suffix chooses the format: '.webloc' or, for anything else, '.url'.

    Raises: ValueError for unsafe URLs (see organizer.check_link_url).
    """
    safe_url = quote(item.url, safe=URL_SAFE_CHARS)
    if suffix == WEBLOC_SUFFIX:
        result = organizer.webloc_content(safe_url)
    else:
        result = organizer.url_shortcut_content(safe_url)
    return result


def sha256_text(text: str) -> str:
    """Return the SHA-256 hex digest of an ASCII text."""
    result = hashlib.sha256(text.encode("ascii")).hexdigest()
    return result


def clean_temp_dir(destination: Path) -> int:
    """Delete leftover temporary files from an interrupted sync; return how many.

    Raises: OSError if a file cannot be deleted.
    """
    count = 0
    temp_dir = destination / TEMP_DIR_NAME
    if temp_dir.is_dir():
        for leftover in temp_dir.glob("*" + TEMP_SUFFIX):
            leftover.unlink()
            count = count + 1
    return count
