"""Decode supported files locally and extract a small, bounded visual sample."""

import io
import json
import math
import re
import subprocess
from dataclasses import dataclass

from PIL import Image, ImageOps

IMAGE_FORMATS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".gif": "GIF",
}
VIDEO_FORMATS = {
    ".mp4": "mov",
    ".mov": "mov",
    ".mkv": "matroska",
    ".webm": "matroska",
    ".avi": "avi",
}
MAX_SIDE = 768
MAX_IMAGE_PIXELS = 30_000_000
MAX_IMAGE_BYTES = 40 * 1024**2
MAX_VIDEO_BYTES = 1024**3

# Read the first decoded frame's timestamp from FFmpeg showinfo output.
FRAME_TIME = re.compile(rb"\bn:\s*0\b[^\r\n]*?\bpts_time:([-+0-9.eE]+)")


class MediaError(Exception):
    """A media failure safe to show without revealing a local path."""


@dataclass(frozen=True)
class Frame:
    seconds: float
    image: bytes


def image_bytes(path):
    """Return a resized JPEG of a supported photo (first frame for GIF/WebP)."""
    try:
        if path.stat().st_size > MAX_IMAGE_BYTES:
            raise MediaError("Image trop volumineuse (limite de 40 Mio).")
        with Image.open(path, formats=[IMAGE_FORMATS[path.suffix.lower()]]) as source:
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise MediaError("Image trop grande (limite de 30 mégapixels).")
            image = ImageOps.exif_transpose(source)
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "#ffffff")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            output = io.BytesIO()
            rgb.save(output, format="JPEG", quality=85)
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise MediaError("Image illisible ou format non pris en charge.") from error


def _run(args, remaining):
    try:
        return subprocess.run(
            args,
            check=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=min(15, remaining()),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError as error:
        raise MediaError("FFmpeg et ffprobe sont nécessaires à la lecture vidéo.") from error
    except subprocess.TimeoutExpired as error:
        raise MediaError("Le décodage vidéo a dépassé son délai.") from error
    except (subprocess.CalledProcessError, OSError) as error:
        raise MediaError("Vidéo illisible ou codec non pris en charge.") from error


def video_frames(path, *, ffmpeg, ffprobe, remaining, checkpoint):
    """Yield up to three distinct frames at the start and thirds of the video."""
    if path.stat().st_size > MAX_VIDEO_BYTES:
        raise MediaError("Vidéo trop volumineuse (limite de 1 Gio).")
    demuxer = VIDEO_FORMATS[path.suffix.lower()]
    # Force a known container and do not open URLs or playlist formats.
    source = ["-protocol_whitelist", "file", "-f", demuxer, "-i", str(path)]
    checkpoint()
    probe = _run(
        [
            ffprobe,
            "-v",
            "error",
            *source,
            "-select_streams",
            "V:0",
            "-show_entries",
            "format=duration:stream=duration,codec_type",
            "-of",
            "json",
        ],
        remaining,
    )
    try:
        data = json.loads(probe.stdout)
        stream = data["streams"][0]
        if stream["codec_type"] != "video":
            raise ValueError
        duration = float(stream.get("duration", data.get("format", {}).get("duration")))
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise MediaError("Durée ou piste vidéo indisponible.") from error

    seen = set()
    for offset in (0, duration / 3, duration * 2 / 3):
        checkpoint()
        decoded = _run(
            [
                ffmpeg,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "info",
                "-copyts",
                "-start_at_zero",
                "-ss",
                f"{offset:.6f}",
                "-threads",
                "1",
                *source,
                "-map",
                "0:V:0",
                "-an",
                "-sn",
                "-dn",
                "-filter_threads",
                "1",
                "-vf",
                "scale='min(768,iw)':'min(768,ih)':force_original_aspect_ratio=decrease,showinfo",
                "-frames:v",
                "1",
                "-c:v",
                "mjpeg",
                "-threads",
                "1",
                "-f",
                "image2pipe",
                "pipe:1",
            ],
            remaining,
        )
        match = FRAME_TIME.search(decoded.stderr)
        if not decoded.stdout or not match:
            continue
        seconds = max(0.0, round(float(match.group(1)), 3))
        if seconds not in seen:
            seen.add(seconds)
            yield Frame(seconds, decoded.stdout)
    if not seen:
        raise MediaError("Aucune image vidéo horodatée n’a pu être extraite.")
