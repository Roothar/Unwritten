"""Campaign packs on disk: find, unpack, check, install, export and remove.

A pack is data from outside, so nothing from an archive is written before its
path, type and size have been checked. See docs/CONTENT_FORMAT.md §1.
"""
import hashlib
import logging
import shutil
import stat
import tempfile
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.config import Settings
from app.engine import schemas
from app.engine.packs import Pack, load_pack
from app.engine.validator import IMAGE_SUFFIXES, validate_file, validate_pack

log = logging.getLogger(__name__)

SUFFIX = ".unwritten"
MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_UNPACKED_BYTES = 500 * 1024 * 1024
MAX_FILES = 2000
ALLOWED_SUFFIXES = {".json", *IMAGE_SUFFIXES}
CHUNK = 1024 * 1024


class PackError(ValueError):
    """The pack cannot be used. `report` holds the validator text, if it got that far."""

    def __init__(self, message: str, report: str | None = None):
        super().__init__(message)
        self.report = report


@dataclass(frozen=True)
class Found:
    pack: Pack
    folder: Path
    bundled: bool
    world: Path | None = None  # a storyline's world folder


def installed_root(settings: Settings) -> Path:
    return settings.data_dir / "content" / "campaigns"


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _manifest(folder: Path) -> schemas.Manifest | None:
    manifest, _ = validate_file(folder / "manifest.json", "manifest.json", schemas.Manifest)
    return manifest


def compatible(version: str, wanted: str) -> bool:
    """The required version or a newer one with the same first number."""
    have, need = version_key(version), version_key(wanted)
    return have[0] == need[0] and have >= need


def world_for(found: dict[tuple[str, str], "Found"], requires: schemas.Requires) -> "Found | None":
    """The newest installed world that satisfies a storyline."""
    matching = [
        entry for (pack_id, version), entry in found.items()
        if pack_id == requires.id and entry.pack.manifest.kind == "world" and compatible(version, requires.version)
    ]
    return max(matching, key=lambda e: version_key(e.pack.version), default=None)


def find(settings: Settings) -> dict[tuple[str, str], Found]:
    """Packs shipped with the image plus those under DATA_DIR, which win on a tie."""
    folders: list[tuple[Path, bool, schemas.Manifest]] = []
    for root, bundled in ((settings.bundled_packs, True), (installed_root(settings), False)):
        if not root.is_dir():
            continue
        for path in sorted([*root.glob("*/manifest.json"), *root.glob("*/*/manifest.json")]):
            if manifest := _manifest(path.parent):
                folders.append((path.parent, bundled, manifest))
            else:
                log.warning("Skipping pack %s: its manifest.json is not valid", path.parent)

    found: dict[tuple[str, str], Found] = {}
    # Worlds first: a storyline is loaded on top of one.
    for folder, bundled, manifest in sorted(folders, key=lambda entry: entry[2].kind != "world"):
        world = None
        if manifest.kind == "storyline":
            entry = world_for(found, manifest.requires)
            if entry is None:
                log.warning("Skipping storyline %s: its world is not installed", folder)
                continue
            world = entry.folder
        try:
            pack = load_pack(folder, world)
        except (ValueError, OSError) as error:
            log.warning("Skipping pack %s:\n%s", folder, error)
            continue
        found[(pack.id, pack.version)] = Found(pack, folder, bundled, world)
    return found


def find_packs(settings: Settings) -> dict[tuple[str, str], Pack]:
    return {key: entry.pack for key, entry in find(settings).items()}


# --- reading an archive ---

def _junk(parts: tuple[str, ...]) -> bool:
    """Files that archivers add on their own (macOS, Windows)."""
    return "__MACOSX" in parts or parts[-1] in (".DS_Store", "Thumbs.db", "desktop.ini")


def _entries(archive: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, tuple[str, ...]]]:
    """Files to unpack with their safe path parts, relative to the pack root."""
    entries = []
    for info in archive.infolist():
        name = info.filename
        path = PurePosixPath(name)
        if "\\" in name or "\0" in name or path.is_absolute() or ".." in path.parts or ":" in name:
            raise PackError(f'Unsafe path in the archive: "{name}".')
        if stat.S_ISLNK(info.external_attr >> 16):
            raise PackError(f'Links are not allowed in a pack: "{name}".')
        if info.is_dir() or not path.parts or _junk(path.parts):
            continue
        if any(part.startswith(".") for part in path.parts):
            raise PackError(f'Hidden files are not allowed in a pack: "{name}".')
        if path.suffix.lower() not in ALLOWED_SUFFIXES:
            raise PackError(f'Only JSON and image files are allowed in a pack: "{name}".')
        entries.append((info, path.parts))
    if not entries:
        raise PackError("The archive is empty.")
    if len(entries) > MAX_FILES:
        raise PackError(f"The pack has more than {MAX_FILES} files.")
    # Zipping a folder puts everything one level down; accept that too.
    if not any(parts == ("manifest.json",) for _, parts in entries):
        top = entries[0][1][0]
        if all(len(parts) > 1 and parts[0] == top for _, parts in entries):
            entries = [(info, parts[1:]) for info, parts in entries]
    if not any(parts == ("manifest.json",) for _, parts in entries):
        raise PackError("This is not a pack: manifest.json is missing.")
    return entries


