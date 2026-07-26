from pathlib import Path
from typing import Iterable, List, Optional, Set
import re

from source.settings import MEDIA_EXTENSIONS


RECURSIVE_SCAN = True


def normalized_extensions(selected_extension: str | None = None) -> Set[str]:
    """Return the media extensions that should be accepted for the current filter."""
    if not selected_extension or selected_extension.lower() == "all":
        return MEDIA_EXTENSIONS

    extension = selected_extension.strip().lower()
    if not extension:
        return MEDIA_EXTENSIONS

    if not extension.startswith("."):
        extension = f".{extension}"

    return {extension}


def natural_sort_key(path: Path):
    """Sort D1/D2/D10 and B1_t01/B10_t10 in human order."""
    parts: list[object] = []
    for piece in re.split(r"(\d+)", str(path).lower()):
        if piece.isdigit():
            parts.append(int(piece))
        else:
            parts.append(piece)
    return parts


def _media_files_in_folder(folder: Path, allowed_extensions: Set[str], recursive: bool = True) -> List[Path]:
    iterator = folder.rglob("*") if recursive else folder.iterdir()
    return sorted(
        {
            child.resolve()
            for child in iterator
            if child.is_file() and child.suffix.lower() in allowed_extensions
        },
        key=natural_sort_key,
    )


def _disk_folder_number(folder: Path) -> int | None:
    """Return the number for MakeMKV-style disk folders named D1, D2, D010, etc."""
    match = re.fullmatch(r"d0*(\d+)", folder.name.strip().lower())
    if not match:
        return None
    return int(match.group(1))


def _media_files_from_season_folder(folder: Path, allowed_extensions: Set[str]) -> List[Path]:
    """Return media from non-empty D# subfolders in D-number order.

    This is intended for MakeMKV season rips such as:

        Season 03 Working/D1/*.mkv
        Season 03 Working/D2/*.mkv
        ...

    Empty disk folders are ignored. Files inside each disk folder are sorted in
    natural title order before moving to the next disk folder.
    """
    disk_folders: list[tuple[int, Path]] = []
    try:
        children = list(folder.iterdir())
    except OSError:
        return []

    for child in children:
        if not child.is_dir():
            continue
        disk_number = _disk_folder_number(child)
        if disk_number is None:
            continue
        disk_folders.append((disk_number, child))

    if not disk_folders:
        return []

    found: list[Path] = []
    for _, disk_folder in sorted(disk_folders, key=lambda item: (item[0], item[1].name.lower())):
        found.extend(_media_files_in_folder(disk_folder, allowed_extensions, recursive=True))
    return found


def find_media_files(paths: Iterable[str], selected_extension: Optional[str] = None) -> List[Path]:
    """Return sorted media files from dropped files and folders.

    If a dropped folder contains MakeMKV-style D# disk folders, files are ordered
    by disk folder first, then by natural file name inside each disk folder.
    This makes the Episode Renamer assign SxxEyy values in the expected order.
    """
    found: list[Path] = []
    seen: set[Path] = set()
    allowed_extensions = normalized_extensions(selected_extension)

    def add_paths(candidates: Iterable[Path]):
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved not in seen:
                seen.add(resolved)
                found.append(resolved)

    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if not path.exists():
            continue

        if path.is_file() and path.suffix.lower() in allowed_extensions:
            add_paths([path])
            continue

        if path.is_dir():
            season_ordered_files = _media_files_from_season_folder(path, allowed_extensions)
            if season_ordered_files:
                add_paths(season_ordered_files)
            else:
                add_paths(_media_files_in_folder(path, allowed_extensions, recursive=RECURSIVE_SCAN))

    return found
