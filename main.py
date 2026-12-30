import os
from urllib.parse import urlparse

from urllib.parse import parse_qsl

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import Response
from scrapling.fetchers import Fetcher

app = FastAPI()
TOKEN = os.getenv("GATEWAY_TOKEN")            # rahasia, wajib diisi di production
ALLOWED = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "otakudesu.host,otakudesu.blog,otakudesu.cloud,otakudesu.show").split(",")]
USE_STEALTH = os.getenv("USE_STEALTH") == "1"  # butuh `scrapling install` (browser)


def _check(url, token):
    if TOKEN and token != TOKEN:
        raise HTTPException(401, "token salah")
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not any((u.hostname or "") == a or (u.hostname or "").endswith("." + a) for a in ALLOWED):
        raise HTTPException(400, "host tidak diizinkan")
    return u


def _get(url, referer=None):
    kw = {"headers": {"Referer": referer}} if referer else {}
    return Fetcher.get(url, impersonate="chrome", stealthy_headers=True, timeout=20, **kw)


def _redirected(url, page):
    want = urlparse(url).path.rstrip("/")
    got = urlparse(str(getattr(page, "url", url))).path.rstrip("/")
    return want != got


def _fetch(url, u):
    page = _get(url)
    if _redirected(url, page):  # situs sering melempar deep-link ke beranda -> coba lagi dgn Referer situs sendiri
        page = _get(url, referer=f"{u.scheme}://{u.netloc}/")
    if page.status in (403, 503) and USE_STEALTH:
        from scrapling.fetchers import StealthyFetcher
        page = StealthyFetcher.fetch(url, headless=True, solve_cloudflare=True, network_idle=True)
    return page


@app.get("/health")
def health():
    return {"ok": True, "stealth": USE_STEALTH}


@app.get("/fetch")
def fetch(url: str = Query(...), token: str = Query(None)):
    u = _check(url, token)
    page = _fetch(url, u)
    return Response(content=page.html_content, media_type="text/html; charset=utf-8", status_code=page.status)


@app.get("/probe")
def probe(url: str = Query(...), token: str = Query(None)):
    """Diagnosa cepat: apakah situs melempar URL ini ke halaman lain?"""
    u = _check(url, token)
    out = {}
    for name, ref in (("tanpa_referer", None), ("dengan_referer", f"{u.scheme}://{u.netloc}/")):
        p = _get(url, referer=ref)
        html = p.html_content or ""
        out[name] = {"status": p.status, "url_akhir": str(getattr(p, "url", "?")),
                     "dialihkan": _redirected(url, p), "panjang": len(html),
                     "ada_slug": urlparse(url).path.strip("/").split("/")[-1] in html}
    return out


@app.post("/post")
async def post(request: Request, url: str = Query(...), token: str = Query(None)):
    """Teruskan POST form ke admin-ajax.php situs (dipakai untuk membuka server streaming)."""
    u = _check(url, token)
    if u.path != "/wp-admin/admin-ajax.php":
        raise HTTPException(400, "path tidak diizinkan")
    data = dict(parse_qsl((await request.body()).decode()))
    origin = f"{u.scheme}://{u.netloc}"
    page = Fetcher.post(url, data=data, impersonate="chrome", stealthy_headers=True, timeout=20,
                        headers={"X-Requested-With": "XMLHttpRequest", "Referer": origin + "/", "Origin": origin})
    body = getattr(page, "body", None) or (page.html_content or "").encode()
    return Response(content=body, media_type="application/json", status_code=page.status)