def unpack(archive_path: Path, target: Path) -> None:
    """Extract into an empty directory, counting the real bytes rather than trusting the header."""
    total = 0
    try:
        with zipfile.ZipFile(archive_path) as archive:
            for info, parts in _entries(archive):
                destination = target.joinpath(*parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, destination.open("xb") as output:
                    while chunk := source.read(CHUNK):
                        total += len(chunk)
                        if total > MAX_UNPACKED_BYTES:
                            raise PackError("The pack is larger than 500 MB when unpacked.")
                        output.write(chunk)
    except zipfile.BadZipFile as error:
        raise PackError("The file is not a ZIP archive or it is damaged.") from error
    except (zlib.error, EOFError, NotImplementedError, RuntimeError) as error:
        raise PackError("The archive is damaged, encrypted or uses an unsupported compression.") from error
    except OSError as error:
        raise PackError("The archive has clashing or too long file names, or the disk is full.") from error


# --- checking and installing ---

def _files(folder: Path) -> Iterator[tuple[str, Path]]:
    """Everything that belongs to a pack, in a stable order."""
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder)
        if (path.is_file() and not path.is_symlink()
                and path.suffix.lower() in ALLOWED_SUFFIXES
                and not any(part.startswith(".") for part in relative.parts)):
            yield relative.as_posix(), path


def _digest(folder: Path) -> str:
    """Like Pack.hash, but over images too, so new art counts as a change."""
    digest = hashlib.sha256()
    for name, path in _files(folder):
        digest.update(f"{name}\0{path.stat().st_size}\0".encode())
        with path.open("rb") as source:
            while chunk := source.read(CHUNK):
                digest.update(chunk)
    return digest.hexdigest()


def _missing_images(pack: Pack, folder: Path, world: Path | None) -> tuple[int, int]:
    """How many portraits and backgrounds the pack refers to, and how many are absent."""
    wanted = {f"portraits/{c.id}" for c in [*pack.entities.npcs, *pack.entities.companions]}
    backgrounds = [*pack.scenes.values(), *pack.encounters.values(), *pack.epilogues.slides]
    wanted |= {f"backgrounds/{entry.background}" for entry in backgrounds if entry.background}
    have = {name.rsplit(".", 1)[0].removeprefix("images/")
            for root in (folder, world) if root
            for name, _ in _files(root) if name.startswith("images/")}
    return len(wanted), len(wanted - have)


def _check(settings: Settings, folder: Path) -> tuple[Pack, dict]:
    installed = find(settings)
    manifest = _manifest(folder)
    world = None
    if manifest and manifest.kind == "storyline":
        entry = world_for(installed, manifest.requires)
        if entry is None:
            raise PackError(f"This storyline needs the world {manifest.requires.id} "
                            f"{manifest.requires.version} or newer. Import the world first.")
        world = entry.folder
    report = validate_pack(folder, world=world)
    if report.errors:
        # A newer format would also fail on its new fields; say what to update first.
        hint = ""
        if manifest is None and "format_version" in report.render():
            hint = f" This server reads pack format {schemas.FORMAT_VERSION}; a newer pack needs a newer server."
        raise PackError("The pack did not pass the validator." + hint, report.render())
    try:
        pack = load_pack(folder, world)
    except ValueError as error:
        raise PackError(f"This pack cannot be played: {error}.") from error
    if any(other == pack.id and entry.pack.manifest.kind != pack.manifest.kind
           for (other, _), entry in installed.items()):
        raise PackError(f'The id "{pack.id}" is already used by another kind of pack.')

    same = installed.get((pack.id, pack.version))
    if same is None:
        status = "new"
    elif _digest(same.folder) == _digest(folder):
        status = "installed"
    else:
        status = "conflict"
    files = list(_files(folder))
    wanted, missing = _missing_images(pack, folder, world)
    return pack, {
        "id": pack.id, "version": pack.version, "title": pack.manifest.title,
        "description": pack.manifest.description, "author": pack.manifest.author, "kind": pack.manifest.kind,
        "files": len(files), "bytes": sum(path.stat().st_size for _, path in files),
        "scenes": len(pack.scenes), "encounters": len(pack.encounters),
        "images_wanted": wanted, "images_missing": missing,
        "warnings": report.warnings, "report": report.render() if report.warnings else None,
        "status": status,
    }


@contextmanager
def _unpacked(settings: Settings, archive_path: Path) -> Iterator[Path]:
    # Beside the install folder: same disk for the final move, but never scanned for packs.
    parent = installed_root(settings).parent
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".import-", dir=parent) as temporary:
        folder = Path(temporary) / "pack"
        folder.mkdir()
        unpack(archive_path, folder)
        yield folder


def inspect(settings: Settings, archive_path: Path) -> dict:
    """What the player sees before installing. Changes nothing."""
    with _unpacked(settings, archive_path) as folder:
        return _check(settings, folder)[1]


def install(settings: Settings, archive_path: Path) -> dict:
    """Check the archive and move it into place in one step."""
    with _unpacked(settings, archive_path) as folder:
        pack, summary = _check(settings, folder)
        conflict = (f"{pack.id} {pack.version} is already there with different content. "
                    "Raise the version in manifest.json and import again.")
        if summary["status"] == "conflict":
            raise PackError(conflict)
        if summary["status"] == "installed":
            return summary
        target = installed_root(settings) / pack.id / pack.version
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            folder.rename(target)
        except OSError as error:
            raise PackError(f"{target.relative_to(settings.data_dir)} already exists on the server.") from error
        return summary


def export(folder: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, path in _files(folder):
            archive.write(path, name)


def remove(settings: Settings, entry: Found) -> None:
    if entry.bundled:
        raise PackError("This campaign ships with the game and cannot be removed.")
    others = find(settings)
    del others[(entry.pack.id, entry.pack.version)]
    stranded = sorted({
        other.pack.manifest.title for other in others.values()
        if other.world == entry.folder and world_for(others, other.pack.manifest.requires) is None
    })
    if stranded:
        raise PackError(f"These storylines need this world, remove them first: {', '.join(stranded)}.")
    shutil.rmtree(entry.folder)
    parent = entry.folder.parent
    if parent != installed_root(settings) and not any(parent.iterdir()):
        parent.rmdir()
