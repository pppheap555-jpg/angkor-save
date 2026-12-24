from __future__ import annotations

import os
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
DOWNLOAD_DIR = Path(os.getenv("ANGKOR_SAVE_DOWNLOAD_DIR", str(BASE_DIR / "downloads")))
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_QUALITIES = (360, 480, 720, 1080)
ALLOWED_AUDIO_BITRATES = (128, 192, 320)

MAX_DURATION_SECONDS = int(os.getenv("ANGKOR_SAVE_MAX_DURATION", "10800"))  # 3 hours
MAX_FILESIZE_MB = int(os.getenv("ANGKOR_SAVE_MAX_FILESIZE_MB", "1500"))
DOWNLOAD_TTL_SECONDS = int(os.getenv("ANGKOR_SAVE_FILE_TTL", "3600"))
MAX_CONCURRENT_JOBS = int(os.getenv("ANGKOR_SAVE_MAX_CONCURRENT", "3"))

NODE_BIN = (
    os.getenv("ANGKOR_SAVE_NODE_BIN")
    or shutil.which("node")
    or ("/opt/nvm/current/bin/node" if Path("/opt/nvm/current/bin/node").exists() else None)
)
FFMPEG_BIN = os.getenv("ANGKOR_SAVE_FFMPEG_BIN") or shutil.which("ffmpeg")
COOKIES_FILE = os.getenv("ANGKOR_SAVE_COOKIES_FILE") or None

