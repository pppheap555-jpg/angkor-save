from __future__ import annotations

import asyncio
import io
import json
from contextlib import asynccontextmanager
from typing import Literal, Optional
from urllib.parse import quote

import httpx
import qrcode
import qrcode.image.svg
import yt_dlp
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .errors import AppError
from .media_service import media_service
from .validators import is_allowed_thumbnail_url


@asynccontextmanager
async def lifespan(app: FastAPI):
    media_service.start_cleanup_loop()
    yield
    await media_service.stop_cleanup_loop()


app = FastAPI(
    title="Angkor Save – Video Downloader & MP3 Converter",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class InspectRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)
    authorized: bool = False


class CreateJobRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)
    mode: Literal["video", "mp3"] = "video"
    quality: int = 720
    audio_bitrate: int = 192
    authorized: bool = False


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.http_status, content={"error": exc.to_dict()})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message_km": "ទិន្នន័យដែលបានបញ្ចូលមិនត្រឹមត្រូវ ឬមិនពេញលេញទេ។",
                "message_en": "Invalid or incomplete request parameters.",
                "suggestion_km": "សូមពិនិត្យតំណភ្ជាប់ គុណភាព និងធីកបញ្ជាក់សិទ្ធិម្តងទៀត។",
                "suggestion_en": "Verify the URL, quality option, and authorization confirmation.",
                "details": str(exc.errors()[:2]),
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message_km": "មានកំហុសបច្ចេកទេសលើម៉ាស៊ីនមេ។ សូមព្យាយាមម្តងទៀត។",
                "message_en": "Unexpected server error occurred. Please try again.",
                "suggestion_km": "ប្រសិនបើបញ្ហានៅតែបន្ត សូមពិនិត្យតំណភ្ជាប់ ឬបន្ថយគុណភាពវីដេអូ។",
                "suggestion_en": "If the issue persists, check the link or select a lower quality.",
            }
        },
    )


@app.get("/api/health")
async def health_check() -> dict:
    return {
        "status": "ok",
        "app": "Angkor Save",
        "ffmpeg_available": bool(config.FFMPEG_BIN),
        "node_available": bool(config.NODE_BIN),
        "yt_dlp_version": yt_dlp.version.__version__,
        "supported_platforms": ["youtube_video", "youtube_shorts", "tiktok_video"],
        "supported_qualities": list(config.ALLOWED_QUALITIES),
        "supported_audio_bitrates": list(config.ALLOWED_AUDIO_BITRATES),
    }


@app.post("/api/inspect")
async def inspect_media(payload: InspectRequest) -> dict:
    info = await media_service.inspect_url(payload.url, payload.authorized)
    return {"ok": True, "media": info}


@app.post("/api/jobs")
async def create_job(payload: CreateJobRequest) -> dict:
    job = await media_service.start_job(
        raw_url=payload.url,
        mode=payload.mode,
        quality=payload.quality,
        audio_bitrate=payload.audio_bitrate,
        authorized=payload.authorized,
    )
    return {"ok": True, "job": job.to_dict()}


@app.get("/api/jobs/{job_id}")
async def get_job_status(job_id: str) -> dict:
    job = media_service.get_job(job_id)
    return {"ok": True, "job": job.to_dict()}


@app.get("/api/jobs/{job_id}/events")
async def stream_job_events(job_id: str, request: Request) -> StreamingResponse:
    media_service.get_job(job_id)

    async def event_stream():
        last_payload: Optional[str] = None
        while True:
            if await request.is_disconnected():
                break
            job = media_service.jobs.get(job_id)
            if not job:
                yield f"event: error\ndata: {json.dumps({'code': 'JOB_NOT_FOUND'})}\n\n"
                break
            data = json.dumps(job.to_dict(), ensure_ascii=False)
            if data != last_payload:
                yield f"data: {data}\n\n"
                last_payload = data
            if job.status in {"ready", "error", "cancelled"}:
                break
            await asyncio.sleep(0.45)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str) -> dict:
    media_service.cancel_job(job_id)
    return {"ok": True}


@app.get("/api/files/{job_id}")
async def download_file(job_id: str, inline: bool = Query(default=False)) -> FileResponse:
    job = media_service.get_job(job_id)
    if job.status != "ready" or not job.file_path or not job.file_path.exists():
        raise AppError(
            code="FILE_NOT_READY",
            http_status=404,
            message_km="ឯកសារមិនទាន់រួចរាល់ ឬបានផុតកំណត់រក្សាទុកបណ្តោះអាសន្នហើយ។",
            message_en="File is not ready yet or has expired from temporary cache.",
            suggestion_km="សូមចុចទាញយកម្តងទៀតពីប្រវត្តិ ឬតំណភ្ជាប់ដើម។",
            suggestion_en="Please re-download from History or the original link.",
        )

    disposition_type = "inline" if inline else "attachment"
    utf8_name = quote(job.filename or "angkor-save-media")
    ascii_name = job.ascii_filename or "angkor_save_media"
    content_disposition = f'{disposition_type}; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}'

    return FileResponse(
        path=str(job.file_path),
        media_type=job.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": content_disposition,
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/api/thumbnail")
async def proxy_thumbnail(url: str = Query(..., min_length=8, max_length=2048)) -> Response:
    if not is_allowed_thumbnail_url(url):
        raise AppError(
            code="INVALID_THUMBNAIL_HOST",
            http_status=400,
            message_km="ប្រភពរូបភាពតំណាងមិនត្រូវបានអនុញ្ញាតទេ។",
            message_en="Thumbnail host not allowed.",
        )
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.get(
                url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    )
                },
            )
            if resp.status_code != 200:
                return Response(status_code=404)
            ctype = resp.headers.get("content-type", "image/jpeg").split(";")[0]
            if not ctype.startswith("image/"):
                return Response(status_code=404)
            return Response(
                content=resp.content,
                media_type=ctype,
                headers={"Cache-Control": "public, max-age=3600"},
            )
    except Exception:
        return Response(status_code=404)


@app.get("/api/qr")
async def generate_qr_svg(data: str = Query(..., min_length=4, max_length=512)) -> Response:
    if not data.startswith(("http://", "https://")):
        raise AppError(
            code="INVALID_QR_URL",
            http_status=400,
            message_km="តំណភ្ជាប់ QR មិនត្រឹមត្រូវទេ។",
            message_en="Invalid QR URL.",
        )
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/manifest.webmanifest")
async def serve_manifest() -> FileResponse:
    return FileResponse(
        path=str(config.STATIC_DIR / "manifest.webmanifest"),
        media_type="application/manifest+json",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/sw.js")
async def serve_service_worker() -> FileResponse:
    return FileResponse(
        path=str(config.STATIC_DIR / "sw.js"),
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(
        path=str(config.STATIC_DIR / "index.html"),
        media_type="text/html; charset=utf-8",
    )
