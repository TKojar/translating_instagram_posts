# translating_instagram_posts

Windows-only tool: open an Instagram **Reel** in Chromium (Playwright), record **system audio** with FFmpeg (DirectShow), transcribe **Farsi** with the OpenAI speech-to-text API, translate to English, and save a `.txt` file.

## Requirements

- Windows 10/11
- Python 3.9+
- [FFmpeg](https://ffmpeg.org/) on your `PATH`
- A loopback-capable audio input (e.g. **Stereo Mix** enabled in Sound settings, or a virtual cable such as VB-Audio)
- [OpenAI API key](https://platform.openai.com/api-keys)

## Install

```bash
pip install -r requirements.txt
playwright install chromium
```

Copy `.env.example` to `.env` and set `OPENAI_API_KEY` (never commit `.env`).

## Configure audio (Windows)

1. List DirectShow devices FFmpeg can use:

   ```bash
   python list_dshow_audio_devices.py
   ```

2. Set `AUDIO_DEVICE` in `reel_farsi_to_txt.py` to the exact **audio** device name (often `Stereo Mix (Realtek(R) Audio)` or similar).

## Run

```bash
python reel_farsi_to_txt.py "https://www.instagram.com/reel/REEL_ID/"
```

Outputs are written under `outputs/` (audio `.wav` and transcript `.txt`). Large uploads may hit the API’s per-file size limit; short Reels are a good fit.

## Files

| File | Purpose |
|------|--------|
| `reel_farsi_to_txt.py` | Main script |
| `list_dshow_audio_devices.py` | Helper to print FFmpeg audio device names |
| `requirements.txt` | Python dependencies |
| `.env.example` | Environment template |

## License

Use at your own risk; respect Instagram’s terms of service and applicable laws when capturing or processing content.
