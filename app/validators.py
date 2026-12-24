from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from .errors import AppError

PlatformKind = Literal["youtube_video", "youtube_shorts", "tiktok_video"]

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}

TIKTOK_HOSTS = {
    "tiktok.com",
    "www.tiktok.com",
    "m.tiktok.com",
    "vm.tiktok.com",
    "vt.tiktok.com",
}

ALLOWED_THUMBNAIL_SUFFIXES = (
    ".ytimg.com",
    ".ggpht.com",
    ".tiktokcdn.com",
    ".tiktokcdn-us.com",
    ".tiktokcdn-eu.com",
    ".tiktokcdn-in.com",
    ".tiktokv.com",
    ".byteoversea.com",
    ".ibytedtos.com",
    ".ibyteimg.com",
    ".muscdn.com",
)


@dataclass
class ParsedMediaURL:
    normalized_url: str
    platform: PlatformKind
    platform_label_km: str
    platform_label_en: str


def _is_private_or_ip(host: str) -> bool:
    if not host:
        return True
    lowered = host.lower().strip("[]")
    if lowered in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        return True
    try:
        ip = ipaddress.ip_address(lowered)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
    except ValueError:
        return False


def parse_and_validate_url(raw_url: str) -> ParsedMediaURL:
    if not raw_url or not isinstance(raw_url, str):
        raise AppError(
            code="EMPTY_URL",
            http_status=400,
            message_km="សូមបញ្ចូល ឬបិទភ្ជាប់តំណភ្ជាប់វីដេអូជាមុនសិន។",
            message_en="Please enter or paste a video URL first.",
            suggestion_km="ចម្លងតំណភ្ជាប់ពី YouTube, YouTube Shorts ឬ TikTok រួចចុចប៊ូតុង 'បិទភ្ជាប់'។",
            suggestion_en="Copy a link from YouTube, YouTube Shorts, or TikTok and tap Paste.",
        )

    cleaned = raw_url.strip()
    # Extract URL if the user pasted a share snippet containing surrounding text (common in TikTok share sheets)
    url_match = re.search(r"https?://[^\s<>\"']+", cleaned)
    if url_match:
        cleaned = url_match.group(0).rstrip(".,);]")
    elif not re.match(r"^https?://", cleaned, re.IGNORECASE):
        if any(d in cleaned.lower() for d in ("youtube.com", "youtu.be", "tiktok.com")):
            cleaned = f"https://{cleaned}"

    try:
        parsed = urlparse(cleaned)
    except Exception as exc:
        raise AppError(
            code="INVALID_URL",
            http_status=400,
            message_km="ទម្រង់តំណភ្ជាប់មិនត្រឹមត្រូវទេ។",
            message_en="Invalid URL format.",
            suggestion_km="សូមបិទភ្ជាប់តំណភ្ជាប់ពេញលេញដែលចាប់ផ្តើមដោយ https://",
            suggestion_en="Paste a complete URL starting with https://",
        ) from exc

    if parsed.scheme not in {"http", "https"}:
        raise AppError(
            code="INVALID_SCHEME",
            http_status=400,
            message_km="តំណភ្ជាប់ត្រូវតែចាប់ផ្តើមដោយ http:// ឬ https:// ប៉ុណ្ណោះ។",
            message_en="URL must start with http:// or https://.",
        )

    host = (parsed.hostname or "").lower()
    if _is_private_or_ip(host):
        raise AppError(
            code="UNSUPPORTED_HOST",
            http_status=400,
            message_km="តំណភ្ជាប់នេះមិនត្រូវបានអនុញ្ញាតទេ។",
            message_en="This host is not permitted.",
        )

    if host in YOUTUBE_HOSTS:
        path = parsed.path or ""
        query = parse_qs(parsed.query)

        if host == "youtu.be":
            video_id = path.strip("/").split("/")[0]
            if not video_id or not re.match(r"^[A-Za-z0-9_-]{6,20}$", video_id):
                raise AppError(
                    code="INVALID_YOUTUBE_URL",
                    http_status=400,
                    message_km="តំណភ្ជាប់ YouTube មិនពេញលេញ ឬមិនត្រឹមត្រូវទេ។",
                    message_en="Incomplete or invalid YouTube link.",
                )
            normalized = f"https://www.youtube.com/watch?v={video_id}"
            return ParsedMediaURL(
                normalized_url=normalized,
                platform="youtube_video",
                platform_label_km="YouTube វីដេអូ",
                platform_label_en="YouTube Video",
            )

        if path.startswith("/shorts/"):
            parts = [p for p in path.split("/") if p]
            if len(parts) < 2 or not re.match(r"^[A-Za-z0-9_-]{6,20}$", parts[1]):
                raise AppError(
                    code="INVALID_SHORTS_URL",
                    http_status=400,
                    message_km="តំណភ្ជាប់ YouTube Shorts មិនត្រឹមត្រូវទេ។",
                    message_en="Invalid YouTube Shorts link.",
                )
            normalized = f"https://www.youtube.com/shorts/{parts[1]}"
            return ParsedMediaURL(
                normalized_url=normalized,
                platform="youtube_shorts",
                platform_label_km="YouTube Shorts",
                platform_label_en="YouTube Shorts",
            )

        if path == "/watch" and "v" in query and query["v"]:
            video_id = query["v"][0]
            if not re.match(r"^[A-Za-z0-9_-]{6,20}$", video_id):
                raise AppError(
                    code="INVALID_YOUTUBE_URL",
                    http_status=400,
                    message_km="លេខសម្គាល់វីដេអូ YouTube មិនត្រឹមត្រូវទេ។",
                    message_en="Invalid YouTube video ID.",
                )
            normalized = f"https://www.youtube.com/watch?v={video_id}"
            return ParsedMediaURL(
                normalized_url=normalized,
                platform="youtube_video",
                platform_label_km="YouTube វីដេអូ",
                platform_label_en="YouTube Video",
            )

        if path.startswith("/live/") or path.startswith("/embed/"):
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 2 and re.match(r"^[A-Za-z0-9_-]{6,20}$", parts[1]):
                normalized = f"https://www.youtube.com/watch?v={parts[1]}"
                return ParsedMediaURL(
                    normalized_url=normalized,
                    platform="youtube_video",
                    platform_label_km="YouTube វីដេអូ",
                    platform_label_en="YouTube Video",
                )

        raise AppError(
            code="UNSUPPORTED_YOUTUBE_PATH",
            http_status=400,
            message_km="សូមបញ្ចូលតំណភ្ជាប់វីដេអូ YouTube ឬ YouTube Shorts ជាក់លាក់ (មិនមែនតំណឆានែល ឬបញ្ជីចាក់ទេ)។",
            message_en="Please enter a specific YouTube video or YouTube Shorts link (channels/playlists are not supported).",
            suggestion_km="ឧទាហរណ៍៖ https://www.youtube.com/watch?v=... ឬ https://youtube.com/shorts/...",
            suggestion_en="Example: https://www.youtube.com/watch?v=... or https://youtube.com/shorts/...",
        )

    if host in TIKTOK_HOSTS:
        path = parsed.path or ""
        if path in {"", "/"}:
            raise AppError(
                code="INVALID_TIKTOK_URL",
                http_status=400,
                message_km="តំណភ្ជាប់ TikTok មិនពេញលេញទេ។ សូមចម្លងតំណវីដេអូជាក់លាក់។",
                message_en="Incomplete TikTok link. Please copy a specific video URL.",
            )
        # Strip tracking parameters cleanly while preserving path
        normalized = urlunparse(("https", host, path, "", "", ""))
        return ParsedMediaURL(
            normalized_url=normalized,
            platform="tiktok_video",
            platform_label_km="TikTok វីដេអូ",
            platform_label_en="TikTok Video",
        )

    raise AppError(
        code="UNSUPPORTED_PLATFORM",
        http_status=400,
        message_km="វេទិកានេះមិនទាន់គាំទ្រទេ។ Angkor Save គាំទ្រតែ YouTube, YouTube Shorts និង TikTok ប៉ុណ្ណោះ។",
        message_en="Unsupported platform. Angkor Save only supports YouTube, YouTube Shorts, and TikTok.",
        suggestion_km="សូមពិនិត្យតំណភ្ជាប់របស់អ្នក ថាជាតំណ YouTube ឬ TikTok ត្រឹមត្រូវ។",
        suggestion_en="Please check that your link is a valid YouTube or TikTok URL.",
    )


def is_allowed_thumbnail_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if _is_private_or_ip(host):
        return False
    return any(host == s.lstrip(".") or host.endswith(s) for s in ALLOWED_THUMBNAIL_SUFFIXES)


def sanitize_filename(name: str, max_length: int = 90) -> str:
    # Remove filesystem unsafe characters while preserving readable Unicode (Khmer/Latin/digits)
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name or "angkor-save-media")
    cleaned = re.sub(r"\s+", " ", cleaned).strip().strip(".")
    if not cleaned:
        cleaned = "angkor-save-media"
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip(" .-_")
    return cleaned


def ascii_fallback_filename(name: str) -> str:
    ascii_only = re.sub(r"[^A-Za-z0-9._ -]", "", name or "")
    ascii_only = re.sub(r"\s+", "_", ascii_only).strip("._-")
    return ascii_only or "angkor_save_media"
