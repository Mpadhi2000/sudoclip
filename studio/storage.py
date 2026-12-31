"""Where SudoClip keeps everything, and how full that disk is.

Everything SudoClip makes or downloads lives in one folder: the videos, the clips, the recordings, the list of
creators, the database and the speech model. By default that is the "data" folder inside SudoClip's own folder;
SUDOCLIP_DATA in .env puts it somewhere else (see config.py)."""
import os
import shutil
import time
from pathlib import Path

from . import config, load

_used = {"at": 0.0, "bytes": 0}


def _size(folder: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(folder):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def used_bytes() -> int:
    """How much SudoClip's folder holds. Added up at most once a minute."""
    if time.time() - _used["at"] > 60:
        _used.update(at=time.time(), bytes=_size(config.DATA_DIR))
    return _used["bytes"]


def drive_of(path: Path) -> str:
    p = Path(path).resolve()
    return p.drive or p.anchor or str(p)


def full_message() -> str:
    """What to tell someone when there is no room for a new video: which drive, how much is left, what to do."""
    try:
        free = shutil_free(config.DATA_DIR)
    except OSError:
        free = 0.0
    return (f"The drive SudoClip saves to ({drive_of(config.DATA_DIR)}) is almost full: {free:.1f} GB free, and SudoClip needs "
            f"at least {load.MIN_FREE_DISK_GB:g} GB to make clips safely. Delete downloaded videos "
            f"in Settings, Storage, or free up space on that drive.")


def shutil_free(path: Path) -> float:
    return shutil.disk_usage(path).free / 1e9


def info() -> dict:
    try:
        u = shutil.disk_usage(config.DATA_DIR)
        free, total = u.free / 1e9, u.total / 1e9
    except OSError:
        free, total = 0.0, 0.0
    return {"free_gb": round(free, 1), "total_gb": round(total, 1), "used_gb": round(used_bytes() / 1e9, 2),
            "min_free_gb": load.MIN_FREE_DISK_GB, "full": free < load.MIN_FREE_DISK_GB}
