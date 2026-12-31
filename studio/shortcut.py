"""SudoClip's icon: the owner's own picture for it."""
import io

from . import config

MY_PNG, MY_ICO = config.DATA_DIR / "icon.png", config.DATA_DIR / "icon.ico"      # the owner's own, when they uploaded one
ICON_MAX_MB = 5


def icon_version() -> int:
    """Changes with every upload, so pages show the new icon; 0 while the usual one is used."""
    try:
        return int(MY_PNG.stat().st_mtime)
    except OSError:
        return 0


def set_icon(data: bytes):
    """Use this picture as the icon: made square (nothing cut off) and saved in the sizes the browser and an older desktop icon need."""
    from PIL import Image, ImageOps
    if len(data) > ICON_MAX_MB * 1024 * 1024:
        raise ValueError(f"That picture is too big. It can be up to {ICON_MAX_MB} MB.")
    try:
        im = Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP", "ICO"))
        if im.width * im.height > 40_000_000:
            raise ValueError("size")
        im = ImageOps.exif_transpose(im).convert("RGBA")
    except Exception:  # noqa: BLE001 - whatever is wrong with the file, the answer is the same
        raise ValueError("That isn't a picture SudoClip can use. Try a PNG, JPG, WebP or ICO file.")
    im = ImageOps.pad(im, (512, 512), color=(0, 0, 0, 0))
    for path, how in ((MY_ICO, {"format": "ICO", "sizes": [(n, n) for n in (16, 24, 32, 48, 64, 128, 256)]}), (MY_PNG, {"format": "PNG"})):
        tmp = path.with_suffix(".tmp")
        im.save(tmp, **how)
        tmp.replace(path)


def clear_icon():
    MY_PNG.unlink(missing_ok=True)
    MY_ICO.unlink(missing_ok=True)
