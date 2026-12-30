"""Runtime settings read from environment variables."""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "saves" / "unwritten.db"

    @property
    def data_subdirs(self) -> list[Path]:
        return [self.data_dir / name for name in ("content", "saves", "audio_cache", "images")]


def load_settings() -> Settings:
    return Settings(data_dir=Path(os.environ.get("DATA_DIR") or "data"))
