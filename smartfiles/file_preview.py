"""Read a bounded copy of a file from an authorized saved inventory."""

import os
import stat
from datetime import UTC, datetime
from io import BytesIO
from pathlib import PurePosixPath

from .safety import allowed_folder, is_link

MAX_BYTES = 16 * 1024 * 1024


def thumbnail(data, extension):
    from PIL import Image, ImageOps
    from smartfiles_ai.media import IMAGE_FORMATS, MAX_IMAGE_PIXELS

    if extension not in IMAGE_FORMATS:
        raise ValueError
    try:
        with Image.open(BytesIO(data), formats=[IMAGE_FORMATS[extension]]) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError
            image.thumbnail((420, 300))
            output = BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(output, "JPEG", quality=82)
            return output.getvalue()
    except Image.DecompressionBombError as error:
        raise ValueError from error


class ChangedFile(Exception):
    pass


class LargeFile(Exception):
    pass


def inventory_path(root, relative):
    name = PurePosixPath(relative)
    if (
        not name.parts
        or name.is_absolute()
        or "\\" in relative
        or any(part in {".", ".."} or ":" in part for part in name.parts)
    ):
        raise PermissionError
    path = root.joinpath(*name.parts)
    allowed_folder(str(path.parent), [str(root)])
    return path


def open_regular(path):
    if is_link(path) or not path.is_file():
        raise PermissionError
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    return (
        path.open("rb")
        if os.name == "nt"
        else open(
            path,
            "rb",
            opener=lambda file, _: os.open(file, flags),
        )
    )


def check_entry(info, entry):
    if not stat.S_ISREG(info.st_mode):
        raise PermissionError
    modified_at = datetime.fromtimestamp(info.st_mtime, UTC).isoformat()
    if info.st_size != entry["size_bytes"] or modified_at != entry["modified_at"]:
        raise ChangedFile


def read_inventory_file(root, entry):
    path = inventory_path(root, entry["path"])
    with open_regular(path) as source:
        info = os.fstat(source.fileno())
        check_entry(info, entry)
        if info.st_size > MAX_BYTES:
            raise LargeFile
        data = source.read(MAX_BYTES + 1)
        after = os.fstat(source.fileno())
        if len(data) != info.st_size or after.st_mtime_ns != info.st_mtime_ns:
            raise ChangedFile
        return data
