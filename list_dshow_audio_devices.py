"""
Windows: list FFmpeg DirectShow audio device names (for reel_farsi_to_txt.py AUDIO_DEVICE).

Run:
  python list_dshow_audio_devices.py

FFmpeg prints device lists to stderr; loopback sources are often named like
\"Stereo Mix (...)\" or virtual cable outputs.
"""
from __future__ import annotations

import shutil
import subprocess
import sys


def main() -> int:
    if sys.platform != "win32":
        print("This helper is for Windows only.", file=sys.stderr)
        return 1

    if shutil.which("ffmpeg") is None:
        print("ffmpeg was not found on PATH.", file=sys.stderr)
        return 1

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-list_devices",
        "true",
        "-f",
        "dshow",
        "-i",
        "dummy",
    ]
    # Device enumeration is emitted on stderr
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stderr:
        print(result.stderr, end="")
    if result.stdout:
        print(result.stdout, end="")
    return 0 if result.returncode in (0, 1) else result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
