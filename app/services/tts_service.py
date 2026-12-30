"""The narrator's voice: Kokoro on the CPU, every line synthesised once and cached on disk."""
import hashlib
import re
import threading
from pathlib import Path

MODEL_FILE = "kokoro-v1.0.onnx"
VOICES_FILE = "voices-v1.0.bin"
MODEL_VERSION = "kokoro-v1.0"
FORMATS = {"ogg": ("OGG", "VORBIS", "audio/ogg"), "mp3": ("MP3", "MPEG_LAYER_III", "audio/mpeg")}


class Unavailable(RuntimeError):
    """The voice model is not installed."""


def spoken_text(text: str, overrides: dict[str, str]) -> str:
    """Apply the campaign's pronunciation list to whole words. The screen keeps the original."""
    for word, sound in overrides.items():
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda _: sound, text)
    return text


class Narrator:
    def __init__(self, model_dir: Path, cache_dir: Path, audio_format: str = "ogg"):
        if audio_format not in FORMATS:
            raise ValueError(f"AUDIO_FORMAT must be one of {', '.join(FORMATS)}")
        self.model = model_dir / MODEL_FILE
        self.voices = model_dir / VOICES_FILE
        self.cache_dir = cache_dir
        self.audio_format = audio_format
        self.media_type = FORMATS[audio_format][2]
        self._engine = None
        self._lock = threading.Lock()  # one synthesis at a time is all a home server can take

    @property
    def available(self) -> bool:
        return self.model.is_file() and self.voices.is_file()

    def path(self, campaign: str, voice: str, speed: float, text: str) -> Path:
        key = f"kokoro|{MODEL_VERSION}|{voice}|{speed:.2f}|{text}"
        name = hashlib.sha256(key.encode()).hexdigest()
        return self.cache_dir / campaign / f"{name}.{self.audio_format}"

    def speak(self, campaign: str, voice: str, speed: float, text: str) -> Path:
        """Return the audio file for a line, making it first if it is not cached."""
        target = self.path(campaign, voice, speed, text)
        with self._lock:
            if not target.is_file():
                self._write(target, *self._synthesise(voice, speed, text))
        return target

    def _synthesise(self, voice: str, speed: float, text: str):
        if self._engine is None:
            if not self.available:
                raise Unavailable("The voice model is not installed.")
            from kokoro_onnx import Kokoro

            self._engine = Kokoro(str(self.model), str(self.voices))
        language = "en-gb" if voice.startswith("b") else "en-us"
        return self._engine.create(text, voice=voice, speed=speed, lang=language)

    def _write(self, target: Path, samples, rate: int) -> None:
        import soundfile

        container, codec, _ = FORMATS[self.audio_format]
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        soundfile.write(partial, samples, rate, format=container, subtype=codec)
        partial.replace(target)  # a half-written file is never served
