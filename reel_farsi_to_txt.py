"""
Windows-only: open an Instagram Reel in Chromium (Playwright), record system audio
via FFmpeg DirectShow, transcribe Farsi with OpenAI, translate to English, write .txt.
"""
from __future__ import annotations

import os
import re
import sys
import time
import signal
import shutil
import subprocess
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
from openai import OpenAI
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


# =========================
# CONFIG
# =========================
# Windows DirectShow audio input device name.
# Examples:
#   "Stereo Mix (Realtek(R) Audio)"
#   "CABLE Output (VB-Audio Virtual Cable)"
AUDIO_DEVICE = "Stereo Mix (Realtek(R) Audio)"

# How long to play / record, in seconds.
# Keep this slightly longer than a typical reel.
RECORD_SECONDS = 45

# Output folder
OUTPUT_DIR = Path("outputs")

# OpenAI models
TRANSCRIBE_MODEL = "gpt-4o-transcribe"
TRANSLATE_MODEL = "gpt-5.4-mini"  # override with OPENAI_TRANSLATE_MODEL if needed


# =========================
# HELPERS
# =========================
def _translate_model() -> str:
    return os.getenv("OPENAI_TRANSLATE_MODEL", TRANSLATE_MODEL)


def ensure_tools() -> None:
    """Check that ffmpeg is installed."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg was not found on PATH. Install FFmpeg and make sure 'ffmpeg' works in your terminal."
        )


def sanitize_filename(text: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9_-]+", "_", text)
    return text[:80].strip("_") or "reel"


def record_system_audio_windows(audio_path: Path, seconds: int) -> None:
    """
    Record system audio using FFmpeg + DirectShow on Windows.
    This expects AUDIO_DEVICE to be a valid loopback-capable input device.
    """
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "dshow",
        "-i",
        f"audio={AUDIO_DEVICE}",
        "-t",
        str(seconds),
        "-ac",
        "1",
        "-ar",
        "16000",
        str(audio_path),
    ]

    print("Starting audio capture...")
    print(" ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(
            "FFmpeg audio capture failed.\n\n"
            f"STDOUT:\n{result.stdout}\n\nSTDERR:\n{result.stderr}\n"
        )


def start_audio_capture_process(audio_path: Path) -> subprocess.Popen:
    """
    Start FFmpeg recording in the background so we can launch playback while recording.
    """
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "dshow",
        "-i",
        f"audio={AUDIO_DEVICE}",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(audio_path),
    ]
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=False,
        creationflags=creationflags,
    )


def stop_audio_capture_process(proc: subprocess.Popen) -> None:
    """
    Gracefully stop FFmpeg so the file is finalized correctly.
    Tries stdin 'q' first (FFmpeg interactive quit), then signals, then kill.
    """
    if proc.poll() is not None:
        return

    try:
        if proc.stdin:
            proc.stdin.write(b"q")
            proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass

    try:
        proc.wait(timeout=15)
        return
    except subprocess.TimeoutExpired:
        pass

    if os.name == "nt":
        try:
            proc.send_signal(signal.CTRL_BREAK_EVENT)
        except (OSError, ValueError):
            proc.terminate()
    else:
        proc.send_signal(signal.SIGINT)

    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def play_instagram_reel(url: str, playback_seconds: int) -> None:
    """
    Open the Reel and try to play it in Chromium.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.set_default_timeout(30000)

        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(5000)

            # Try common consent / cookie buttons
            for label in ["Allow all cookies", "Allow all", "Accept", "Accept All"]:
                try:
                    page.get_by_role("button", name=label).click(timeout=2000)
                    page.wait_for_timeout(1000)
                    break
                except Exception:
                    pass

            # Try clicking visible play-ish buttons first
            clicked = False
            selectors = [
                'svg[aria-label="Play"]',
                '[aria-label="Play"]',
                'button[aria-label="Play"]',
                "video",
            ]

            for sel in selectors:
                try:
                    page.locator(sel).first.click(timeout=3000)
                    clicked = True
                    break
                except Exception:
                    pass

            # Fallback: press space to play
            if not clicked:
                page.keyboard.press("Space")

            page.wait_for_timeout(playback_seconds * 1000)

        except PlaywrightTimeoutError as e:
            raise RuntimeError(f"Browser automation timed out: {e}") from e
        finally:
            browser.close()


