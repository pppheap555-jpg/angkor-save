from __future__ import annotations

import asyncio
import glob
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import yt_dlp

from . import config
from .errors import AppError, map_ytdlp_error
from .validators import (
    ParsedMediaURL,
    ascii_fallback_filename,
    parse_and_validate_url,
    sanitize_filename,
)

ModeKind = Literal["video", "mp3"]
JobStatus = Literal["queued", "inspecting", "downloading", "converting", "ready", "error", "cancelled"]


@dataclass
class DownloadJob:
    job_id: str
    url: str
    platform: str
    platform_label_km: str
    platform_label_en: str
    mode: ModeKind
    quality: int
    audio_bitrate: int
    status: JobStatus = "queued"
    progress: float = 0.0
    stage_label_km: str = "កំពុងរៀបចំការងារ..."
    stage_label_en: str = "Preparing job..."
    speed_text: Optional[str] = None
    eta_seconds: Optional[int] = None
    title: Optional[str] = None
    uploader: Optional[str] = None
    duration: Optional[int] = None
    thumbnail_url: Optional[str] = None
    license_info: Optional[str] = None
    actual_quality_label: Optional[str] = None
    file_path: Optional[Path] = None
    filename: Optional[str] = None
    ascii_filename: Optional[str] = None
    mime_type: Optional[str] = None
    file_size: Optional[int] = None
    error: Optional[dict] = None
    cancelled: bool = False
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    expires_at: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "url": self.url,
            "platform": self.platform,
            "platform_label_km": self.platform_label_km,
            "platform_label_en": self.platform_label_en,
            "mode": self.mode,
            "quality": self.quality,
            "audio_bitrate": self.audio_bitrate,
            "status": self.status,
            "progress": round(self.progress, 1),
            "stage_label_km": self.stage_label_km,
            "stage_label_en": self.stage_label_en,
            "speed_text": self.speed_text,
            "eta_seconds": self.eta_seconds,
            "title": self.title,
            "uploader": self.uploader,
            "duration": self.duration,
            "thumbnail_url": self.thumbnail_url,
            "license_info": self.license_info,
            "actual_quality_label": self.actual_quality_label,
            "filename": self.filename,
            "ascii_filename": self.ascii_filename,
            "mime_type": self.mime_type,
            "file_size": self.file_size,
            "download_url": f"/api/files/{self.job_id}" if self.status == "ready" else None,
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "expires_at": self.expires_at,
        }


def _short_edge(fmt: dict) -> int:
    w = fmt.get("width") or 0
    h = fmt.get("height") or 0
    if w and h:
        return min(int(w), int(h))
    return int(h or w or 0)


def _format_size(fmt: dict) -> Optional[int]:
    val = fmt.get("filesize") or fmt.get("filesize_approx")
    if isinstance(val, (int, float)) and val > 0:
        return int(val)
    return None


def _codec_rank(vcodec: Optional[str]) -> int:
    vc = (vcodec or "").lower()
    if vc.startswith(("avc", "h264")):
        return 3
    if vc.startswith(("hvc", "hev", "h265")):
        return 2
    if vc.startswith(("vp9", "vp09")):
        return 1
    return 0


def _audio_rank(fmt: dict) -> tuple:
    ac = (fmt.get("acodec") or "").lower()
    ext = (fmt.get("ext") or "").lower()
    is_aac = 1 if ("mp4a" in ac or "aac" in ac or ext == "m4a") else 0
    abr = fmt.get("abr") or fmt.get("tbr") or 0
    return (is_aac, float(abr))


def _base_ydl_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 25,
        "retries": 2,
        "fragment_retries": 3,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            )
        },
    }
    if config.NODE_BIN:
        opts["js_runtimes"] = {"node": {"path": config.NODE_BIN}}
    if config.FFMPEG_BIN:
        opts["ffmpeg_location"] = str(Path(config.FFMPEG_BIN).parent)
    if config.COOKIES_FILE and Path(config.COOKIES_FILE).is_file():
        opts["cookiefile"] = config.COOKIES_FILE
    return opts


