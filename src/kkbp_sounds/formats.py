"""The output Formats and their Quality levels, as ffmpeg arguments.

Imports only the standard library.
"""

from __future__ import annotations

from dataclasses import dataclass

QUALITIES = ("small", "standard", "high")


@dataclass(frozen=True)
class Format:
    id: str
    label: str
    ext: str                              # the file extension, without the dot
    muxer: str                            # ffmpeg's -f, so a part file needn't carry the real extension
    codec: str
    quality: dict[str, list[str]] | None  # Quality -> encoder options; None for a lossless Format
    note: str                             # what each Quality means, for the UI

    @property
    def lossless(self) -> bool:
        return self.quality is None

    def encode_args(self, quality: str = "standard") -> list[str]:
        args = ["-c:a", self.codec]
        if self.quality is not None:
            if quality not in self.quality:
                raise ValueError(f"unknown quality {quality!r}; use one of {', '.join(QUALITIES)}")
            args += self.quality[quality]
        return args


FORMATS: dict[str, Format] = {f.id: f for f in (
    Format("ogg", "Ogg Vorbis", "ogg", "ogg", "libvorbis",
           {"small": ["-q:a", "3"], "standard": ["-q:a", "6"], "high": ["-q:a", "8"]},
           "about 112, 192 or 256 kbps (VBR)"),
    Format("opus", "Opus", "opus", "opus", "libopus",
           {"small": ["-b:a", "64k"], "standard": ["-b:a", "128k"], "high": ["-b:a", "192k"]},
           "64, 128 or 192 kbps"),
    Format("mp3", "MP3", "mp3", "mp3", "libmp3lame",
           {"small": ["-q:a", "5"], "standard": ["-q:a", "2"], "high": ["-q:a", "0"]},
           "about 130, 190 or 245 kbps (VBR)"),
    Format("aac", "AAC (.m4a)", "m4a", "ipod", "aac",
           {"small": ["-b:a", "96k"], "standard": ["-b:a", "192k"], "high": ["-b:a", "256k"]},
           "96, 192 or 256 kbps"),
    Format("flac", "FLAC", "flac", "flac", "flac", None, "lossless"),
    Format("wav", "WAV", "wav", "wav", "pcm_s16le", None, "uncompressed 16-bit"),
)}

DEFAULT_FORMAT = "ogg"
DEFAULT_QUALITY = "standard"
