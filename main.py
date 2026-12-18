import os
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from scrapling.fetchers import Fetcher

app = FastAPI()
TOKEN = os.getenv("GATEWAY_TOKEN")            # rahasia, wajib diisi di production
ALLOWED = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "otakudesu").split(",")]
USE_STEALTH = os.getenv("USE_STEALTH") == "1"  # butuh `scrapling install` (browser)


@app.get("/health")
def health():
    return {"ok": True, "stealth": USE_STEALTH}


@app.get("/fetch")
def fetch(url: str = Query(...), token: str = Query(None)):
    if TOKEN and token != TOKEN:
        raise HTTPException(401, "token salah")
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not any(a in (u.hostname or "") for a in ALLOWED):
        raise HTTPException(400, "host tidak diizinkan")

    page = Fetcher.get(url, impersonate="chrome", stealthy_headers=True, timeout=20)
    if page.status in (403, 503) and USE_STEALTH:
        from scrapling.fetchers import StealthyFetcher
        page = StealthyFetcher.fetch(url, headless=True, solve_cloudflare=True, network_idle=True)
    return Response(content=page.html_content, media_type="text/html; charset=utf-8", status_code=page.status)