def transcribe_farsi_audio(audio_path: Path, client: OpenAI) -> str:
    """
    Transcribe Persian/Farsi audio into Persian text.
    """
    with audio_path.open("rb") as f:
        transcript = client.audio.transcriptions.create(
            model=TRANSCRIBE_MODEL,
            file=f,
            language="fa",
        )
    return transcript.text


def translate_to_english(farsi_text: str, client: OpenAI) -> str:
    """
    Translate Persian transcript into natural English.
    """
    prompt = (
        "Translate the following Persian (Farsi) transcript into natural English. "
        "Preserve meaning, tone, slang, and implied context where possible. "
        "If something is unclear, keep the translation conservative and add a short [unclear] note.\n\n"
        f"Persian transcript:\n{farsi_text}"
    )

    response = client.responses.create(
        model=_translate_model(),
        input=prompt,
    )
    return response.output_text.strip()


def write_output_txt(
    output_path: Path, source_url: str, farsi_text: str, english_text: str
) -> None:
    content = (
        f"Source: {source_url}\n"
        f"Generated: {datetime.now().isoformat()}\n"
        f"Language: Persian (Farsi)\n\n"
        f"=== Original Transcript (Farsi) ===\n"
        f"{farsi_text}\n\n"
        f"=== English Translation ===\n"
        f"{english_text}\n"
    )
    output_path.write_text(content, encoding="utf-8")


def process_reel(url: str) -> Path:
    if sys.platform != "win32":
        raise RuntimeError("This script is intended for Windows only.")

    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is missing. Put it in your .env file.")

    ensure_tools()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    slug = sanitize_filename(
        url.split("/")[-2] if "/reels/" in url or "/reel/" in url else "instagram_reel"
    )
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    audio_path = OUTPUT_DIR / f"{slug}_{ts}.wav"
    txt_path = OUTPUT_DIR / f"{slug}_{ts}.txt"

    client = OpenAI(api_key=api_key)

    ffmpeg_proc: subprocess.Popen | None = None
    ffmpeg_stderr_log = ""
    try:
        print("Launching system audio capture...")
        ffmpeg_proc = start_audio_capture_process(audio_path)

        # Give FFmpeg a moment to initialize
        time.sleep(2)

        print("Opening Instagram Reel and playing audio...")
        play_instagram_reel(url, playback_seconds=RECORD_SECONDS)

    finally:
        if ffmpeg_proc is not None:
            print("Stopping system audio capture...")
            stop_audio_capture_process(ffmpeg_proc)
            if ffmpeg_proc.stderr is not None:
                try:
                    err = ffmpeg_proc.stderr.read()
                    if err:
                        ffmpeg_stderr_log = err.decode("utf-8", errors="replace")
                except OSError:
                    pass
            if ffmpeg_proc.stdout is not None:
                try:
                    ffmpeg_proc.stdout.close()
                except OSError:
                    pass
            if ffmpeg_proc.stderr is not None:
                try:
                    ffmpeg_proc.stderr.close()
                except OSError:
                    pass

    if not audio_path.exists() or audio_path.stat().st_size == 0:
        hint = (
            "\n\nNo usable WAV was written. Common causes:\n"
            '- AUDIO_DEVICE in reel_farsi_to_txt.py does not match a real device '
            '(run: python list_dshow_audio_devices.py).\n'
            "- Windows has no loopback source yet: enable **Stereo Mix** in Sound settings, "
            "or install **VB-Audio Virtual Cable** and record from its output device.\n"
        )
        detail = f"\nFFmpeg stderr:\n{ffmpeg_stderr_log}\n" if ffmpeg_stderr_log else ""
        raise RuntimeError("No audio file was captured." + hint + detail)

    print(f"Captured audio: {audio_path}")

    print("Transcribing Farsi audio...")
    farsi_text = transcribe_farsi_audio(audio_path, client)
    print("Transcript complete.")

    print("Translating to English...")
    english_text = translate_to_english(farsi_text, client)
    print("Translation complete.")

    write_output_txt(txt_path, url, farsi_text, english_text)
    print(f"Saved text output: {txt_path}")
    return txt_path


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage:")
        print(
            '  python reel_farsi_to_txt.py "https://www.instagram.com/reels/XXXXX/"'
        )
        sys.exit(1)

    url = sys.argv[1].strip()
    process_reel(url)


if __name__ == "__main__":
    main()
