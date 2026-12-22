"""Copy text to the Windows clipboard from WSL, through clip.exe."""

import shutil
import subprocess
from pathlib import Path

from ..errors import ClipboardError

FALLBACKS = ("/mnt/c/Windows/System32/clip.exe", "/mnt/c/WINDOWS/system32/clip.exe")


def find_clip():
    found = shutil.which("clip.exe")
    if found:
        return found
    for path in FALLBACKS:
        if Path(path).is_file():
            return path
    return None


def copy(text, clip=None, run=subprocess.run):
    clip = clip or find_clip()
    if not clip:
        raise ClipboardError("clip.exe not found (not running in WSL?)")
    # clip.exe reads UTF-16LE; no byte-order mark (it would be pasted as a character).
    # Windows line endings, for Teams/Outlook.
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le")
    try:
        result = run([clip], input=data, capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ClipboardError(f"clip.exe failed: {e}")
    if result.returncode != 0:
        raise ClipboardError(f"clip.exe failed with exit code {result.returncode}")
