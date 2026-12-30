"""Pack validation: file layout and JSON structure (E1xx), then links.py (E2xx and up)."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from app.engine import links, schemas

E_JSON = "E101"
E_MISSING_FIELD = "E102"
E_UNKNOWN_FIELD = "E103"
E_VALUE = "E104"
E_MISSING_FILE = "E105"
E_UNEXPECTED_FILE = "E106"

MAX_JSON_BYTES = 2_000_000
IMAGE_SUFFIXES = {".png", ".webp", ".jpg"}
WORLD_FILES = ("manifest.json", "world_bible.json", "voice_cast.json", "entities.json", "story.json", "epilogues.json")
STORYLINE_FILES = ("manifest.json", "story.json", "epilogues.json")
ROOT_MODELS: dict[str, type[BaseModel]] = {
    "manifest.json": schemas.Manifest,
    "world_bible.json": schemas.WorldBible,
    "voice_cast.json": schemas.VoiceCast,
    "entities.json": schemas.Entities,
    "story.json": schemas.Story,
    "epilogues.json": schemas.Epilogues,
}
SCENE_PATH = re.compile(r"^act_\d+/scenes/[^/]+\.json$")
ENCOUNTER_PATH = re.compile(r"^act_\d+/encounters\.json$")


@dataclass(frozen=True)
class Issue:
    code: str
    path: str
    message: str

    @property
    def is_error(self) -> bool:
        return self.code.startswith("E")


@dataclass
class Report:
    pack_id: str
    version: str = ""
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> int:
        return sum(issue.is_error for issue in self.issues)

    @property
    def warnings(self) -> int:
        return len(self.issues) - self.errors

    def render(self) -> str:
        def count(number: int, word: str) -> str:
            return f"{number} {word}{'' if number == 1 else 's'}"

        lines = [
            f"UNWRITTEN VALIDATION REPORT: {self.pack_id} {self.version}".rstrip(),
            f"{count(self.errors, 'error')}, {count(self.warnings, 'warning')}",
        ]
        if self.issues:
            lines.append("")
            for issue in self.issues:
                lines.append(f"{issue.code} {issue.path}")
                lines.append(f"     {issue.message}")
            lines += ["", "Fix only the items above. Return the full corrected file."]
        return "\n".join(lines)


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'key "{key}" appears twice in one object')
        result[key] = value
    return result


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")


def _location(name: str, data: Any, loc: tuple[int | str, ...]) -> str:
    """Turn a Pydantic location into `file > scene_id > choice_id > field`."""
    parts = [name]
    tail = ""
    node = data
    for key in loc:
        if isinstance(node, dict) and key in node:
            node = node[key]
        elif isinstance(node, list) and isinstance(key, int) and key < len(node):
            node = node[key]
        elif isinstance(node, dict) and node.get("type") == key:
            continue  # discriminator tag added by Pydantic, not a real key
        else:
            node = None
        if isinstance(key, int):
            item_id = node.get("id") if isinstance(node, dict) else None
            if isinstance(item_id, str):
                parts.append(item_id)
                tail = ""
            else:
                tail += f"[{key}]"
        else:
            tail = f"{tail}.{key}" if tail else key
    if tail:
        parts.append(tail)
    return " > ".join(parts)


def _schema_issues(name: str, data: Any, error: ValidationError) -> list[Issue]:
    issues = []
    for item in error.errors():
        kind = item["type"]
        if kind == "missing":
            code, message = E_MISSING_FIELD, "Required field is missing."
        elif kind == "extra_forbidden":
            code, message = E_UNKNOWN_FIELD, "Unknown field. Remove it or fix the spelling."
        else:
            code, message = E_VALUE, item["msg"].removeprefix("Value error, ") + "."
            if isinstance(item["input"], (str, int, float, bool)):
                message += f" Got {json.dumps(item['input'])[:80]}."
        issues.append(Issue(code, _location(name, data, item["loc"]), message))
    return issues


def validate_file(path: Path, name: str, model: type[BaseModel]) -> tuple[BaseModel | None, list[Issue]]:
    """Validate one JSON file against its schema. `name` is used in the report."""
    if path.stat().st_size > MAX_JSON_BYTES:
        return None, [Issue(E_JSON, name, "File is larger than 2 MB.")]
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    except json.JSONDecodeError as error:
        return None, [Issue(E_JSON, name, f"Invalid JSON at line {error.lineno}, column {error.colno}: {error.msg}.")]
    except (ValueError, RecursionError) as error:
        return None, [Issue(E_JSON, name, f"Invalid JSON: {error}.")]
    try:
        return model.model_validate_json(text), []
    except ValidationError as error:
        return None, _schema_issues(name, data, error)


def _model_for(name: str, kind: str) -> type[BaseModel] | None:
    if name == "voice_cast.json" and kind == "world":
        return schemas.WorldVoiceCast
    if name in ROOT_MODELS:
        return ROOT_MODELS[name]
    if SCENE_PATH.match(name):
        return schemas.SceneFile
    if ENCOUNTER_PATH.match(name):
        return schemas.EncounterFile
    return None


def validate_pack(root: Path, partial: bool = False) -> Report:
    """Check an unpacked pack directory.

    With `partial`, a pack still being written may lack files (warning, not error).
    """
    report = Report(pack_id=root.name)
    files = {
        path.relative_to(root).as_posix(): path
        for path in sorted(root.rglob("*"))
        if (path.is_file() or path.is_symlink())
        and not any(part.startswith(".") for part in path.relative_to(root).parts)
    }

    kind = "world"
    if "manifest.json" in files and not files["manifest.json"].is_symlink():
        manifest, _ = validate_file(files["manifest.json"], "manifest.json", schemas.Manifest)
        if isinstance(manifest, schemas.Manifest):
            report.pack_id, report.version, kind = manifest.id, manifest.version, manifest.kind

    docs: dict[str, object] = {}
    for name, path in files.items():
        if path.is_symlink():
            report.issues.append(Issue(E_UNEXPECTED_FILE, name, "Links are not allowed in a pack."))
        elif name.startswith("images/") and path.suffix.lower() in IMAGE_SUFFIXES:
            continue
        elif (model := _model_for(name, kind)) is None:
            report.issues.append(Issue(E_UNEXPECTED_FILE, name, "Unexpected file for a pack. Check its name and folder."))
        else:
            docs[name], issues = validate_file(path, name, model)
            report.issues += issues

    missing = [name for name in (WORLD_FILES if kind == "world" else STORYLINE_FILES) if name not in files]
    if not any(SCENE_PATH.match(name) for name in files):
        missing.append("act_0/scenes/*.json")
    for name in missing:
        if partial:
            report.issues.append(Issue("W105", name, "Not written yet. The pack cannot be played without it."))
        else:
            report.issues.append(Issue(E_MISSING_FILE, name, "Required file is missing."))
    # Storylines borrow their world's ids, so they are linked once import supports them.
    if kind == "world" and not missing and not report.errors:
        report.issues += [Issue(*found) for found in links.check_links(docs)]
    return report
