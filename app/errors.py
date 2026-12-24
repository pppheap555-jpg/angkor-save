from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class AppError(Exception):
    code: str
    http_status: int
    message_km: str
    message_en: str
    suggestion_km: str = ""
    suggestion_en: str = ""

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "message_km": self.message_km,
            "message_en": self.message_en,
            "suggestion_km": self.suggestion_km,
            "suggestion_en": self.suggestion_en,
        }


def map_ytdlp_error(raw_error: str) -> AppError:
    err = (raw_error or "").lower()

    if any(k in err for k in ("drm", "widevine", "fairplay", "protected", "encrypted")):
        return AppError(
            code="DRM_PROTECTED",
            http_status=403,
            message_km="មាតិកានេះត្រូវបានការពារដោយ DRM និងមិនអាចទាញយកបានទេ។",
            message_en="This content is DRM-protected and cannot be downloaded.",
            suggestion_km="សូមទាញយកតែវីដេអូដែលអ្នកមានសិទ្ធិ ឬមាតិកា Creative Commons ដែលមិនជាប់ DRM។",
            suggestion_en="Please only download content you own or authorized Creative Commons media without DRM.",
        )

    if any(k in err for k in ("not a bot", "confirm you’re not a bot", "confirm you're not a bot", "sign in to confirm")):
        return AppError(
            code="BOT_CHECK_OR_AUTH_REQUIRED",
            http_status=403,
            message_km="ប្រភពមាតិកាបានស្នើសុំការផ្ទៀងផ្ទាត់គណនី/មិនមែនមនុស្សយន្តពីម៉ាស៊ីនមេ Cloud នេះ។",
            message_en="The source platform requested bot/account verification from this cloud server IP.",
            suggestion_km="នៅលើម៉ាស៊ីនមេផ្ទាល់ខ្លួន អ្នកគ្រប់គ្រងអាចភ្ជាប់ cookies ដែលអនុញ្ញាតត្រឹមត្រូវ (ANGKOR_SAVE_COOKIES_FILE) ឬដំណើរការលើបណ្តាញផ្ទាល់ខ្លួន។ អ្នកក៏អាចសាកល្បងតំណភ្ជាប់ TikTok បានភ្លាមៗ។",
            suggestion_en="On self-hosted deployments, the operator can configure authorized cookies (ANGKOR_SAVE_COOKIES_FILE) or run from a residential network. Public TikTok links can also be tested directly.",
        )

    if any(k in err for k in ("private video", "this video is private", "status code 10204", "login", "sign in", "cookies", "members-only", "join this channel")):
        return AppError(
            code="PRIVATE_OR_AUTH_REQUIRED",
            http_status=403,
            message_km="វីដេអូនេះជាឯកជន ឬត្រូវការចូលគណនីដើម្បីមើល ដូច្នេះមិនអាចទាញយកបានទេ។",
            message_en="This video is private or requires authentication and cannot be downloaded.",
            suggestion_km="សូមពិនិត្យថាវីដេអូជាសាធារណៈ និងអ្នកមានសិទ្ធិអនុញ្ញាតទាញយក។",
            suggestion_en="Ensure the video is public and you are authorized to download it.",
        )

    if any(k in err for k in ("age", "confirm your age", "age-restricted")):
        return AppError(
            code="AGE_RESTRICTED",
            http_status=403,
            message_km="វីដេអូនេះមានការកំណត់អាយុ និងត្រូវការការផ្ទៀងផ្ទាត់គណនី។",
            message_en="This video is age-restricted and requires account verification.",
            suggestion_km="សូមប្រើតំណភ្ជាប់វីដេអូសាធារណៈដែលគ្មានការរឹតត្បិតអាយុ។",
            suggestion_en="Please use a public video link without age restrictions.",
        )

    if any(k in err for k in ("not available in your country", "geo", "blocked in your country", "region")):
        return AppError(
            code="GEO_RESTRICTED",
            http_status=451,
            message_km="វីដេអូនេះត្រូវបានរឹតត្បិតតាមតំបន់ភូមិសាស្ត្រដោយម្ចាស់មាតិកា។",
            message_en="This video is geo-restricted in this server region by the content owner.",
            suggestion_km="សូមសាកល្បងតំណភ្ជាប់ផ្សេងទៀតដែលអនុញ្ញាតឱ្យមើលជាសាធារណៈ។",
            suggestion_en="Try another publicly accessible authorized link.",
        )

    if any(k in err for k in ("video unavailable", "removed", "deleted", "does not exist", "404", "item doesn't exist", "not found", "copyright")):
        return AppError(
            code="VIDEO_UNAVAILABLE",
            http_status=404,
            message_km="រកមិនឃើញវីដេអូ ឬវីដេអូត្រូវបានលុបចោល ឬមិនអាចប្រើបានទៀតទេ។",
            message_en="Video unavailable, removed, or does not exist.",
            suggestion_km="សូមពិនិត្យតំណភ្ជាប់ម្តងទៀត ឬបើកតំណភ្ជាប់នៅក្នុងកម្មវិធីដើមដើម្បីបញ្ជាក់។",
            suggestion_en="Verify the URL is complete and publicly accessible in the original platform.",
        )

    if any(k in err for k in ("live event", "is live", "premiere", "upcoming")):
        return AppError(
            code="LIVE_STREAM_UNSUPPORTED",
            http_status=422,
            message_km="មិនទាន់គាំទ្រការទាញយកការផ្សាយផ្ទាល់ (Live) ឬវីដេអូដែលមិនទាន់ចាក់ផ្សាយទេ។",
            message_en="Live streams or upcoming premieres cannot be downloaded.",
            suggestion_km="សូមរង់ចាំរហូតដល់ការផ្សាយផ្ទាល់បញ្ចប់ ហើយក្លាយជាវីដេអូធម្មតា។",
            suggestion_en="Wait until the live broadcast ends and becomes a standard recorded video.",
        )

    if any(k in err for k in ("429", "too many requests", "rate limit", "captcha", "bot", "blocked")):
        return AppError(
            code="PLATFORM_RATE_LIMITED",
            http_status=429,
            message_km="វេទិកាកំពុងរឹតត្បិតសំណើបណ្តោះអាសន្ន។ សូមរង់ចាំបន្តិចរួចសាកល្បងម្តងទៀត។",
            message_en="The source platform temporarily rate-limited requests. Please try again shortly.",
            suggestion_km="សូមរង់ចាំ ១–២ នាទី មុនពេលព្យាយាមម្តងទៀត។",
            suggestion_en="Wait 1-2 minutes before retrying.",
        )

    if any(k in err for k in ("timed out", "timeout", "connection", "network", "dns", "ssl", "eof")):
        return AppError(
            code="NETWORK_ERROR",
            http_status=504,
            message_km="មានបញ្ហាការតភ្ជាប់បណ្តាញ ឬអស់ពេលរង់ចាំ។",
            message_en="Network connection or timeout error while reaching the source.",
            suggestion_km="សូមពិនិត្យអ៊ីនធឺណិតរបស់អ្នក ហើយសាកល្បងម្តងទៀត។",
            suggestion_en="Check your internet connectivity and try again.",
        )

    if "ffmpeg" in err or "postprocessing" in err or "conversion" in err:
        return AppError(
            code="CONVERSION_ERROR",
            http_status=500,
            message_km="ការបម្លែងឯកសារវីដេអូ ឬ MP3 មានបញ្ហាបច្ចេកទេស។",
            message_en="Media conversion or audio extraction failed.",
            suggestion_km="សូមសាកល្បងជ្រើសរើសគុណភាពផ្សេងទៀត ឬព្យាយាមម្តងទៀត។",
            suggestion_en="Try selecting another quality setting or retry.",
        )

    return AppError(
        code="MEDIA_PROCESSING_FAILED",
        http_status=400,
        message_km="មិនអាចវិភាគ ឬទាញយកតំណភ្ជាប់នេះបានទេ។ សូមពិនិត្យតំណភ្ជាប់ម្តងទៀត។",
        message_en="Unable to inspect or download this link. Please check the URL.",
        suggestion_km="ត្រូវប្រាកដថាតំណភ្ជាប់ជា YouTube, YouTube Shorts ឬ TikTok សាធារណៈដែលអ្នកមានសិទ្ធិទាញយក។",
        suggestion_en="Make sure the link is a valid, public YouTube, YouTube Shorts, or TikTok URL you are authorized to download.",
    )
