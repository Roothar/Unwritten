"""Runtime settings read from environment variables."""
import os
from dataclasses import dataclass
from pathlib import Path


BUNDLED_PACKS = Path(__file__).resolve().parent.parent / "content" / "campaigns"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    bundled_packs: Path = BUNDLED_PACKS
    tts_model_dir: Path = Path("models")
    audio_format: str = "ogg"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "saves" / "unwritten.db"

    @property
    def data_subdirs(self) -> list[Path]:
        return [self.data_dir / name for name in ("content", "saves", "audio_cache", "images")]


def load_settings() -> Settings:
    return Settings(
        data_dir=Path(os.environ.get("DATA_DIR") or "data"),
        tts_model_dir=Path(os.environ.get("TTS_MODEL_DIR") or "models"),
        audio_format=os.environ.get("AUDIO_FORMAT") or "ogg",
    )
