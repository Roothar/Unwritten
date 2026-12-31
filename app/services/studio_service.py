"""Campaign Studio drafts on disk and the loop that fills them.

A draft lives in DATA_DIR/content/drafts/{id}: draft.json and the unfinished
pack in pack/. It reaches the game only through pack_service, like any import.
"""
import json
import logging
import re
import secrets
import shutil
import tempfile
import threading
from pathlib import Path

from app.config import Settings
from app.engine import schemas, studio, validator
from app.services import pack_service
from app.services.llm_service import LLM, LLMError

log = logging.getLogger(__name__)

ATTEMPTS = 3
DRAFT_ID = re.compile(r"^[0-9a-f]{12}$")
AUTHOR = "Campaign Studio"


class StudioError(ValueError):
    """The request cannot be done now."""


class Busy(StudioError):
    """The model is still writing this draft."""


class Missing(StudioError):
    """No such draft or file."""


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.part")
    partial.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    partial.replace(path)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class Studio:
    def __init__(self, settings: Settings, llm: LLM):
        self.settings = settings
        self.llm = llm
        self.root = settings.data_dir / "content" / "drafts"
        self._lock = threading.RLock()  # draft files change under this
        self._running: set[str] = set()

    # --- storage ---

    def _folder(self, draft_id: str) -> Path:
        folder = self.root / draft_id
        if not DRAFT_ID.match(draft_id) or not (folder / "draft.json").is_file():
            raise Missing("No such draft.")
        return folder

    def _load(self, draft_id: str) -> tuple[Path, dict, studio.Brief]:
        folder = self._folder(draft_id)
        draft = _read_json(folder / "draft.json")
        return folder, draft, studio.Brief.model_validate(draft["brief"])

    def _save(self, folder: Path, draft: dict) -> None:
        _write_json(folder / "draft.json", draft)

    def _idle(self, draft_id: str) -> None:
        if draft_id in self._running:
            raise Busy("The model is still writing. Wait for it to finish.")

    @staticmethod
    def _files(folder: Path) -> dict[str, dict]:
        """Draft files that parse, keyed by name. A broken hand edit is left to the report."""
        pack = folder / "pack"
        files = {}
        for path in sorted(pack.rglob("*.json")):
            name = path.relative_to(pack).as_posix()
            if name != "manifest.json":
                try:
                    files[name] = _read_json(path)
                except ValueError:
                    files[name] = {"unreadable": path.read_text(encoding="utf-8", errors="replace")}
        return files

    # --- the world a storyline builds on ---

    def worlds(self) -> list[dict]:
        newest: dict[str, pack_service.Found] = {}
        found = sorted(pack_service.find(self.settings).values(), key=lambda e: pack_service.version_key(e.pack.version))
        for entry in found:
            if entry.pack.manifest.kind == "world":
                newest[entry.pack.id] = entry
        return [{"id": i, "version": e.pack.version, "title": e.pack.manifest.title} for i, e in newest.items()]

    def _world_folder(self, manifest: dict) -> Path | None:
        if manifest["kind"] != "storyline":
            return None
        entry = pack_service.world_for(
            pack_service.find(self.settings), schemas.Requires.model_validate(manifest["requires"]))
        if entry is None:
            raise StudioError("The world of this storyline is not installed any more.")
        return entry.folder

    def _world_context(self, folder: Path) -> dict[str, dict]:
        """What a model needs to know about the world of a storyline."""
        world = self._world_folder(_read_json(folder / "pack" / "manifest.json"))
        if world is None:
            return {}
        return {name: _read_json(world / name) for name in studio.WORLD_PARTS}

    # --- drafts ---

    def create(self, brief: studio.Brief) -> str:
        requires = None
        if brief.kind == "storyline":
            world = next((w for w in self.worlds() if w["id"] == brief.world_id), None)
            if world is None:
                raise StudioError("Choose an installed world for the storyline.")
            requires = {"id": world["id"], "version": world["version"]}
        with self._lock:
            draft_id = secrets.token_hex(6)
            folder = self.root / draft_id
            manifest = {
                "format": "unwritten-pack", "format_version": schemas.FORMAT_VERSION, "kind": brief.kind,
                "id": self._pack_id(brief.title), "version": "0.1.0", "title": brief.title,
                "description": brief.conflict[:300], "language": "en", "author": AUTHOR, "requires": requires,
            }
            _write_json(folder / "pack" / "manifest.json", manifest)
            self._save(folder, {
                "id": draft_id, "brief": brief.model_dump(), "stage": studio.first_stage(brief),
                "written": [], "problem": "", "attempt": 0,
            })
        return draft_id

    def _pack_id(self, title: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
        if not slug[:1].isalpha():
            slug = f"story_{slug}".strip("_")
        slug = slug[:40]
        taken = {pack_id for pack_id, _ in pack_service.find(self.settings)}
        for path in self.root.glob("*/pack/manifest.json"):
            taken.add(_read_json(path)["id"])
        candidate, number = slug, 1
        while candidate in taken:
            number += 1
            candidate = f"{slug}_{number}"
        return candidate

    def drafts(self) -> list[dict]:
        rows = []
        for path in sorted(self.root.glob("*/draft.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            draft = _read_json(path)
            rows.append({"id": draft["id"], "title": draft["brief"]["title"], "kind": draft["brief"]["kind"],
                         "stage": draft["stage"]})
        return rows

    def view(self, draft_id: str) -> dict:
        with self._lock:
            folder, draft, brief = self._load(draft_id)
            report = self._report(folder, draft, brief)
            scenes = self._scenes(folder)
            return {
                "id": draft_id, "title": brief.title, "kind": brief.kind, "stage": draft["stage"],
                "running": draft_id in self._running, "attempt": draft["attempt"], "problem": draft["problem"],
                "errors": report.errors, "warnings": report.warnings,
                "report": report.render() if report.issues else "",
                "files": [name for name in self._files(folder)],
                "scenes": len(scenes), "scenes_written": len(set(draft["written"]) & set(scenes)),
                "installable": draft["stage"] in ("dialogue", "done") and report.errors == 0,
            }

    def delete(self, draft_id: str) -> None:
        with self._lock:
            self._idle(draft_id)
            shutil.rmtree(self._folder(draft_id))

    def _report(self, folder: Path, draft: dict, brief: studio.Brief) -> validator.Report:
        world = self._world_folder(_read_json(folder / "pack" / "manifest.json"))
        # Until the graph exists a draft is judged as unfinished.
        stage = draft["stage"]
        return studio.check(folder / "pack", stage, brief.kind, world)

    def _scenes(self, folder: Path) -> dict[str, tuple[str, dict]]:
        """Scene id to (file name, scene)."""
        scenes = {}
        for name, doc in self._files(folder).items():
            if validator.SCENE_PATH.match(name) and isinstance(doc.get("scenes"), list):
                for scene in doc["scenes"]:
                    if isinstance(scene, dict) and isinstance(scene.get("id"), str):
                        scenes[scene["id"]] = (name, scene)
        return scenes

    def _batch(self, folder: Path, draft: dict) -> dict[str, dict]:
        waiting = [(name, i) for i, (name, _) in self._scenes(folder).items() if i not in draft["written"]]
        scenes = self._scenes(folder)
        return {i: scenes[i][1] for _, i in sorted(waiting)[:studio.SCENES_PER_BATCH]}

    # --- the exchange with a model ---

    def prompt(self, draft_id: str) -> tuple[str, str]:
        with self._lock:
            folder, draft, brief = self._load(draft_id)
            if draft["stage"] == "done":
                raise StudioError("Everything is written. Install the campaign.")
            problems = draft["problem"]
            batch = {}
            files = self._files(folder)
            if draft["stage"] == "dialogue":
                batch = self._batch(folder, draft)
                # The words need the world and the flags, not the rest of the graph.
                files = {n: f for n, f in files.items() if n in (*studio.WORLD_PARTS, "story.json")}
            return studio.prompt(
                brief, draft["stage"], files, self._world_context(folder), batch, problems)

    def apply(self, draft_id: str, answer: str) -> None:
        """An answer pasted by the player."""
        with self._lock:
            self._idle(draft_id)
            self._apply(draft_id, answer)

    def _apply(self, draft_id: str, answer: str) -> bool:
        """Take one answer. True if it was accepted and the draft moved on."""
        folder, draft, brief = self._load(draft_id)
        stage = draft["stage"]
        if stage == "done":
            raise StudioError("Everything is written. Install the campaign.")
        try:
            if stage == "dialogue":
                accepted = self._take_scenes(folder, draft, brief, answer)
            else:
                accepted = self._take_files(folder, draft, brief, answer)
        except studio.AnswerError as error:
            draft["problem"] = str(error)
            accepted = False
        if accepted:
            draft["problem"] = ""
        self._save(folder, draft)
        return accepted

    def _take_files(self, folder: Path, draft: dict, brief: studio.Brief, answer: str) -> bool:
        for name, content in studio.answer_files(answer, draft["stage"], brief.kind).items():
            if content:
                _write_json(folder / "pack" / name, content)
            else:  # {} takes back a file of an earlier answer
                (folder / "pack" / name).unlink(missing_ok=True)
        report = self._report(folder, draft, brief)
        if report.errors:
            draft["problem"] = report.render()
            return False
        draft["stage"] = "graph" if draft["stage"] == "world" else "dialogue"
        return True

    def _take_scenes(self, folder: Path, draft: dict, brief: studio.Brief, answer: str) -> bool:
        batch = self._batch(folder, draft)
        rewritten = studio.answer_scenes(answer, batch)
        where = self._scenes(folder)
        before = {}
        for name in {where[i][0] for i in rewritten}:
            path = folder / "pack" / name
            before[path] = path.read_text(encoding="utf-8")
            doc = _read_json(path)
            doc["scenes"] = [rewritten.get(scene["id"], scene) for scene in doc["scenes"]]
            _write_json(path, doc)
        report = self._report(folder, draft, brief)
        if report.errors:
            for path, text in before.items():
                path.write_text(text, encoding="utf-8")
            draft["problem"] = report.render()
            return False
        draft["written"] += list(rewritten)
        if set(self._scenes(folder)) <= set(draft["written"]):
            draft["stage"] = "done"
        return True

    # --- automatic writing ---

    def start(self, draft_id: str) -> None:
        """Let the configured model write the rest of the draft in the background."""
        if not self.llm.configured:
            raise StudioError("No model server is set up. Copy the prompt into a chat instead.")
        with self._lock:
            self._idle(draft_id)
            _, draft, _ = self._load(draft_id)
            if draft["stage"] == "done":
                raise StudioError("Everything is written. Install the campaign.")
            if self._running:
                raise Busy("The model is writing another draft.")
            self._running.add(draft_id)
        threading.Thread(target=self._write, args=(draft_id,), daemon=True).start()

    def _write(self, draft_id: str) -> None:
        failed = 0
        try:
            while failed < ATTEMPTS:
                with self._lock:
                    folder, draft, _ = self._load(draft_id)
                    if draft["stage"] == "done":
                        break
                    draft["attempt"] = failed + 1
                    self._save(folder, draft)
                    system, user = self.prompt(draft_id)
                answer = self.llm.complete(system, user)  # minutes; nothing is locked
                with self._lock:
                    failed = 0 if self._apply(draft_id, answer) else failed + 1
        except (LLMError, StudioError, OSError) as error:
            self._note(draft_id, str(error))
        except Exception:
            log.exception("Studio draft %s", draft_id)
            self._note(draft_id, "Something went wrong on the server. See its log.")
        finally:
            self._running.discard(draft_id)

    def _note(self, draft_id: str, problem: str) -> None:
        with self._lock:
            try:
                folder, draft, _ = self._load(draft_id)
            except Missing:
                return
            draft["problem"] = problem
            self._save(folder, draft)

    # --- editing by hand ---

    def read_file(self, draft_id: str, name: str) -> str:
        folder = self._folder(draft_id)
        if name not in self._files(folder):
            raise Missing("No such file.")
        return (folder / "pack" / name).read_text(encoding="utf-8")

    def write_file(self, draft_id: str, name: str, text: str) -> None:
        with self._lock:
            self._idle(draft_id)
            folder, draft, brief = self._load(draft_id)
            if name not in self._files(folder):
                raise Missing("No such file.")
            (folder / "pack" / name).write_text(text, encoding="utf-8")
            # A hand fix can be what the step was waiting for.
            if draft["stage"] in ("world", "graph") and not self._report(folder, draft, brief).errors:
                draft["stage"] = "graph" if draft["stage"] == "world" else "dialogue"
            draft["problem"] = ""
            self._save(folder, draft)

    # --- out of the Studio ---

    def _ready(self, draft_id: str) -> Path:
        self._idle(draft_id)
        folder, draft, brief = self._load(draft_id)
        if draft["stage"] not in ("dialogue", "done") or self._report(folder, draft, brief).errors:
            raise StudioError("The campaign is not ready: finish the story graph and fix all errors.")
        return folder / "pack"

    def export(self, draft_id: str, target: Path) -> str:
        """Zip the draft into `target` and return the file name to offer."""
        with self._lock:
            pack = self._ready(draft_id)
            pack_service.export(pack, target)
            manifest = _read_json(pack / "manifest.json")
            return f"{manifest['id']}-{manifest['version']}{pack_service.SUFFIX}"

    def install(self, draft_id: str) -> dict:
        with self._lock:
            pack = self._ready(draft_id)
            with tempfile.TemporaryDirectory(prefix=".studio-", dir=self.settings.data_dir) as temporary:
                archive = Path(temporary) / "pack.zip"
                pack_service.export(pack, archive)
                try:
                    # A changed campaign needs a new version, or saves of the old one would break.
                    while pack_service.inspect(self.settings, archive)["status"] == "conflict":
                        manifest = _read_json(pack / "manifest.json")
                        major, minor, patch = pack_service.version_key(manifest["version"])
                        _write_json(pack / "manifest.json", manifest | {"version": f"{major}.{minor}.{patch + 1}"})
                        pack_service.export(pack, archive)
                    return pack_service.install(self.settings, archive)
                except pack_service.PackError as error:
                    raise StudioError(str(error)) from error
