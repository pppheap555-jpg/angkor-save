from __future__ import annotations

import asyncio
from fastapi.testclient import TestClient

from app.main import app
from app.validators import parse_and_validate_url


def test_url_parsing_all_supported_platforms():
    yt_long = parse_and_validate_url("https://www.youtube.com/watch?v=aqz-KE-bpKQ&t=30")
    assert yt_long.platform == "youtube_video"
    assert yt_long.normalized_url == "https://www.youtube.com/watch?v=aqz-KE-bpKQ"

    yt_short_domain = parse_and_validate_url("https://youtu.be/aqz-KE-bpKQ")
    assert yt_short_domain.platform == "youtube_video"

    yt_shorts = parse_and_validate_url("https://www.youtube.com/shorts/dQw4w9WgXcQ?feature=share")
    assert yt_shorts.platform == "youtube_shorts"
    assert yt_shorts.normalized_url == "https://www.youtube.com/shorts/dQw4w9WgXcQ"

    tiktok_share = parse_and_validate_url("មើលវីដេអូនេះ! https://vt.tiktok.com/ZSYabc123/ #khmer")
    assert tiktok_share.platform == "tiktok_video"
    assert tiktok_share.normalized_url == "https://vt.tiktok.com/ZSYabc123/"


def test_api_routes_and_error_handling():
    with TestClient(app) as client:
        # Health
        r = client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert data["ffmpeg_available"] is True
        assert data["supported_qualities"] == [360, 480, 720, 1080]

        # Missing authorization gate
        r = client.post("/api/inspect", json={"url": "https://www.youtube.com/watch?v=aqz-KE-bpKQ", "authorized": False})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "AUTHORIZATION_REQUIRED"

        # Unsupported platform
        r = client.post("/api/inspect", json={"url": "https://example.com/video.mp4", "authorized": True})
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "UNSUPPORTED_PLATFORM"

        # SSRF private IP blocked
        r = client.post("/api/inspect", json={"url": "http://127.0.0.1:8000/secret", "authorized": True})
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "UNSUPPORTED_HOST"

        # Invalid quality rejected
        r = client.post(
            "/api/jobs",
            json={
                "url": "https://www.tiktok.com/@tiktok/video/7106594312292453675",
                "mode": "video",
                "quality": 2160,
                "authorized": True,
            },
        )
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "INVALID_QUALITY"

        # QR endpoint
        r = client.get("/api/qr", params={"data": "https://angkorsave.example.com"})
        assert r.status_code == 200
        assert "svg" in r.headers["content-type"]

        # Static HTML & PWA manifest
        assert client.get("/").status_code == 200
        assert client.get("/manifest.webmanifest").status_code == 200
        assert client.get("/sw.js").status_code == 200


if __name__ == "__main__":
    test_url_parsing_all_supported_platforms()
    test_api_routes_and_error_handling()
    print("ALL API & VALIDATOR TESTS PASSED!")