def _select_video_format(formats: List[dict], target_quality: int) -> tuple[str, str, Optional[int], bool]:
    """
    Returns (format_selector, actual_quality_label, estimated_size_bytes, is_hevc).
    Handles both landscape YouTube (1920x1080) and portrait Shorts/TikTok (1080x1920, 720x1280, 576x1024).
    """
    video_formats = [
        f
        for f in formats
        if f.get("format_id")
        and (f.get("vcodec") or "none") != "none"
        and _short_edge(f) > 0
        and f.get("protocol") not in {"mhtml"}
    ]
    audio_formats = [
        f
        for f in formats
        if f.get("format_id")
        and (f.get("vcodec") or "none") == "none"
        and (f.get("acodec") or "none") != "none"
    ]

    if not video_formats:
        return "best[ext=mp4]/best", f"{target_quality}p", None, False

    best_audio = max(audio_formats, key=_audio_rank) if audio_formats else None
    best_audio_size = _format_size(best_audio) if best_audio else None

    # Allow slight tolerance for vertical encodings like 540p/576p when 480p is requested if no exact <=480 exists
    candidates_le = [f for f in video_formats if _short_edge(f) <= target_quality + 24]
    if not candidates_le and target_quality == 480:
        candidates_le = [f for f in video_formats if _short_edge(f) <= 580]

    if candidates_le:
        # Prefer closest resolution up to target, then H.264 compatibility, then muxed vs split, then bitrate
        def score(f: dict) -> tuple:
            se = _short_edge(f)
            # Snap close heights into tier buckets so H.264 1080p beats non-H.264 1080p
            tier_bucket = (se // 60) * 60
            has_audio = 1 if (f.get("acodec") or "none") != "none" else 0
            # Only prefer muxed if we don't have a separate audio stream, or if both are H.264 at same tier
            usable = 1 if (has_audio or best_audio is not None) else 0
            tbr = float(f.get("tbr") or f.get("vbr") or 0)
            return (usable, tier_bucket, _codec_rank(f.get("vcodec")), has_audio, tbr)

        chosen = max(candidates_le, key=score)
    else:
        # Source minimum resolution exceeds target_quality (e.g., TikTok min 540p when 360p requested)
        chosen = min(
            video_formats,
            key=lambda f: (_short_edge(f), -_codec_rank(f.get("vcodec")), float(f.get("tbr") or 0)),
        )

    se = _short_edge(chosen)
    actual_label = f"{se}p"
    vc = (chosen.get("vcodec") or "").lower()
    is_hevc = vc.startswith(("hvc", "hev", "h265"))
    has_audio = (chosen.get("acodec") or "none") != "none"
    chosen_size = _format_size(chosen)

    if has_audio:
        return str(chosen["format_id"]), actual_label, chosen_size, is_hevc
    if best_audio:
        est_size = (chosen_size + best_audio_size) if (chosen_size and best_audio_size) else chosen_size
        return f"{chosen['format_id']}+{best_audio['format_id']}", actual_label, est_size, is_hevc
    return str(chosen["format_id"]), actual_label, chosen_size, is_hevc


def _build_quality_options(formats: List[dict]) -> List[dict]:
    video_formats = [
        f
        for f in formats
        if f.get("format_id")
        and (f.get("vcodec") or "none") != "none"
        and _short_edge(f) > 0
    ]
    max_edge = max((_short_edge(f) for f in video_formats), default=0)
    min_edge = min((_short_edge(f) for f in video_formats), default=0)

    options = []
    for q in config.ALLOWED_QUALITIES:
        selector, actual_label, est_size, _ = _select_video_format(formats, q)
        if max_edge == 0:
            available = True
            note_km = "ស្វ័យប្រវត្តិ"
            note_en = "Auto"
        elif max_edge < q - 40:
            available = False
            note_km = f"ប្រភពអតិបរមា {max_edge}p"
            note_en = f"Source max {max_edge}p"
        elif min_edge > q + 100:
            available = True
            note_km = f"រក្សាទុកជា {actual_label}"
            note_en = f"Saves as {actual_label}"
        else:
            available = True
            note_km = actual_label if actual_label != f"{q}p" else "MP4 ច្បាស់"
            note_en = actual_label if actual_label != f"{q}p" else "MP4 HD"

        options.append(
            {
                "quality": q,
                "label": f"{q}p",
                "available": available,
                "actual_label": actual_label,
                "estimated_size": est_size,
                "note_km": note_km,
                "note_en": note_en,
                "selector": selector,
            }
        )
    return options


class MediaService:
    def __init__(self) -> None:
        self.jobs: Dict[str, DownloadJob] = {}
        self.semaphore = asyncio.Semaphore(config.MAX_CONCURRENT_JOBS)
        self._cleanup_task: Optional[asyncio.Task] = None

    def start_cleanup_loop(self) -> None:
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_worker())

    async def stop_cleanup_loop(self) -> None:
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

    async def _cleanup_worker(self) -> None:
        while True:
            try:
                await asyncio.sleep(300)
                now = time.time()
                expired_ids = [
                    jid
                    for jid, job in list(self.jobs.items())
                    if (job.expires_at and now > job.expires_at)
                    or (job.status in {"error", "cancelled"} and now - job.updated_at > 1800)
                ]
                for jid in expired_ids:
                    self._delete_job_files(jid)
                    self.jobs.pop(jid, None)
            except asyncio.CancelledError:
                break
            except Exception:
                continue

    def _delete_job_files(self, job_id: str) -> None:
        for path_str in glob.glob(str(config.DOWNLOAD_DIR / f"{job_id}*")):
            try:
                p = Path(path_str)
                if p.is_file():
                    p.unlink(missing_ok=True)
            except OSError:
                pass

    def _validate_authorization(self, authorized: bool) -> None:
        if not authorized:
            raise AppError(
                code="AUTHORIZATION_REQUIRED",
                http_status=403,
                message_km="សូមគូសធីកបញ្ជាក់សិទ្ធិ និងការអនុញ្ញាតទាញយកមាតិកាជាមុនសិន។",
                message_en="Please confirm you have rights or permission to download this content first.",
                suggestion_km="Angkor Save គាំទ្រតែការទាញយកមាតិកាដែលអ្នកជាម្ចាស់ ឬត្រូវបានអនុញ្ញាតដោយម្ចាស់មាតិកា និងលក្ខខណ្ឌវេទិកា។",
                suggestion_en="Angkor Save only supports downloading content you own or are authorized to download under platform terms.",
            )

    def _extract_info_sync(self, url: str) -> dict:
        opts = _base_ydl_opts()
        opts["skip_download"] = True
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if not info:
                    raise AppError(
                        code="EMPTY_METADATA",
                        http_status=404,
                        message_km="មិនទទួលបានព័ត៌មានវីដេអូពីប្រភពទេ។",
                        message_en="No metadata returned from media source.",
                    )
                if info.get("is_live"):
                    raise AppError(
                        code="LIVE_STREAM_UNSUPPORTED",
                        http_status=422,
                        message_km="មិនទាន់គាំទ្រការទាញយកការផ្សាយផ្ទាល់ (Live) ទេ។",
                        message_en="Live streams cannot be downloaded.",
                    )
                return info
        except AppError:
            raise
        except yt_dlp.utils.DownloadError as exc:
            raise map_ytdlp_error(str(exc)) from exc
        except Exception as exc:
            raise map_ytdlp_error(str(exc)) from exc

    async def inspect_url(self, raw_url: str, authorized: bool) -> dict:
        self._validate_authorization(authorized)
        parsed: ParsedMediaURL = parse_and_validate_url(raw_url)
        info = await asyncio.to_thread(self._extract_info_sync, parsed.normalized_url)

        duration = info.get("duration")
        if isinstance(duration, (int, float)) and duration > config.MAX_DURATION_SECONDS:
            raise AppError(
                code="DURATION_EXCEEDED",
                http_status=422,
                message_km=f"រយៈពេលវីដេអូលើសដែនកំណត់ ({config.MAX_DURATION_SECONDS // 60} នាទី)។",
                message_en=f"Video duration exceeds limit ({config.MAX_DURATION_SECONDS // 60} minutes).",
            )

        formats = info.get("formats") or []
        quality_options = _build_quality_options(formats)

        # Pick best audio estimate for MP3 bitrates
        audio_formats = [
            f for f in formats if (f.get("vcodec") or "none") == "none" and (f.get("acodec") or "none") != "none"
        ]
        duration_sec = int(duration) if isinstance(duration, (int, float)) else 0
        audio_options = []
        for kbps in config.ALLOWED_AUDIO_BITRATES:
            est_mp3_bytes = int((kbps * 1000 / 8) * duration_sec) if duration_sec > 0 else None
            audio_options.append(
                {
                    "bitrate": kbps,
                    "label": f"{kbps} kbps",
                    "estimated_size": est_mp3_bytes,
                }
            )

        thumb = info.get("thumbnail")
        # Also look at thumbnails list if top-level missing
        if not thumb and info.get("thumbnails"):
            thumb = info["thumbnails"][-1].get("url")

        license_str = info.get("license") or None
        is_cc = bool(license_str and "creative commons" in license_str.lower())

        # Refined Shorts detection if someone pasted youtube.com/watch?v=... for a short
        platform = parsed.platform
        platform_label_km = parsed.platform_label_km
        platform_label_en = parsed.platform_label_en

        return {
            "normalized_url": parsed.normalized_url,
            "platform": platform,
            "platform_label_km": platform_label_km,
            "platform_label_en": platform_label_en,
            "id": info.get("id"),
            "title": info.get("title") or "Untitled Media",
            "uploader": info.get("uploader") or info.get("channel") or info.get("creator") or "Unknown Creator",
            "duration": duration_sec if duration_sec > 0 else None,
            "thumbnail_url": thumb,
            "license": license_str,
            "is_creative_commons": is_cc,
            "aspect_ratio": "9:16" if platform in {"youtube_shorts", "tiktok_video"} else "16:9",
            "quality_options": quality_options,
            "audio_options": audio_options,
            "has_formats": bool(formats or audio_formats),
        }

    async def start_job(
        self,
        raw_url: str,
        mode: ModeKind,
        quality: int,
        audio_bitrate: int,
        authorized: bool,
    ) -> DownloadJob:
        self._validate_authorization(authorized)
        parsed = parse_and_validate_url(raw_url)

        if mode not in {"video", "mp3"}:
            raise AppError(
                code="INVALID_MODE",
                http_status=400,
                message_km="ទម្រង់ឯកសារមិនត្រឹមត្រូវទេ (ជ្រើសរើស MP4 ឬ MP3)។",
                message_en="Invalid mode (choose video or mp3).",
            )
        if mode == "video" and quality not in config.ALLOWED_QUALITIES:
            raise AppError(
                code="INVALID_QUALITY",
                http_status=400,
                message_km="គុណភាពវីដេអូមិនត្រឹមត្រូវទេ (360p, 480p, 720p, 1080p)។",
                message_en="Invalid video quality (allowed: 360, 480, 720, 1080).",
            )
        if mode == "mp3" and audio_bitrate not in config.ALLOWED_AUDIO_BITRATES:
            audio_bitrate = 192

        job_id = uuid.uuid4().hex[:16]
        job = DownloadJob(
            job_id=job_id,
            url=parsed.normalized_url,
            platform=parsed.platform,
            platform_label_km=parsed.platform_label_km,
            platform_label_en=parsed.platform_label_en,
            mode=mode,
            quality=quality,
            audio_bitrate=audio_bitrate,
            status="queued",
            progress=2.0,
            stage_label_km="កំពុងដាក់ក្នុងជួររង់ចាំ...",
            stage_label_en="Queued for processing...",
        )
        self.jobs[job_id] = job
        asyncio.create_task(self._run_job(job))
        return job

    def get_job(self, job_id: str) -> DownloadJob:
        job = self.jobs.get(job_id)
        if not job:
            raise AppError(
                code="JOB_NOT_FOUND",
                http_status=404,
                message_km="រកមិនឃើញការងារទាញយកនេះ ឬឯកសារបានផុតកំណត់ហើយ។",
                message_en="Download job not found or expired.",
            )
        return job

    def cancel_job(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if job:
            job.cancelled = True
            job.status = "cancelled"
            job.stage_label_km = "បានបោះបង់ការទាញយក"
            job.stage_label_en = "Download cancelled"
            job.updated_at = time.time()
            self._delete_job_files(job_id)

    async def _run_job(self, job: DownloadJob) -> None:
        async with self.semaphore:
            if job.cancelled:
                return
            try:
                job.status = "inspecting"
                job.progress = 6.0
                job.stage_label_km = "កំពុងវិភាគប្រភពវីដេអូ..."
                job.stage_label_en = "Inspecting media source..."
                job.updated_at = time.time()

                await asyncio.to_thread(self._execute_download_sync, job)

                if job.cancelled:
                    self._delete_job_files(job.job_id)
                    return

                job.status = "ready"
                job.progress = 100.0
                job.stage_label_km = "រួចរាល់! អាចរក្សាទុកទៅទូរស័ព្ទបានហើយ។"
                job.stage_label_en = "Ready! Save directly to your device."
                job.speed_text = None
                job.eta_seconds = 0
                job.updated_at = time.time()
                job.expires_at = time.time() + config.DOWNLOAD_TTL_SECONDS
            except AppError as err:
                job.status = "error"
                job.error = err.to_dict()
                job.stage_label_km = err.message_km
                job.stage_label_en = err.message_en
                job.updated_at = time.time()
                self._delete_job_files(job.job_id)
            except Exception as exc:
                mapped = map_ytdlp_error(str(exc))
                job.status = "error"
                job.error = mapped.to_dict()
                job.stage_label_km = mapped.message_km
                job.stage_label_en = mapped.message_en
                job.updated_at = time.time()
                self._delete_job_files(job.job_id)

    def _execute_download_sync(self, job: DownloadJob) -> None:
        info = self._extract_info_sync(job.url)
        if job.cancelled:
            return

        duration = info.get("duration")
        if isinstance(duration, (int, float)) and duration > config.MAX_DURATION_SECONDS:
            raise AppError(
                code="DURATION_EXCEEDED",
                http_status=422,
                message_km=f"រយៈពេលវីដេអូលើសដែនកំណត់ ({config.MAX_DURATION_SECONDS // 60} នាទី)។",
                message_en=f"Video duration exceeds limit ({config.MAX_DURATION_SECONDS // 60} minutes).",
            )

        title = info.get("title") or "Angkor Save Media"
        job.title = title
        job.uploader = info.get("uploader") or info.get("channel") or "Unknown"
        job.duration = int(duration) if isinstance(duration, (int, float)) else None
        job.thumbnail_url = info.get("thumbnail") or (
            info["thumbnails"][-1].get("url") if info.get("thumbnails") else None
        )
        job.license_info = info.get("license") or None
        job.updated_at = time.time()

        formats = info.get("formats") or []
        outtmpl = str(config.DOWNLOAD_DIR / f"{job.job_id}.%(ext)s")

        def progress_hook(d: dict) -> None:
            if job.cancelled:
                raise yt_dlp.utils.DownloadError("Cancelled by user")
            status = d.get("status")
            if status == "downloading":
                job.status = "downloading"
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                if total > 0:
                    pct = min(88.0, 10.0 + (downloaded / total) * 78.0)
                else:
                    pct = min(82.0, job.progress + 1.5)
                job.progress = max(job.progress, pct)
                speed = d.get("speed")
                if isinstance(speed, (int, float)) and speed > 0:
                    mb_s = speed / (1024 * 1024)
                    job.speed_text = f"{mb_s:.2f} MB/s" if mb_s >= 1 else f"{speed / 1024:.0f} KB/s"
                eta = d.get("eta")
                job.eta_seconds = int(eta) if isinstance(eta, (int, float)) else None
                job.stage_label_km = f"កំពុងទាញយក ({job.progress:.0f}%)..."
                job.stage_label_en = f"Downloading ({job.progress:.0f}%)..."
                job.updated_at = time.time()
            elif status == "finished":
                job.status = "converting"
                job.progress = max(job.progress, 90.0)
                job.stage_label_km = (
                    "កំពុងបម្លែងជាឯកសារ MP3..." if job.mode == "mp3" else "កំពុងរៀបចំឯកសារ MP4..."
                )
                job.stage_label_en = (
                    "Converting audio to MP3..." if job.mode == "mp3" else "Finalizing MP4 container..."
                )
                job.updated_at = time.time()

        def postprocessor_hook(d: dict) -> None:
            if d.get("status") == "started":
                job.status = "converting"
                job.progress = max(job.progress, 93.0)
                job.stage_label_km = (
                    "កំពុងបញ្ចប់ការបម្លែង MP3..." if job.mode == "mp3" else "កំពុងបញ្ចូលវីដេអូ និងសំឡេង MP4..."
                )
                job.stage_label_en = (
                    "Finalizing MP3 encoding..." if job.mode == "mp3" else "Merging MP4 video & audio..."
                )
                job.updated_at = time.time()
            elif d.get("status") == "finished":
                job.progress = 98.0
                job.updated_at = time.time()

        opts = _base_ydl_opts()
        opts.update(
            {
                "outtmpl": outtmpl,
                "progress_hooks": [progress_hook],
                "postprocessor_hooks": [postprocessor_hook],
                "max_filesize": config.MAX_FILESIZE_MB * 1024 * 1024,
            }
        )

        if job.mode == "mp3":
            opts["format"] = "bestaudio/best"
            opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": str(job.audio_bitrate),
                },
                {
                    "key": "FFmpegMetadata",
                    "add_metadata": True,
                },
            ]
            job.actual_quality_label = f"MP3 {job.audio_bitrate} kbps"
            ext = "mp3"
            mime_type = "audio/mpeg"
        else:
            selector, actual_label, _, is_hevc = _select_video_format(formats, job.quality)
            opts["format"] = selector
            opts["merge_output_format"] = "mp4"
            ffmpeg_args = ["-movflags", "+faststart"]
            if is_hevc:
                # Ensure iOS/Apple QuickTime & Photos native playback compatibility for HEVC MP4s
                ffmpeg_args += ["-tag:v", "hvc1"]
            opts["postprocessor_args"] = {"merger": ffmpeg_args}
            job.actual_quality_label = f"MP4 {actual_label}"
            ext = "mp4"
            mime_type = "video/mp4"

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([job.url])
        except yt_dlp.utils.DownloadError as exc:
            if job.cancelled:
                return
            raise map_ytdlp_error(str(exc)) from exc

        expected_file = config.DOWNLOAD_DIR / f"{job.job_id}.{ext}"
        if not expected_file.exists():
            # Locate fallback file if yt-dlp produced a different extension before/during conversion
            matches = [
                Path(p)
                for p in glob.glob(str(config.DOWNLOAD_DIR / f"{job.job_id}.*"))
                if not p.endswith((".part", ".ytdl", ".temp"))
            ]
            if not matches:
                raise AppError(
                    code="OUTPUT_MISSING",
                    http_status=500,
                    message_km="មិនអាចបង្កើតឯកសារលទ្ធផលបានទេ។",
                    message_en="Output media file could not be generated.",
                )
            expected_file = matches[0]
            ext = expected_file.suffix.lstrip(".") or ext

        size = expected_file.stat().st_size
        if size <= 0:
            raise AppError(
                code="EMPTY_OUTPUT_FILE",
                http_status=500,
                message_km="ឯកសារដែលបានទាញយកទទេ ឬខូចទ្រង់ទ្រាយ។",
                message_en="Generated output file is empty.",
            )

        clean_base = sanitize_filename(title)
        ascii_base = ascii_fallback_filename(clean_base)
        job.file_path = expected_file
        job.filename = f"{clean_base}.{ext}"
        job.ascii_filename = f"{ascii_base}.{ext}"
        job.mime_type = mime_type
        job.file_size = size


media_service = MediaService()
