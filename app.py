from __future__ import annotations

import json
import logging
import os
import threading
import asyncio
from html import unescape
from concurrent.futures import ThreadPoolExecutor, as_completed
import random
import re
import secrets
import socket
import time
import uuid
import base64
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

try:
    from curl_cffi.requests import Session as CurlCffiSession  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    CurlCffiSession = None  # type: ignore


DEFAULT_STRIPE_PK = (
    "pk_live_51HOrSwC6h1nxGoI3lTAgRjYVrz4dU3fVOabyCcKR3pbEJguCVAlqCxdxCUvoRh1XWwRac"
    "ViovU3kLKvpkjh7IqkW00iXQsjo3n"
)
STRIPE_VERSION_FULL = "2025-03-31.basil; checkout_server_update_beta=v1; checkout_manual_approval_preview=v1"
DEFAULT_TIMEOUT = 30
FAST_FAIL_TIMEOUT = 12
PROXY_PROBE_TIMEOUT = 2
DEFAULT_TRANSPORT_RETRIES = 2
DEFAULT_FLOW_RETRIES = 2
DEFAULT_DYNAMIC_PROXY_RETRIES = 30
PROVIDER_MAX_RETRIES = 3
URL_RE = re.compile(r"https?:\\?/\\?/[^\s\"'<>]+", re.I)
ENCODED_URL_RE = re.compile(r"https?%3A%2F%2F[^\s\"'<>]+", re.I)
BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
logger = logging.getLogger("openai_pay_long_link")
if not logger.handlers:
    handler = logging.FileHandler(LOG_DIR / "app.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
DEFAULT_PROXY = os.getenv(
    "OPENAI_PAY_DEFAULT_PROXY",
    "",
).strip()
# Kookeey 隧道代理（优先，省去 pickdynamicips API 往返）
JP_TUNNEL_PROXY = os.getenv("OPENAI_PAY_JP_TUNNEL", "").strip()
US_TUNNEL_PROXY = os.getenv("OPENAI_PAY_US_TUNNEL", "").strip()
# Kookeey 动态 API — 隧道代理未配置时 fallback。不要把真实 API 链接提交进仓库。
KOOKEEY_JP_API = os.getenv("OPENAI_PAY_KOOKEEY_JP_API", "").strip()
KOOKEEY_US_API = os.getenv("OPENAI_PAY_KOOKEEY_US_API", "").strip()
PROVIDER_STAGE_PROXY = os.getenv("OPENAI_PAY_PROVIDER_PROXY", "").strip()
GOPAY_PROVIDER_STAGE_PROXY = os.getenv(
    "OPENAI_PAY_GOPAY_PROVIDER_PROXY",
    "",
).strip()
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36"
)
DEFAULT_STRIPE_RUNTIME_VERSION = "6f8494a281"
US_BILLING_NAMES = [
    ("James", "Smith"),
    ("John", "Brown"),
    ("Michael", "Johnson"),
    ("Robert", "Miller"),
    ("David", "Davis"),
    ("William", "Wilson"),
]
US_BILLING_STREETS = [
    ("3110 Sunset Boulevard", "Los Angeles", "CA", "90026"),
    ("1200 Market Street", "San Francisco", "CA", "94102"),
    ("500 Main Street", "Austin", "TX", "78701"),
    ("88 Broadway", "New York", "NY", "10007"),
    ("1200 Peachtree St", "Atlanta", "GA", "30309"),
]
JAPAN_BILLING_NAMES = [
    ("Taro", "Yamada"),
    ("Hanako", "Sato"),
    ("Ken", "Suzuki"),
    ("Yui", "Takahashi"),
    ("Haruto", "Tanaka"),
]
JAPAN_BILLING_STREETS = [
    ("1-2-3 Shibuya", "Shibuya-ku", "Tokyo", "150-0002"),
    ("2-1-1 Namba", "Chuo-ku", "Osaka", "542-0076"),
    ("3-4-5 Sakae", "Naka-ku", "Aichi", "460-0008"),
    ("4-2-8 Hakata", "Hakata-ku", "Fukuoka", "812-0011"),
]
INDONESIA_BILLING_NAMES = [
    ("Budi", "Santoso"),
    ("Agus", "Wijaya"),
    ("Siti", "Rahma"),
    ("Dewi", "Lestari"),
    ("Rizky", "Pratama"),
]
INDONESIA_BILLING_STREETS = [
    ("Jl. Jend. Sudirman No. 1", "Jakarta", "DKI Jakarta", "10210"),
    ("Jl. MH Thamrin No. 10", "Jakarta", "DKI Jakarta", "10350"),
    ("Jl. Asia Afrika No. 8", "Bandung", "Jawa Barat", "40111"),
    ("Jl. Basuki Rahmat No. 5", "Surabaya", "Jawa Timur", "60271"),
]
PAYMENT_EMAIL_DOMAINS = ("gmail.com", "outlook.com", "yahoo.com", "icloud.com", "hotmail.com")
COUNTRY_CURRENCY = {
    "AT": "EUR",
    "AU": "AUD",
    "BE": "EUR",
    "BR": "BRL",
    "CA": "CAD",
    "CH": "CHF",
    "CZ": "CZK",
    "DE": "EUR",
    "DK": "DKK",
    "ES": "EUR",
    "FI": "EUR",
    "FR": "EUR",
    "GB": "GBP",
    "HK": "HKD",
    "ID": "IDR",
    "IE": "EUR",
    "IN": "INR",
    "IT": "EUR",
    "JP": "JPY",
    "KR": "KRW",
    "MX": "MXN",
    "MY": "MYR",
    "NL": "EUR",
    "NO": "NOK",
    "NZ": "NZD",
    "PH": "PHP",
    "PL": "PLN",
    "PT": "EUR",
    "SE": "SEK",
    "SG": "SGD",
    "TH": "THB",
    "TW": "TWD",
    "US": "USD",
    "VN": "VND",
}
LOCALE_MAP = {
    "de": ("de-DE", "de"),
    "en": ("en-US", "en"),
    "en-US": ("en-US", "en"),
    "es": ("es-ES", "es"),
    "fr": ("fr-FR", "fr"),
    "id": ("id-ID", "id"),
    "it": ("it-IT", "it"),
    "ja": ("ja-JP", "ja"),
    "ko": ("ko-KR", "ko"),
    "pt-BR": ("pt-BR", "pt-BR"),
    "zh-CN": ("zh-CN", "zh-CN"),
    "zh-TW": ("zh-TW", "zh-TW"),
}


class LongLinkRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    access_token: str = Field(..., alias="accessToken")
    proxy: str = ""
    stripe_publishable_key: str = ""
    billing_country: str = "US"
    checkout_ui_mode: str = "hosted"
    payment_locale: str = "en"
    link_type: str = "hosted"
    device_id: str = ""
    user_agent: str = ""
    checkout_proxy: str = ""
    provider_proxy: str = ""
    dynamic_proxy_api: str = ""
    dynamic_proxy_retries: int = DEFAULT_DYNAMIC_PROXY_RETRIES
    fast_fail: bool = False
    mode: int = 2
    payment_email: str = ""


class LongLinkResponse(BaseModel):
    ok: bool
    cs_id: str
    processor_entity: str
    billing_country: str
    currency: str
    payment_locale: str
    link_type: str
    payment_method_type: str
    payment_method_id: str
    stripe_redirect_url: str
    provider_redirect_url: str
    fallback: bool = False
    provider_error: str = ""
    proxy_used: str = ""
    proxy_attempt: int = 1
    proxy_total: int = 1
    session_index: int = 0
    session_count: int = 1
    session_label: str = ""
    logs: list[str] = []
    stripe_hosted_url: str
    hosted_long_url: str = ""
    long_url: str


class ProxyCheckRequest(BaseModel):
    proxy: str = ""
    checkout_proxy: str = ""
    provider_proxy: str = ""
    dynamic_proxy_api: str = ""


class ProxyCheckResponse(BaseModel):
    ok: bool
    source: str = ""
    phase: str = ""
    proxy_used: str = ""
    ip: str = ""
    checkout_proxy_used: str = ""
    checkout_ip: str = ""
    provider_proxy_used: str = ""
    provider_ip: str = ""
    chatgpt_status: int = 0
    error: str = ""


class ProxyPoolResponse(BaseModel):
    ok: bool
    pool: list[dict[str, Any]]


PROXY_POOL: list[dict[str, Any]] = []


def new_session() -> Any:
    if CurlCffiSession is not None:
        try:
            return CurlCffiSession(impersonate="chrome")
        except Exception:
            pass
    return requests.Session()


def effective_default_proxy(proxy: str = "") -> str:
    return str(proxy or "").strip() or DEFAULT_PROXY


def proxy_candidates(proxy: str) -> list[str]:
    if "pickdynamicips" in str(proxy or ""):
        return [""]
    values: list[str] = []
    for item in re.split(r"[\r\n,;]+", str(proxy or "")):
        values.extend(normalize_proxy_urls(item))
    return values or [""]


def looks_like_dynamic_proxy_api(value: str) -> bool:
    text = str(value or "").strip().lower()
    return text.startswith(("http://", "https://")) and "pickdynamicips" in text


def extract_proxy_from_payload(value: Any) -> str:
    if isinstance(value, str):
        text = value.strip()
        match = re.search(r"(?:(?:https?|socks5h?|socks5)://)?[^\s,;]+@[A-Za-z0-9.-]+:\d+", text)
        if match:
            return match.group(0)
        for line in text.splitlines():
            candidate = line.strip()
            parts = candidate.split(":")
            if len(parts) >= 4 and parts[1].isdigit():
                return candidate
        return ""
    if isinstance(value, dict):
        for key in ("proxy", "data", "result", "list"):
            found = extract_proxy_from_payload(value.get(key))
            if found:
                return found
        for item in value.values():
            found = extract_proxy_from_payload(item)
            if found:
                return found
    if isinstance(value, list):
        for item in value:
            found = extract_proxy_from_payload(item)
            if found:
                return found
    return ""


def fetch_dynamic_proxy(api_url: str, fallback_proxy: str = "", timeout: int = 8, attempts: int = 2) -> str:
    url = str(api_url or "").strip()
    if not url:
        return ""
    fb_proxy = str(fallback_proxy or "").strip()
    last_err = ""
    for attempt in range(1, max(1, attempts) + 1):
        try:
            session = new_session()
            if fb_proxy:
                set_proxy_url(session, fb_proxy)
            # cache-buster 防止 API 返回相同代理
            sep = "&" if "?" in url else "?"
            fetch_url = f"{url}{sep}_t={int(time.time() * 1000)}"
            response = session.get(fetch_url, timeout=timeout)
            if response.status_code >= 400:
                raise Exception(f"HTTP {response.status_code}: {response.text[:200]}")
            try:
                raw_proxy = extract_proxy_from_payload(response.json())
            except Exception:
                raw_proxy = extract_proxy_from_payload(response.text)
            query = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))
            scheme = "socks5h" if str(query.get("p") or "").lower().startswith("socks") else "http"
            proxy = normalize_dynamic_proxy(raw_proxy, scheme)
            if not proxy:
                raise HTTPException(status_code=502, detail="dynamic proxy API response missing proxy")
            return proxy
        except Exception as exc:
            last_err = str(exc)
            if attempt < max(1, attempts):
                time.sleep(1.0 * attempt)
    raise HTTPException(status_code=502, detail=f"dynamic proxy API failed: {last_err}")


def _jp_proxy(timeout: int = 8, attempts: int = 1) -> str:
    """JP 代理：优先隧道，fallback 动态 API"""
    if JP_TUNNEL_PROXY:
        return JP_TUNNEL_PROXY
    return fetch_dynamic_proxy(KOOKEEY_JP_API, timeout=timeout, attempts=attempts)


def _us_proxy(timeout: int = 8, attempts: int = 1) -> str:
    """US 代理：优先隧道，fallback 动态 API"""
    if US_TUNNEL_PROXY:
        return US_TUNNEL_PROXY
    return fetch_dynamic_proxy(KOOKEEY_US_API, timeout=timeout, attempts=attempts)


def probe_proxy_ip(proxy: str) -> tuple[str, str]:
    if not proxy:
        return "", "proxy is empty"
    endpoints = (
        ("https://api.ipify.org?format=json", "ip"),
    )
    for url, key in endpoints:
        try:
            session = new_session()
            set_proxy_url(session, proxy)
            response = session.get(url, timeout=PROXY_PROBE_TIMEOUT)
            response.raise_for_status()
            payload = response.json() or {}
            ip = str(payload.get(key) or "").split(",")[0].strip()
            if ip:
                return ip, ""
        except Exception as exc:
            return "", str(exc)
    return "", "no endpoints"


def record_proxy_pool(proxy: str, status: str, ip: str = "", error: str = "", attempt: str = "") -> None:
    item = {
        "proxy": mask_proxy(proxy),
        "ip": ip,
        "status": status,
        "error": error[:240],
        "attempt": attempt,
        "updated_at": time.strftime("%H:%M:%S"),
    }
    PROXY_POOL.append(item)
    del PROXY_POOL[:-30]


def normalize_dynamic_proxy(raw_proxy: str, scheme: str) -> str:
    value = str(raw_proxy or "").strip()
    if not value:
        return ""
    if "://" in value:
        return value
    if "@" in value:
        return f"{scheme}://{value}"
    parts = value.split(":")
    if len(parts) >= 4 and parts[1].isdigit():
        host, port, username = parts[:3]
        password = ":".join(parts[3:])
        return f"{scheme}://{username}:{password}@{host}:{port}"
    return ""


def http_proxy_connect_preflight(proxy: str, target: str = "chatgpt.com:443", timeout: float = 3) -> tuple[bool, str]:
    parsed = urlsplit(str(proxy or ""))
    if parsed.scheme.lower() not in {"http", "https"}:
        return True, "skip non-http proxy"
    host = parsed.hostname or ""
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    if not host:
        return False, "proxy host missing"
    auth = ""
    if parsed.username:
        username = parsed.username or ""
        password = parsed.password or ""
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        auth = f"Proxy-Authorization: Basic {token}\r\n"
    request = (
        f"CONNECT {target} HTTP/1.1\r\n"
        f"Host: {target}\r\n"
        f"{auth}"
        "Proxy-Connection: Keep-Alive\r\n\r\n"
    )
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.settimeout(timeout)
        sock.sendall(request.encode())
        data = sock.recv(256)
        sock.close()
    except Exception as exc:
        return False, str(exc)
    if not data:
        return False, "empty proxy response"
    first_line = data.decode("latin1", errors="replace").splitlines()[0] if data else ""
    return first_line.startswith("HTTP/1.1 200") or first_line.startswith("HTTP/1.0 200"), first_line


def ensure_proxy_ready(
    region: str,
    proxy: str,
    ui_logs: list[str],
    target: str,
    dynamic_api: str = "",
    attempts: int = 2,
) -> str:
    current = str(proxy or "").strip()
    for probe_try in range(1, max(1, attempts) + 1):
        if not current:
            current = _refresh_proxy(region, ui_logs, label=f"{region} preflight", dynamic_api=dynamic_api)
            if not current:
                continue
        ok, detail = http_proxy_connect_preflight(current, target=target, timeout=3)
        if ok:
            add_ui_log(ui_logs, "proxy", f"{region} CONNECT ok {mask_proxy(current)}")
            return current
        add_ui_log(ui_logs, "proxy", f"{region} CONNECT fail {mask_proxy(current)} {str(detail)[:80]}")
        current = ""
    return ""


def normalize_proxy_urls(proxy: str) -> list[str]:
    value = str(proxy or "").strip()
    if not value:
        return []
    if "://" in value:
        return [value]
    if "@" in value:
        return [f"http://{value}"]
    parts = value.split(":")
    if len(parts) >= 4 and parts[1].isdigit():
        fixed = normalize_dynamic_proxy(value, "http")
        return [fixed] if fixed else []
    return [f"http://{value}"]


def proxy_api_input(value: str) -> str:
    text = str(value or "").strip()
    return text if looks_like_dynamic_proxy_api(text) else ""


def direct_proxy_input(value: str) -> str:
    text = str(value or "").strip()
    if not text or looks_like_dynamic_proxy_api(text):
        return ""
    normalized = normalize_proxy_urls(text)
    return normalized[0] if normalized else text


def resolve_proxy_input(value: str, timeout: int = 8, attempts: int = 1) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if looks_like_dynamic_proxy_api(text):
        return fetch_dynamic_proxy(text, timeout=timeout, attempts=attempts)
    normalized = normalize_proxy_urls(text)
    return normalized[0] if normalized else text


def set_proxy_url(session: Any, proxy: str) -> None:
    proxy = str(proxy or "").strip()
    desired = {"http": proxy, "https": proxy} if proxy else {}
    current = getattr(session, "proxies", {}) or {}
    if current == desired:
        return
    if current:
        adapters = getattr(session, "adapters", None)
        if isinstance(adapters, dict):
            for adapter in adapters.values():
                try:
                    adapter.close()
                except Exception:
                    pass
        else:
            try:
                session.close()
            except Exception:
                pass
    session.proxies = desired


def set_proxy(session: Any, proxy: str) -> None:
    set_proxy_url(session, effective_default_proxy(proxy))


def mask_proxy(proxy: str) -> str:
    value = str(proxy or "").strip()
    if not value:
        return "direct"
    return re.sub(r"//([^:/@\s]+):([^@\s]+)@", r"//\1:***@", value)


def log_event(request_id: str, stage: str, message: str, **fields: Any) -> None:
    safe_fields = {key: value for key, value in fields.items() if value not in ("", None)}
    logger.info(
        json.dumps(
            {"request_id": request_id, "stage": stage, "message": message, **safe_fields},
            ensure_ascii=False,
            default=str,
        )
    )


_log_cb_local = threading.local()

def set_log_callback(cb: Callable[[str, str], None] | None) -> None:
    _log_cb_local.cb = cb

def get_log_callback() -> Callable[[str, str], None] | None:
    return getattr(_log_cb_local, "cb", None)

def add_ui_log(logs: list[str], stage: str, message: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} [{stage}] {message}"
    logs.append(line)
    cb = get_log_callback()
    if cb:
        try:
            cb(line)
        except Exception:
            pass


def is_transient_transport_error(exc: Exception) -> bool:
    return is_transient_transport_text(str(exc))


def is_transient_transport_text(value: str) -> bool:
    text = str(value or "").lower()
    markers = (
        "curl: (5)",
        "curl: (28)",
        "curl: (35)",
        "curl: (56)",
        "curl: (97)",
        "timed out",
        "timeout",
        "tls connect error",
        "proxy connect aborted",
        "proxy connect",
        "connection closed unexpectedly",
        "connection to proxy closed",
        "wrong version number",
        "unexpected eof while reading",
        "ssleoferror",
        "remote end closed connection without response",
    )
    return any(marker in text for marker in markers)


def is_session_expired_text(value: str) -> bool:
    text = str(value or "").lower()
    markers = (
        "could not parse your authentication token",
        "authentication token",
        "unauthorized",
        "invalid token",
        "expired token",
        "please try signing in again",
        "signing in again",
    )
    return any(marker in text for marker in markers)


def request_timeout(req: LongLinkRequest) -> int:
    return FAST_FAIL_TIMEOUT if bool(getattr(req, "fast_fail", False)) else DEFAULT_TIMEOUT


def request_retries(req: LongLinkRequest) -> int:
    return 0 if bool(getattr(req, "fast_fail", False)) else DEFAULT_TRANSPORT_RETRIES


def request_with_retry(session: Any, method: str, url: str, **kwargs: Any) -> Any:
    retries = int(kwargs.pop("_retries", DEFAULT_TRANSPORT_RETRIES))
    attempts = max(1, retries + 1)
    last_exc: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return getattr(session, method)(url, **kwargs)
        except Exception as exc:
            last_exc = exc
            if attempt >= attempts or not is_transient_transport_error(exc):
                raise
            time.sleep(0.8 * attempt)
    raise last_exc or RuntimeError("request failed")


def proxy_for_region(proxy: str, region: str) -> str:
    proxy = str(proxy or "").strip()
    region = str(region or "").strip().upper()
    if proxy and region and "region-" in proxy:
        return re.sub(r"region-[A-Za-z]{2}", f"region-{region}", proxy)
    return proxy


def checkout_stage_proxy(req: LongLinkRequest) -> str:
    value = str(req.checkout_proxy or req.proxy or "").strip()
    return direct_proxy_input(value)


def checkout_stage_dynamic_api(req: LongLinkRequest) -> str:
    return proxy_api_input(str(req.checkout_proxy or req.proxy or "").strip()) or str(req.dynamic_proxy_api or "").strip()


def provider_stage_proxy(req: LongLinkRequest) -> str:
    explicit = str(req.provider_proxy or req.proxy or "").strip()
    explicit = direct_proxy_input(explicit)
    if explicit:
        return explicit
    if normalize_link_type(req.link_type) == "gopay":
        return GOPAY_PROVIDER_STAGE_PROXY or proxy_for_region(DEFAULT_PROXY, "ID")
    if PROVIDER_STAGE_PROXY:
        return PROVIDER_STAGE_PROXY
    # 默认：US 隧道代理或动态 API
    try:
        return _us_proxy(timeout=10, attempts=2)
    except Exception:
        return proxy_for_region(DEFAULT_PROXY, "US")


def provider_stage_dynamic_api(req: LongLinkRequest) -> str:
    return proxy_api_input(str(req.provider_proxy or "").strip())


def apply_provider_proxy(chatgpt: Any, proxy: str) -> None:
    set_proxy_url(chatgpt, proxy)


def currency_for_country(country: str) -> str:
    return COUNTRY_CURRENCY.get(str(country or "").upper(), "USD")


def normalize_country(country: str) -> str:
    country = str(country or "").strip().upper()
    return country if country in COUNTRY_CURRENCY else "US"


def normalize_link_type(link_type: str) -> str:
    value = str(link_type or "hosted").strip().lower()
    aliases = {
        "payment": "hosted",
        "pay": "hosted",
        "long": "hosted",
        "pp": "paypal",
        "paypal": "paypal",
        "gopy": "gopay",
        "gopay": "gopay",
    }
    return aliases.get(value, "hosted")


def locale_parts(locale: str) -> tuple[str, str]:
    return LOCALE_MAP.get(str(locale or "").strip(), LOCALE_MAP["en"])


def find_token(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("accessToken", "access_token", "token"):
            token = str(value.get(key) or "").strip()
            if token:
                return token
        for item in value.values():
            token = find_token(item)
            if token:
                return token
    if isinstance(value, list):
        for item in value:
            token = find_token(item)
            if token:
                return token
    return ""


def cookies_from_session_json(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        raw_cookies = value.get("cookies")
        if isinstance(raw_cookies, list):
            cookies: dict[str, str] = {}
            for item in raw_cookies:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "").strip()
                cookie_value = str(item.get("value") or "").strip()
                if name and cookie_value:
                    cookies[name] = cookie_value
            if cookies:
                return cookies
        for item in value.values():
            found = cookies_from_session_json(item)
            if found:
                return found
    if isinstance(value, list):
        for item in value:
            found = cookies_from_session_json(item)
            if found:
                return found
    return {}


def access_token_from_session_cookies(raw: str, req: LongLinkRequest | None = None) -> str:
    text = str(raw or "").strip()
    if not text.startswith(("{", "[")):
        return ""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return ""
    cookies = cookies_from_session_json(data)
    if not cookies:
        return ""

    session = new_session()
    user_agent = (req.user_agent.strip() if req else "") or DEFAULT_USER_AGENT
    session.headers.update(
        {
            "User-Agent": user_agent,
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://chatgpt.com/",
            "Origin": "https://chatgpt.com",
        }
    )
    for name, cookie_value in cookies.items():
        try:
            session.cookies.set(name, cookie_value, domain=".chatgpt.com", path="/")
        except Exception:
            pass
    if req is not None:
        set_proxy(session, req.proxy)
    try:
        response = request_with_retry(
            session,
            "get",
            "https://chatgpt.com/api/auth/session",
            timeout=request_timeout(req) if req else DEFAULT_TIMEOUT,
            _retries=0,
        )
    except Exception:
        return ""
    if response.status_code >= 400:
        return ""
    try:
        payload = response.json() or {}
    except Exception:
        return ""
    return find_token(payload)


def input_has_session_cookies(raw: str) -> bool:
    text = str(raw or "").strip()
    if not text.startswith(("{", "[")):
        return False
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return False
    return bool(cookies_from_session_json(data))


def normalize_access_token(raw: str) -> str:
    token = str(raw or "").strip()
    if not token:
        return ""
    if token.startswith("{") or token.startswith("["):
        try:
            return find_token(json.loads(token))
        except json.JSONDecodeError:
            return ""
    return token


def parse_batch_tokens(raw: str) -> list[str]:
    text = str(raw or "").strip()
    if not text:
        return []
    if text.startswith("{") or text.startswith("["):
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                token = find_token(data)
                return [token] if token else []
            if isinstance(data, list):
                tokens: list[str] = []
                for item in data:
                    token = find_token(item) if isinstance(item, (dict, list)) else normalize_access_token(str(item))
                    if token:
                        tokens.append(token)
                return list(dict.fromkeys(tokens))
        except (json.JSONDecodeError, TypeError):
            pass
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) > 1:
        return list(dict.fromkeys(lines))
    token = normalize_access_token(text)
    return [token] if token else []


def resolve_access_token(raw: str, req: LongLinkRequest | None = None) -> str:
    token = normalize_access_token(raw)
    if token:
        return token
    return access_token_from_session_cookies(raw, req=req)


def extract_token_profile(token: str) -> dict[str, str]:
    try:
        parts = token.split(".")
        if len(parts) < 2:
            return {}
        payload = parts[1]
        payload = payload.replace("-", "+").replace("_", "/")
        payload += "=" * ((4 - len(payload) % 4) % 4)
        data = json.loads(base64.b64decode(payload))
        profile = data.get("https://api.openai.com/profile", {})
        if not isinstance(profile, dict):
            profile = {}
        email = str(profile.get("email") or data.get("email") or "").strip()
        country = ""
        for key in ("country", "billing_country", "account_country", "region"):
            value = str(profile.get(key) or data.get(key) or "").strip().upper()
            if value in COUNTRY_CURRENCY:
                country = value
                break
        return {"email": email, "country": country}
    except Exception:
        return {}


def extract_email_from_token(token: str) -> str:
    return extract_token_profile(token).get("email", "")


def extract_country_from_token(token: str) -> str:
    return extract_token_profile(token).get("country", "")


def effective_country(req: LongLinkRequest) -> str:
    link_type = normalize_link_type(req.link_type)
    if link_type == "gopay":
        return "ID"
    if link_type == "paypal":
        token_country = extract_country_from_token(resolve_access_token(req.access_token, req=req))
        if token_country:
            return token_country
    return normalize_country(req.billing_country)


def extract_processor_entity(data: Any) -> str:
    if not isinstance(data, dict):
        return ""
    direct = data.get("processor_entity") or data.get("processorEntity")
    if direct:
        return str(direct).strip()
    for key in ("checkout_session", "session", "checkout", "data"):
        nested = data.get(key)
        if isinstance(nested, dict):
            found = extract_processor_entity(nested)
            if found:
                return found
    return ""


def build_chatgpt_session(req: LongLinkRequest) -> Any:
    access_token = resolve_access_token(req.access_token, req=req)
    if not access_token:
        if input_has_session_cookies(req.access_token):
            raise HTTPException(
                status_code=401,
                detail=(
                    "session JSON 只有 ChatGPT cookies，没有 accessToken；"
                    "当前环境用 cookies 请求 /api/auth/session 被 ChatGPT/Cloudflare 拒绝。"
                    "请提供包含 accessToken 的 /api/auth/session JSON 或直接粘贴 access token。"
                ),
            )
        raise HTTPException(status_code=400, detail="accessToken is required")

    device_id = req.device_id.strip() or str(uuid.uuid4())
    user_agent = req.user_agent.strip() or DEFAULT_USER_AGENT
    session = new_session()
    session.headers.update(
        {
            "User-Agent": user_agent,
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Authorization": f"Bearer {access_token}",
            "Origin": "https://chatgpt.com",
            "Referer": "https://chatgpt.com/",
            "Content-Type": "application/json",
            "oai-device-id": device_id,
            "oai-language": "en-US",
            "sec-ch-ua": '"Google Chrome";v="147", "Not.A/Brand";v="8", "Chromium";v="147"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "Cookie": f"oai-did={device_id}",
        }
    )
    set_proxy(session, req.proxy)
    return session


def create_checkout(req: LongLinkRequest, chatgpt_session: Any | None = None) -> dict[str, Any]:
    billing_country = effective_country(req)
    currency = currency_for_country(billing_country)
    checkout_ui_mode = (req.checkout_ui_mode or "hosted").strip() or "hosted"
    if normalize_link_type(req.link_type) in {"paypal", "gopay"} and checkout_ui_mode == "hosted":
        checkout_ui_mode = "custom"
    body = {
        "entry_point": "all_plans_pricing_modal",
        "plan_name": "chatgptplusplan",
        "billing_details": {
            "country": billing_country,
            "currency": currency,
        },
        "promo_campaign": {
            "promo_campaign_id": "plus-1-month-free",
            "is_coupon_from_query_param": False,
        },
        "checkout_ui_mode": checkout_ui_mode,
    }
    headers = {
        "Referer": "https://chatgpt.com/",
        "x-openai-target-path": "/backend-api/payments/checkout",
        "x-openai-target-route": "/backend-api/payments/checkout",
    }
    response = request_with_retry(
        chatgpt_session or build_chatgpt_session(req),
        "post",
        "https://chatgpt.com/backend-api/payments/checkout",
        json=body,
        headers=headers,
        timeout=request_timeout(req),
        _retries=request_retries(req),
    )
    if response.status_code >= 400:
        body_text = response.text[:500] if response.text else ""
        if response.status_code == 401 or is_session_expired_text(body_text):
            raise HTTPException(
                status_code=401,
                detail="session/access token 已过期或不可解析，请换一个新的 session/token 后再试",
            )
        if "cannot combine currencies" in body_text.lower():
            raise HTTPException(
                status_code=409,
                detail=(
                    "GoPay needs an IDR checkout, but this Stripe customer already has active USD "
                    "checkout/subscription state. Use a fresh account/customer or wait for the USD "
                    "checkout state to expire; this cannot be bypassed in code."
                ),
            )
        raise HTTPException(
            status_code=response.status_code,
            detail=f"checkout create failed: {body_text}",
        )

    data = response.json() or {}
    cs_id = data.get("checkout_session_id") or data.get("session_id") or data.get("id")
    if not cs_id or not str(cs_id).startswith("cs_"):
        raise HTTPException(status_code=502, detail=f"checkout response missing cs_id: {data}")
    return {
        "cs_id": str(cs_id),
        "processor_entity": extract_processor_entity(data),
        "billing_country": billing_country,
        "currency": currency,
        "publishable_key": str(data.get("publishable_key") or data.get("stripe_publishable_key") or "").strip(),
    }


def stripe_init(cs_id: str, req: LongLinkRequest, proxy_override: str = "") -> dict[str, Any]:
    stripe_pk = req.stripe_publishable_key.strip() or DEFAULT_STRIPE_PK
    browser_locale, elements_locale = locale_parts(req.payment_locale)
    stripe = new_session()
    stripe.headers.update(
        {
            "User-Agent": req.user_agent.strip() or DEFAULT_USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        }
    )
    if proxy_override:
        set_proxy_url(stripe, proxy_override)
    else:
        set_proxy(stripe, req.proxy)
    body = {
        "browser_locale": browser_locale,
        "browser_timezone": "Asia/Shanghai",
        "elements_session_client[client_betas][0]": "custom_checkout_server_updates_1",
        "elements_session_client[client_betas][1]": "custom_checkout_manual_approval_1",
        "elements_session_client[elements_init_source]": "custom_checkout",
        "elements_session_client[referrer_host]": "chatgpt.com",
        "elements_session_client[stripe_js_id]": str(uuid.uuid4()),
        "elements_session_client[locale]": elements_locale,
        "elements_session_client[is_aggregation_expected]": "false",
        "elements_options_client[saved_payment_method][enable_save]": "never",
        "elements_options_client[saved_payment_method][enable_redisplay]": "never",
        "key": stripe_pk,
        "_stripe_version": STRIPE_VERSION_FULL,
    }
    response = request_with_retry(
        stripe,
        "post",
        f"https://api.stripe.com/v1/payment_pages/{cs_id}/init",
        data=body,
        timeout=request_timeout(req),
        _retries=request_retries(req),
    )
    if response.status_code >= 400:
        raise HTTPException(
            status_code=response.status_code,
            detail=f"stripe init failed: {response.text[:500]}",
        )
    return response.json() or {}


def stripe_init_gopay_checksum(stripe: Any, cs_id: str, stripe_pk: str, req: LongLinkRequest) -> str:
    browser_locale, elements_locale = locale_parts(req.payment_locale)
    body = {
        "browser_locale": browser_locale,
        "browser_timezone": "Asia/Shanghai",
        "elements_session_client[client_betas][0]": "custom_checkout_server_updates_1",
        "elements_session_client[client_betas][1]": "custom_checkout_manual_approval_1",
        "elements_session_client[elements_init_source]": "custom_checkout",
        "elements_session_client[referrer_host]": "chatgpt.com",
        "elements_session_client[stripe_js_id]": str(uuid.uuid4()),
        "elements_session_client[locale]": elements_locale,
        "elements_session_client[is_aggregation_expected]": "false",
        "key": stripe_pk,
    }
    response = request_with_retry(
        stripe,
        "post",
        f"https://api.stripe.com/v1/payment_pages/{cs_id}/init",
        data=body,
        timeout=request_timeout(req),
        _retries=request_retries(req),
    )
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=f"stripe gopay init failed: {response.text[:500]}")
    checksum = str((response.json() or {}).get("init_checksum") or "").strip()
    if not checksum:
        raise HTTPException(status_code=502, detail=f"stripe gopay init missing init_checksum: {response.text[:300]}")
    return checksum


def to_openai_pay_url(stripe_hosted_url: str) -> str:
    url = str(stripe_hosted_url or "").strip()
    if not url:
        return ""
    if url.startswith("https://checkout.stripe.com"):
        return "https://pay.openai.com" + url[len("https://checkout.stripe.com") :]

    parsed = urlsplit(url)
    if parsed.netloc.lower() == "checkout.stripe.com":
        return urlunsplit((parsed.scheme or "https", "pay.openai.com", parsed.path, parsed.query, parsed.fragment))
    return url


def is_paypal_billing_agreement_url(url: str) -> bool:
    parsed = urlsplit(str(url or "").strip())
    host = (parsed.netloc or "").lower()
    if not (host == "paypal.com" or host.endswith(".paypal.com")):
        return False
    if parsed.path.rstrip("/").lower() != "/agreements/approve":
        return False
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    return str(query.get("ba_token") or "").startswith("BA-")


def is_stripe_provider_redirect_url(url: str) -> bool:
    parsed = urlsplit(str(url or "").strip())
    host = (parsed.netloc or "").lower()
    path = parsed.path.lower()
    return host == "pm-redirects.stripe.com" and ("/authorize/" in path or "/return/" in path)


def is_payment_success_redirect_url(url: str) -> bool:
    parsed = urlsplit(str(url or "").strip())
    host = (parsed.netloc or "").lower()
    path = parsed.path.lower()
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if host == "pm-redirects.stripe.com" and "/return/" in path and query.get("status") == "success":
        return True
    if host == "pay.openai.com" and query.get("redirect_status") == "succeeded":
        return True
    if host == "pay.openai.com" and str(query.get("returned_from_redirect") or "").lower() == "true":
        return True
    return host == "chatgpt.com" and path.startswith("/payments/success")


def _clean_candidate_url(value: str) -> str:
    url = unescape(str(value or "").strip()).replace("\\/", "/")
    for escaped, plain in (
        ("\\u0026", "&"),
        ("\\u003d", "="),
        ("\\u003f", "?"),
        ("\\u002f", "/"),
        ("\\u003a", ":"),
    ):
        url = url.replace(escaped, plain).replace(escaped.upper(), plain)
    if "%3a%2f%2f" in url.lower():
        url = unquote(url)
    return url.rstrip(".,;)'\"<>]}\\")


def urls_from_text(value: str) -> list[str]:
    text = str(value or "")
    if not text:
        return []
    candidates = URL_RE.findall(text) + ENCODED_URL_RE.findall(text)
    if text.lstrip().lower().startswith(("http://", "https://", "http%3a%2f%2f", "https%3a%2f%2f")):
        candidates.insert(0, text)
    urls: list[str] = []
    seen: set[str] = set()
    for raw in candidates:
        url = _clean_candidate_url(raw)
        parsed = urlsplit(url)
        if parsed.scheme in {"http", "https"} and parsed.netloc and url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def urls_from_any(value: Any, limit: int = 200) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()

    def add(url: str) -> None:
        if url and url not in seen and len(urls) < limit:
            seen.add(url)
            urls.append(url)

    def walk(item: Any) -> None:
        if len(urls) >= limit:
            return
        if isinstance(item, str):
            for url in urls_from_text(item):
                add(url)
            return
        if isinstance(item, dict):
            for nested in item.values():
                walk(nested)
            return
        if isinstance(item, list):
            for nested in item:
                walk(nested)

    walk(value)
    return urls


def best_provider_candidate_url(value: Any, preferred_hosts: tuple[str, ...] = ()) -> str:
    candidates = urls_from_any(value)
    for url in candidates:
        if is_paypal_billing_agreement_url(url):
            return url
    if preferred_hosts:
        for url in candidates:
            if not is_payment_success_redirect_url(url) and url_matches_host(url, preferred_hosts):
                return url
    for url in candidates:
        if is_stripe_provider_redirect_url(url) and not is_payment_success_redirect_url(url):
            return url
    return ""


def final_long_url(link_type: str, provider: dict[str, str], hosted_long_url: str) -> str:
    normalized = normalize_link_type(link_type)
    provider_url = str(provider.get("provider_redirect_url") or "").strip()
    if normalized == "paypal":
        return provider_url if is_paypal_billing_agreement_url(provider_url) else ""
    if normalized == "gopay" and provider_url:
        return provider_url
    return to_openai_pay_url(hosted_long_url)


def processor_entity_for_country(country: str, processor_entity: str = "") -> str:
    entity = str(processor_entity or "").strip()
    if entity:
        return entity
    return "openai_llc" if str(country or "").upper() == "US" else "openai_ie"


def chatgpt_success_return_url(cs_id: str, country: str, processor_entity: str = "") -> str:
    entity = processor_entity_for_country(country, processor_entity)
    return f"https://chatgpt.com/checkout/verify?stripe_session_id={cs_id}&processor_entity={entity}&plan_type=plus"


def stripe_checkout_long_url(cs_id: str, country: str, processor_entity: str = "") -> str:
    return (
        f"https://checkout.stripe.com/c/pay/{cs_id}"
        f"?returned_from_redirect=true&ui_mode=custom&return_url="
        f"{quote(chatgpt_success_return_url(cs_id, country, processor_entity), safe='')}"
    )


def stripe_confirm_return_url(cs_id: str, checkout: dict[str, Any], stripe_hosted_url: str) -> str:
    hosted_url = to_openai_pay_url(stripe_hosted_url) or stripe_checkout_long_url(
        cs_id,
        checkout["billing_country"],
        checkout.get("processor_entity", ""),
    )
    if "pay.openai.com/" in hosted_url or "checkout.stripe.com/" in hosted_url:
        parsed = urlsplit(hosted_url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        query.setdefault(
            "success_return_url",
            chatgpt_success_return_url(
                cs_id,
                checkout["billing_country"],
                checkout.get("processor_entity", ""),
            ),
        )
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment))
    return hosted_url


def expected_amount(init_payload: Any) -> str:
    if not isinstance(init_payload, dict):
        return "0"
    total_summary = init_payload.get("total_summary")
    if isinstance(total_summary, dict) and total_summary.get("due") is not None:
        return str(total_summary.get("due"))
    invoice = init_payload.get("invoice")
    if isinstance(invoice, dict) and invoice.get("amount_due") is not None:
        return str(invoice.get("amount_due"))
    line_items = init_payload.get("line_items")
    if isinstance(line_items, list):
        total = 0
        found = False
        for item in line_items:
            if isinstance(item, dict) and item.get("amount") is not None:
                try:
                    total += int(item.get("amount") or 0)
                    found = True
                except Exception:
                    pass
        if found:
            return str(total)
    return "0"


def stripe_context(cs_id: str, init_payload: dict[str, Any], req: LongLinkRequest) -> dict[str, Any]:
    _, elements_locale = locale_parts(req.payment_locale)
    return {
        "stripe_js_id": str(uuid.uuid4()),
        "elements_session_id": f"elements_session_{uuid.uuid4().hex[:11]}",
        "elements_session_config_id": str(init_payload.get("config_id") or uuid.uuid4()),
        "config_id": init_payload.get("config_id") or "",
        "init_checksum": init_payload.get("init_checksum") or "",
        "currency": str(init_payload.get("currency") or currency_for_country(effective_country(req))).lower(),
        "checkout_amount": expected_amount(init_payload),
        "locale": elements_locale,
    }


def random_payment_email(first_name: str, last_name: str) -> str:
    local = re.sub(r"[^a-z0-9]+", "", f"{first_name}{last_name}".lower())
    if len(local) < 4:
        local = f"buyer{random.randint(100, 999)}"
    return f"{local}{random.randint(1000, 99999)}@{random.choice(PAYMENT_EMAIL_DOMAINS)}"


EU_BILLING_NAMES = [
    ("Luca", "Müller"),
    ("Emma", "Schmidt"),
    ("Leon", "Weber"),
    ("Mia", "Fischer"),
    ("Noah", "Wagner"),
]
EU_BILLING_STREETS = [
    ("Friedrichstraße 123", "Berlin", "BE", "10117"),
    ("Karlsplatz 8", "München", "BY", "80335"),
    ("Rue de la Loi 56", "Brussels", "BRU", "1040"),
    ("Damrak 45", "Amsterdam", "NH", "1012 LL"),
    ("Gran Via 22", "Madrid", "M", "28013"),
]
COUNTRY_BILLING_STREETS = {
    "DE": [
        ("Friedrichstraße 123", "Berlin", "BE", "10117"),
        ("Karlsplatz 8", "München", "BY", "80335"),
    ],
    "FR": [
        ("10 Rue de Rivoli", "Paris", "IDF", "75004"),
        ("25 Rue Nationale", "Lyon", "ARA", "69002"),
    ],
    "IT": [
        ("Via Roma 12", "Milano", "MI", "20121"),
        ("Via del Corso 45", "Roma", "RM", "00186"),
    ],
    "ES": [
        ("Gran Via 22", "Madrid", "M", "28013"),
        ("Carrer de Mallorca 401", "Barcelona", "CT", "08013"),
    ],
    "NL": [
        ("Damrak 45", "Amsterdam", "NH", "1012 LL"),
        ("Coolsingel 80", "Rotterdam", "ZH", "3011 AD"),
    ],
    "BE": [
        ("Rue de la Loi 56", "Brussels", "BRU", "1040"),
        ("Meir 20", "Antwerp", "VAN", "2000"),
    ],
    "GB": [
        ("221B Baker Street", "London", "ENG", "NW1 6XE"),
        ("10 Market Street", "Manchester", "ENG", "M1 1PT"),
    ],
    "CA": [
        ("100 Queen Street", "Toronto", "ON", "M5H 2N2"),
        ("200 Burrard Street", "Vancouver", "BC", "V6C 3L6"),
    ],
    "AU": [
        ("1 George Street", "Sydney", "NSW", "2000"),
        ("120 Collins Street", "Melbourne", "VIC", "3000"),
    ],
}


def payment_email_for_req(req: LongLinkRequest) -> str:
    explicit = str(req.payment_email or "").strip()
    if explicit:
        return explicit
    if int(getattr(req, "mode", 2) or 2) != 1:
        return extract_email_from_token(resolve_access_token(req.access_token, req=req))
    return ""


def billing_for_link_type(link_type: str, country: str = "", custom_email: str = "") -> dict[str, str]:
    normalized = normalize_link_type(link_type)
    cc = normalize_country(country) if country else "US"
    if normalized == "paypal":
        if cc == "US":
            first_name, last_name = random.choice(US_BILLING_NAMES)
            line1, city, state, postal_code = random.choice(US_BILLING_STREETS)
        elif cc == "JP":
            first_name, last_name = random.choice(JAPAN_BILLING_NAMES)
            line1, city, state, postal_code = random.choice(JAPAN_BILLING_STREETS)
        else:
            first_name, last_name = random.choice(EU_BILLING_NAMES)
            line1, city, state, postal_code = random.choice(COUNTRY_BILLING_STREETS.get(cc, EU_BILLING_STREETS))
        return {
            "name": f"{first_name} {last_name}",
            "email": custom_email.strip() or random_payment_email(first_name, last_name),
            "country": cc,
            "line1": line1,
            "city": city,
            "state": state,
            "postal_code": postal_code,
        }
    if normalized == "gopay":
        first_name, last_name = random.choice(INDONESIA_BILLING_NAMES)
        line1, city, state, postal_code = random.choice(INDONESIA_BILLING_STREETS)
        return {
            "name": f"{first_name} {last_name}",
            "email": custom_email.strip() or random_payment_email(first_name, last_name),
            "country": "ID",
            "line1": line1,
            "city": city,
            "state": state,
            "postal_code": postal_code,
        }
    first_name, last_name = random.choice(US_BILLING_NAMES)
    line1, city, state, postal_code = random.choice(US_BILLING_STREETS)
    return {
        "name": f"{first_name} {last_name}",
        "email": custom_email.strip() or random_payment_email(first_name, last_name),
        "country": "US",
        "line1": line1,
        "city": city,
        "state": state,
        "postal_code": postal_code,
    }


def build_stripe_session(req: LongLinkRequest, proxy_override: str = "") -> Any:
    stripe = new_session()
    stripe.headers.update(
        {
            "User-Agent": req.user_agent.strip() or DEFAULT_USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        }
    )
    if proxy_override:
        set_proxy_url(stripe, proxy_override)
    else:
        set_proxy(stripe, req.proxy)
    return stripe


def stripe_create_payment_method(
    stripe: Any,
    cs_id: str,
    stripe_pk: str,
    billing: dict[str, str],
    payment_method_type: str,
    ctx: dict[str, Any],
    req: LongLinkRequest,
) -> str:
    payment_method_type = normalize_link_type(payment_method_type)
    if payment_method_type == "gopay":
        body = {
            "billing_details[name]": billing.get("name") or "Budi Santoso",
            "billing_details[email]": billing.get("email") or "buyer@example.com",
            "billing_details[address][country]": billing.get("country") or "ID",
            "billing_details[address][line1]": billing.get("line1") or "Jl. Jend. Sudirman No. 1",
            "billing_details[address][city]": billing.get("city") or "Jakarta",
            "billing_details[address][postal_code]": billing.get("postal_code") or "10210",
            "billing_details[address][state]": billing.get("state") or "DKI Jakarta",
            "type": "gopay",
            "client_attribution_metadata[checkout_session_id]": cs_id,
            "key": stripe_pk,
        }
    else:
        runtime_version = str(ctx.get("runtime_version") or DEFAULT_STRIPE_RUNTIME_VERSION)
        body = {
            "billing_details[name]": billing.get("name") or "John Doe",
            "billing_details[email]": billing.get("email") or "buyer@example.com",
            "billing_details[address][country]": billing.get("country") or "US",
            "billing_details[address][line1]": billing.get("line1") or "3110 Sunset Boulevard",
            "billing_details[address][city]": billing.get("city") or "Los Angeles",
            "billing_details[address][postal_code]": billing.get("postal_code") or "90026",
            "billing_details[address][state]": billing.get("state") or "CA",
            "type": "paypal",
            "payment_user_agent": f"stripe.js/{runtime_version}; stripe-js-v3/{runtime_version}; payment-element; deferred-intent",
            "referrer": "https://chatgpt.com",
            "time_on_page": str(random.randint(25000, 55000)),
            "client_attribution_metadata[checkout_session_id]": cs_id,
            "client_attribution_metadata[client_session_id]": ctx["stripe_js_id"],
            "client_attribution_metadata[checkout_config_id]": ctx.get("config_id") or "",
            "client_attribution_metadata[elements_session_id]": ctx["elements_session_id"],
            "client_attribution_metadata[elements_session_config_id]": ctx["elements_session_config_id"],
            "client_attribution_metadata[merchant_integration_source]": "elements",
            "client_attribution_metadata[merchant_integration_subtype]": "payment-element",
            "client_attribution_metadata[merchant_integration_version]": "2021",
            "client_attribution_metadata[payment_intent_creation_flow]": "deferred",
            "client_attribution_metadata[payment_method_selection_flow]": "automatic",
            "client_attribution_metadata[merchant_integration_additional_elements][0]": "payment",
            "client_attribution_metadata[merchant_integration_additional_elements][1]": "address",
            "key": stripe_pk,
            "_stripe_version": STRIPE_VERSION_FULL,
        }
    response = request_with_retry(
        stripe,
        "post",
        "https://api.stripe.com/v1/payment_methods",
        data=body,
        timeout=request_timeout(req),
        _retries=request_retries(req),
    )
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=f"stripe payment_methods failed: {response.text[:500]}")
    pm_id = str((response.json() or {}).get("id") or "")
    if not pm_id.startswith("pm_"):
        raise HTTPException(status_code=502, detail=f"stripe payment_methods bad response: {response.text[:300]}")
    return pm_id


def stripe_confirm(
    stripe: Any,
    cs_id: str,
    pm_id: str,
    stripe_pk: str,
    payment_method_type: str,
    init_payload: dict[str, Any],
    ctx: dict[str, Any],
    checkout: dict[str, Any],
    req: LongLinkRequest,
    stripe_hosted_url: str,
) -> dict[str, Any]:
    payment_method_type = normalize_link_type(payment_method_type)
    return_url = stripe_confirm_return_url(cs_id, checkout, stripe_hosted_url)
    if payment_method_type == "gopay":
        init_checksum = stripe_init_gopay_checksum(stripe, cs_id, stripe_pk, req)
        body = {
            "guid": uuid.uuid4().hex,
            "muid": uuid.uuid4().hex,
            "sid": uuid.uuid4().hex,
            "payment_method": pm_id,
            "init_checksum": init_checksum,
            "version": "fed52f3bc6",
            "expected_amount": "0",
            "expected_payment_method_type": "gopay",
            "return_url": return_url,
            "elements_session_client[session_id]": f"elements_session_{uuid.uuid4().hex[:11]}",
            "elements_session_client[locale]": locale_parts(req.payment_locale)[1],
            "elements_session_client[referrer_host]": "chatgpt.com",
            "elements_session_client[is_aggregation_expected]": "false",
            "client_attribution_metadata[client_session_id]": str(uuid.uuid4()),
            "client_attribution_metadata[merchant_integration_source]": "elements",
            "client_attribution_metadata[merchant_integration_subtype]": "payment-element",
            "client_attribution_metadata[payment_intent_creation_flow]": "deferred",
            "consent[terms_of_service]": "accepted",
            "key": stripe_pk,
        }
    else:
        runtime_version = str(ctx.get("runtime_version") or DEFAULT_STRIPE_RUNTIME_VERSION)
        body = {
            "guid": uuid.uuid4().hex,
            "muid": uuid.uuid4().hex,
            "sid": uuid.uuid4().hex,
            "payment_method": pm_id,
            "init_checksum": str(init_payload.get("init_checksum") or ctx.get("init_checksum") or ""),
            "version": runtime_version,
            "expected_amount": str(ctx.get("checkout_amount") or expected_amount(init_payload)),
            "expected_payment_method_type": "paypal",
            "return_url": return_url,
            "elements_session_client[session_id]": ctx["elements_session_id"],
            "elements_session_client[locale]": str(ctx.get("locale") or "en"),
            "elements_session_client[referrer_host]": "chatgpt.com",
            "elements_session_client[is_aggregation_expected]": "false",
            "elements_session_client[elements_init_source]": "custom_checkout",
            "elements_session_client[stripe_js_id]": ctx["stripe_js_id"],
            "elements_session_client[client_betas][0]": "custom_checkout_server_updates_1",
            "elements_session_client[client_betas][1]": "custom_checkout_manual_approval_1",
            "elements_options_client[saved_payment_method][enable_save]": "never",
            "elements_options_client[saved_payment_method][enable_redisplay]": "never",
            "client_attribution_metadata[client_session_id]": ctx["stripe_js_id"],
            "client_attribution_metadata[checkout_session_id]": cs_id,
            "client_attribution_metadata[checkout_config_id]": ctx.get("config_id") or "",
            "client_attribution_metadata[elements_session_id]": ctx["elements_session_id"],
            "client_attribution_metadata[elements_session_config_id]": ctx["elements_session_config_id"],
            "client_attribution_metadata[merchant_integration_source]": "checkout",
            "client_attribution_metadata[merchant_integration_subtype]": "payment-element",
            "client_attribution_metadata[merchant_integration_version]": "custom",
            "client_attribution_metadata[payment_intent_creation_flow]": "deferred",
            "client_attribution_metadata[payment_method_selection_flow]": "automatic",
            "client_attribution_metadata[merchant_integration_additional_elements][0]": "payment",
            "client_attribution_metadata[merchant_integration_additional_elements][1]": "address",
            "consent[terms_of_service]": "accepted",
            "key": stripe_pk,
            "_stripe_version": STRIPE_VERSION_FULL,
        }
    response = request_with_retry(
        stripe,
        "post",
        f"https://api.stripe.com/v1/payment_pages/{cs_id}/confirm",
        data=body,
        timeout=request_timeout(req),
        _retries=request_retries(req),
    )
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=f"stripe confirm failed: {response.text[:500]}")
    return response.json() or {}


def extract_redirect_to_url(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    next_action = payload.get("next_action")
    if isinstance(next_action, dict) and next_action.get("type") == "redirect_to_url":
        redirect_to_url = next_action.get("redirect_to_url") or {}
        if isinstance(redirect_to_url, dict):
            url = str(redirect_to_url.get("url") or "").strip()
            if url:
                return url
    for key in ("setup_intent", "payment_intent"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            found = extract_redirect_to_url(nested)
            if found:
                return found
    return best_provider_candidate_url(payload)


def setup_intent_failure_detail(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    setup_intent = payload.get("setup_intent")
    if not isinstance(setup_intent, dict):
        return ""
    error = setup_intent.get("last_setup_error")
    if not isinstance(error, dict):
        return ""
    parts = []
    for key in ("code", "decline_code", "type", "message"):
        value = str(error.get(key) or "").strip()
        if value:
            parts.append(f"{key}={value}")
    payment_method = error.get("payment_method")
    if isinstance(payment_method, dict):
        pm_type = str(payment_method.get("type") or "").strip()
        billing = payment_method.get("billing_details")
        address = billing.get("address") if isinstance(billing, dict) else {}
        country = address.get("country") if isinstance(address, dict) else ""
        email = billing.get("email") if isinstance(billing, dict) else ""
        if pm_type:
            parts.append(f"pm_type={pm_type}")
        if country:
            parts.append(f"billing_country={country}")
        if email:
            parts.append(f"billing_email={email}")
    return "; ".join(parts)


def save_debug_payload(prefix: str, key: str, payload: Any) -> None:
    try:
        debug_dir = Path(os.environ.get("TEMP", "/tmp")) / "opll-stripe-debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        debug_file = debug_dir / f"{prefix}_{key}.json"
        if not debug_file.exists():
            debug_file.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
    except Exception:
        pass


def is_terminal_provider_failure_text(value: str) -> bool:
    text = str(value or "").lower()
    return "paypal setup failed:" in text or "setup_attempt_failed" in text


def stripe_payment_page_redirect_url(stripe: Any, cs_id: str, stripe_pk: str, req: LongLinkRequest, timeout_seconds: float = 30, hosted_url: str = "") -> str:
    deadline = time.time() + max(1.0, float(timeout_seconds or 30))
    last_err = ""
    params = {
        "elements_session_client[client_betas][0]": "custom_checkout_server_updates_1",
        "elements_session_client[client_betas][1]": "custom_checkout_manual_approval_1",
        "elements_session_client[elements_init_source]": "custom_checkout",
        "elements_session_client[referrer_host]": "chatgpt.com",
        "elements_session_client[session_id]": f"elements_session_{uuid.uuid4().hex[:11]}",
        "elements_session_client[stripe_js_id]": str(uuid.uuid4()),
        "elements_session_client[locale]": locale_parts(req.payment_locale)[1],
        "elements_session_client[is_aggregation_expected]": "false",
        "elements_options_client[saved_payment_method][enable_save]": "never",
        "elements_options_client[saved_payment_method][enable_redisplay]": "never",
        "key": stripe_pk,
        "_stripe_version": STRIPE_VERSION_FULL,
    }
    while time.time() < deadline:
        response = request_with_retry(
            stripe,
            "get",
            f"https://api.stripe.com/v1/payment_pages/{cs_id}",
            params=params,
            timeout=request_timeout(req),
            _retries=request_retries(req),
        )
        if response.status_code == 200:
            payload = response.json() or {}
            redirect_url = extract_redirect_to_url(payload)
            if redirect_url:
                return redirect_url
            failure = setup_intent_failure_detail(payload)
            if failure:
                save_debug_payload("payment_page", cs_id, payload)
                raise HTTPException(status_code=502, detail=f"paypal setup failed: {failure}")
            # debug: save first response to file for inspection
            save_debug_payload("payment_page", cs_id, payload)
            # log detailed response structure
            all_keys = sorted(payload.keys())
            na = payload.get("next_action")
            si = payload.get("setup_intent")
            pi = payload.get("payment_intent")
            detail = f"keys={all_keys[:30]}"
            if na is not None:
                detail += f" | next_action={sorted(na.keys()) if isinstance(na, dict) else type(na).__name__}"
            if si is not None:
                detail += f" | setup_intent={sorted(si.keys())[:10] if isinstance(si, dict) else type(si).__name__}"
            if pi is not None:
                detail += f" | payment_intent={sorted(pi.keys())[:10] if isinstance(pi, dict) else type(pi).__name__}"
            last_err = detail
        else:
            last_err = f"http {response.status_code}: {response.text[:120]}"
        time.sleep(1)
    raise HTTPException(status_code=504, detail=f"redirect url resolution timeout: {last_err}")


def chatgpt_approve(chatgpt: Any, cs_id: str, checkout: dict[str, Any], req: LongLinkRequest) -> None:
    country = checkout["billing_country"]
    processor_entity = processor_entity_for_country(country, checkout.get("processor_entity", ""))
    try:
        request_with_retry(
            chatgpt,
            "post",
            "https://chatgpt.com/backend-api/sentinel/ping",
            json={},
            headers={
                "Referer": "https://chatgpt.com/",
                "x-openai-target-path": "/backend-api/sentinel/ping",
                "x-openai-target-route": "/backend-api/sentinel/ping",
            },
            timeout=request_timeout(req),
            _retries=request_retries(req),
        )
    except Exception:
        pass
    response = request_with_retry(
        chatgpt,
        "post",
        "https://chatgpt.com/backend-api/payments/checkout/approve",
        json={"checkout_session_id": cs_id, "processor_entity": processor_entity},
        headers={
            "Referer": f"https://chatgpt.com/checkout/{processor_entity}/{cs_id}",
            "x-openai-target-path": "/backend-api/payments/checkout/approve",
            "x-openai-target-route": "/backend-api/payments/checkout/approve",
        },
        timeout=request_timeout(req),
        _retries=request_retries(req),
    )
    if response.status_code >= 400:
        body_text = response.text[:500] if response.text else ""
        if response.status_code == 401 or is_session_expired_text(body_text):
            raise HTTPException(
                status_code=401,
                detail="session/access token 已过期或不可解析，请换一个新的 session/token 后再试",
            )
        raise HTTPException(status_code=response.status_code, detail=f"chatgpt approve failed: {response.text[:500]}")
    try:
        result = (response.json() or {}).get("result")
    except Exception:
        result = ""
    if result != "approved":
        if is_session_expired_text(result):
            raise HTTPException(
                status_code=401,
                detail="session/access token 已过期或不可解析，请换一个新的 session/token 后再试",
            )
        raise HTTPException(status_code=502, detail=f"chatgpt approve unexpected result: {result!r}")


def _approve_loop(
    chatgpt: Any,
    stripe: Any,
    confirm_payload: dict[str, Any],
    cs_id: str,
    stripe_pk: str,
    checkout: dict[str, Any],
    req: LongLinkRequest,
    use_auto_proxy: bool = True,
    provider_proxy_api: str = "",
    ui_logs: list[str] | None = None,
    attempt_label: str = "",
    max_attempts: int = 3,
) -> str:
    """approve：换 JP IP 重试（仅限被 block），成功后持续轮询 redirect"""
    logs = ui_logs or []
    prefix = f"[{attempt_label}] " if attempt_label else ""
    redirect_url = extract_redirect_to_url(confirm_payload)
    if redirect_url:
        return redirect_url

    # 阶段 A：approve（JP IP 被 block 时换 IP 重试，同一 cs_live）
    approved = False
    for approve_try in range(1, max_attempts + 1):
        if approve_try > 1:
            add_ui_log(logs, "approve", f"{prefix}sleep 2s before retry")
            time.sleep(2)
            if use_auto_proxy:
                try:
                    new_jp = _jp_proxy(timeout=8, attempts=1)
                    set_proxy_url(chatgpt, new_jp)
                    add_ui_log(logs, "approve", f"{prefix}switch JP IP same cs_live proxy={mask_proxy(new_jp)}")
                except Exception as exc:
                    add_ui_log(logs, "approve", f"{prefix}switch JP IP failed: {exc}")

        add_ui_log(logs, "approve", f"{prefix}request {approve_try}/{max_attempts}")
        try:
            chatgpt_approve(chatgpt, cs_id, checkout, req)
            add_ui_log(logs, "approve", f"{prefix}approved")
            approved = True
            break
        except HTTPException as exc:
            error_text = str(exc.detail)
            if "block" in error_text.lower() or "403" in error_text or "423" in error_text:
                add_ui_log(logs, "approve", f"{prefix}blocked, retry with new JP IP")
                continue
            # 'expired' 等不可重试错误：直接抛出，外层重建 checkout
            raise
        except Exception:
            add_ui_log(logs, "approve", f"{prefix}transport error, retry")
            time.sleep(1)
            continue

    if not approved:
        raise HTTPException(
            status_code=504,
            detail=f"approve blocked after {max_attempts} JP IP retries",
        )

    # 阶段 B：approve 成功后，持续轮询 redirect（不再重复 approve！）
    add_ui_log(logs, "redirect", f"{prefix}polling redirect (up to 30s)")
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            redirect_url = stripe_payment_page_redirect_url(stripe, cs_id, stripe_pk, req, timeout_seconds=5)
            if redirect_url:
                add_ui_log(logs, "redirect", f"{prefix}got redirect: {redirect_url[:100]}")
                return redirect_url
        except Exception:
            pass
        time.sleep(1)
    raise HTTPException(
        status_code=504,
        detail="redirect not found within 30s after approve",
    )


def redirect_url_after_confirm(
    chatgpt: Any,
    stripe: Any,
    confirm_payload: dict[str, Any],
    cs_id: str,
    stripe_pk: str,
    checkout: dict[str, Any],
    req: LongLinkRequest,
    use_auto_proxy: bool = True,
    provider_proxy_api: str = "",
    ui_logs: list[str] | None = None,
    attempt_label: str = "",
    checkout_proxy_url: str = "",
) -> str:
    return _approve_loop(
        chatgpt, stripe, confirm_payload, cs_id, stripe_pk, checkout, req,
        use_auto_proxy=use_auto_proxy,
        provider_proxy_api=provider_proxy_api,
        ui_logs=ui_logs,
        attempt_label=attempt_label,
        max_attempts=3,
    )


def resolve_external_redirect(
    stripe: Any,
    redirect_url: str,
    preferred_hosts: tuple[str, ...] = (),
    max_hops: int = 8,
    req: LongLinkRequest | None = None,
) -> str:
    current = str(redirect_url or "").strip()
    preferred = tuple(host.lower().lstrip(".") for host in preferred_hosts if host)
    for _ in range(max(1, int(max_hops or 1))):
        if not current:
            return ""
        host = (urlsplit(current).netloc or "").lower()
        if preferred and any(host == item or host.endswith(f".{item}") for item in preferred):
            return current
        if is_paypal_billing_agreement_url(current):
            return current
        try:
            response = request_with_retry(
                stripe,
                "get",
                current,
                allow_redirects=False,
                timeout=request_timeout(req) if req else DEFAULT_TIMEOUT,
                _retries=request_retries(req) if req else DEFAULT_TRANSPORT_RETRIES,
            )
        except Exception:
            return current
        response_candidates: list[Any] = [
            current,
            getattr(response, "url", ""),
            dict(getattr(response, "headers", {}) or {}),
        ]
        try:
            content_type = str(response.headers.get("Content-Type") or "").lower()
            if "json" in content_type:
                response_candidates.append(response.json())
            else:
                response_candidates.append(response.text[:20000])
        except Exception:
            try:
                response_candidates.append(response.text[:20000])
            except Exception:
                pass
        embedded = best_provider_candidate_url(response_candidates, preferred_hosts=preferred_hosts)
        if embedded:
            if preferred and url_matches_host(embedded, preferred_hosts):
                return embedded
            if is_paypal_billing_agreement_url(embedded):
                return embedded
            if embedded != current and is_stripe_provider_redirect_url(embedded):
                current = embedded
                continue
        if response.status_code not in (301, 302, 303, 307, 308):
            return current
        location = str(response.headers.get("Location") or "").strip()
        if not location:
            return current
        current = urljoin(current, location)
    return current


def url_matches_host(url: str, hosts: tuple[str, ...]) -> bool:
    host = (urlsplit(str(url or "")).netloc or "").lower()
    normalized_hosts = tuple(item.lower().lstrip(".") for item in hosts if item)
    return bool(host and any(host == item or host.endswith(f".{item}") for item in normalized_hosts))


def create_provider_link(
    chatgpt: Any,
    checkout: dict[str, Any],
    init_payload: dict[str, Any],
    stripe_hosted_url: str,
    req: LongLinkRequest,
    provider_proxy: str = "",
    checkout_proxy: str = "",
    use_auto_proxy: bool = True,
    provider_proxy_api: str = "",
    request_id: str = "",
    ui_logs: list[str] | None = None,
    attempt_label: str = "",
) -> dict[str, str]:
    logs = ui_logs if ui_logs is not None else []
    prefix = f"[{attempt_label}] " if attempt_label else ""
    link_type = normalize_link_type(req.link_type)
    checkout_pk = str(checkout.get("publishable_key") or "").strip()
    if checkout_pk and not req.stripe_publishable_key.strip():
        req = req.model_copy(update={"stripe_publishable_key": checkout_pk})
    stripe_pk = req.stripe_publishable_key.strip() or DEFAULT_STRIPE_PK
    stripe = build_stripe_session(req, proxy_override=provider_proxy)
    ctx = stripe_context(checkout["cs_id"], init_payload, req)
    billing = billing_for_link_type(link_type, checkout["billing_country"], payment_email_for_req(req))
    add_ui_log(
        logs,
        "provider.pm",
        f"{prefix}billing country={billing.get('country','')} email={billing.get('email','')} city={billing.get('city','')}",
    )
    add_ui_log(logs, "provider.pm", f"{prefix}创建 Stripe payment method")
    log_event(request_id, "provider.pm", "start", link_type=link_type)
    pm_id = stripe_create_payment_method(stripe, checkout["cs_id"], stripe_pk, billing, link_type, ctx, req)
    add_ui_log(logs, "provider.pm", f"{prefix}payment method ok：{pm_id}")
    log_event(request_id, "provider.pm", "ok", payment_method_id=pm_id)
    add_ui_log(logs, "provider.confirm", f"{prefix}确认 Stripe payment page")
    log_event(request_id, "provider.confirm", "start")
    confirm_payload = stripe_confirm(
        stripe,
        checkout["cs_id"],
        pm_id,
        stripe_pk,
        link_type,
        init_payload,
        ctx,
        checkout,
        req,
        stripe_hosted_url,
    )
    confirm_failure = setup_intent_failure_detail(confirm_payload)
    if confirm_failure:
        save_debug_payload("confirm", checkout["cs_id"], confirm_payload)
        raise HTTPException(status_code=502, detail=f"paypal setup failed: {confirm_failure}")
    add_ui_log(logs, "provider.confirm", f"{prefix}confirm ok：keys={','.join(sorted(confirm_payload.keys())[:8])}")
    log_event(request_id, "provider.confirm", "ok", keys=sorted(confirm_payload.keys())[:12])
    add_ui_log(logs, "provider.redirect", f"{prefix}解析 provider redirect")
    log_event(request_id, "provider.redirect", "start")
    # 切回 checkout 代理做 approve
    if checkout_proxy:
        apply_provider_proxy(chatgpt, checkout_proxy)
        add_ui_log(logs, "proxy", f"{prefix}approve 阶段切回 checkout 代理：{mask_proxy(checkout_proxy)}")
    stripe_redirect_url = redirect_url_after_confirm(
        chatgpt,
        stripe,
        confirm_payload,
        checkout["cs_id"],
        stripe_pk,
        checkout,
        req,
        use_auto_proxy=use_auto_proxy,
        ui_logs=logs,
        attempt_label=attempt_label,
    )
    add_ui_log(logs, "provider.redirect", f"{prefix}Stripe redirect：{stripe_redirect_url[:120]}")
    preferred_hosts = ("paypal.com",) if link_type == "paypal" else ()
    provider_url = resolve_external_redirect(stripe, stripe_redirect_url, preferred_hosts=preferred_hosts, req=req)
    if link_type == "paypal" and not is_paypal_billing_agreement_url(provider_url):
        raise HTTPException(status_code=502, detail=f"paypal billing agreement not reached: {provider_url or stripe_redirect_url}")
    add_ui_log(logs, "provider.redirect", f"{prefix}Provider redirect ok：{provider_url[:120]}")
    log_event(request_id, "provider.redirect", "ok", provider_url=provider_url[:200])
    hosted_long_url = to_openai_pay_url(stripe_hosted_url)
    return {
        "payment_method_id": pm_id,
        "stripe_redirect_url": stripe_redirect_url,
        "provider_redirect_url": provider_url,
        "hosted_long_url": hosted_long_url,
        "long_url": final_long_url(link_type, {"provider_redirect_url": provider_url}, hosted_long_url),
    }


app = FastAPI(title="OpenAI Pay Long Link")

# ---- auth (optional) ----
AUTH_PASSWORD = os.getenv("AUTH_PASSWORD", "").strip()
AUTH_TOKENS: dict[str, bool] = {}  # token -> valid


def _auth_required(request: Request) -> None:
    if not AUTH_PASSWORD:
        return
    token = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    if not token or token not in AUTH_TOKENS:
        raise HTTPException(status_code=401, detail="未授权访问")


# ---- static & routes ----
app.mount("/public", StaticFiles(directory=PUBLIC_DIR), name="public")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(PUBLIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/api/auth-status")
def auth_status() -> dict[str, object]:
    return {"auth_enabled": bool(AUTH_PASSWORD)}


@app.post("/api/auth")
def auth_login(body: dict[str, str]) -> dict[str, object]:
    if not AUTH_PASSWORD:
        return {"ok": True, "token": "", "message": "auth disabled"}
    password = (body.get("password") or "").strip()
    if password != AUTH_PASSWORD:
        raise HTTPException(status_code=401, detail="密码错误")
    token = secrets.token_hex(32)
    AUTH_TOKENS[token] = True
    return {"ok": True, "token": token}


@app.post("/api/auth-verify")
def auth_verify(body: dict[str, str]) -> dict[str, object]:
    if not AUTH_PASSWORD:
        return {"valid": True}
    token = (body.get("token") or "").strip()
    return {"valid": token in AUTH_TOKENS}


@app.get("/api/proxy-pool", response_model=ProxyPoolResponse)
def proxy_pool() -> ProxyPoolResponse:
    return ProxyPoolResponse(ok=True, pool=list(reversed(PROXY_POOL[-30:])))


def _probe_one(proxy: str) -> dict[str, Any]:
    normalized = normalize_proxy_urls(proxy)
    proxy = normalized[0] if normalized else str(proxy or "").strip()
    try:
        session = new_session()
        set_proxy_url(session, proxy)
        ip_response = session.get("https://api.ipify.org?format=json", timeout=8)
        ip_response.raise_for_status()
        ip_payload = ip_response.json() or {}
        return {"ok": True, "proxy": proxy, "ip": str(ip_payload.get("ip") or "")}
    except Exception as exc:
        ok, detail = http_proxy_connect_preflight(proxy, target="api.ipify.org:443", timeout=5)
        if ok:
            return {"ok": True, "proxy": proxy, "ip": "", "error": ""}
        return {"ok": False, "proxy": proxy, "ip": "", "error": str(exc) or detail}


def _check_dynamic_proxy_once(dynamic_api: str, fallback_proxy: str = "") -> ProxyCheckResponse:
    try:
        proxy = fetch_dynamic_proxy(dynamic_api, timeout=8, attempts=1)
    except Exception as exc:
        return ProxyCheckResponse(
            ok=False,
            source="dynamic_api",
            phase="api_fetch",
            error=f"kookeey API fetch failed: {exc}",
        )
    result = _probe_one(proxy)
    if result["ok"]:
        return ProxyCheckResponse(
            ok=True,
            source="dynamic_api",
            phase="ip_probe",
            proxy_used=result["proxy"],
            ip=result["ip"],
        )
    return ProxyCheckResponse(
        ok=False,
        source="dynamic_api",
        phase="proxy_probe",
        proxy_used=proxy,
        error=str(result.get("error") or "proxy IP probe failed"),
    )


@app.post("/api/check-proxy")
def check_proxy_quick() -> dict[str, object]:
    """对标 oaipay：返回预配置的 JP/US 代理，无需参数"""
    try:
        jp = _jp_proxy(timeout=10, attempts=1)
    except Exception:
        jp = ""
    try:
        us = _us_proxy(timeout=10, attempts=1)
    except Exception:
        us = ""
    return {"ok": bool(jp and us), "default_proxy": jp, "provider_proxy": us}


@app.post("/api/proxy-check", response_model=ProxyCheckResponse)
def check_proxy(req: ProxyCheckRequest) -> ProxyCheckResponse:
    dynamic_api = str(req.dynamic_proxy_api or "").strip()
    checkout_proxy_raw = str(req.checkout_proxy or req.proxy or "").strip()
    provider_proxy_raw = str(req.provider_proxy or "").strip()
    checkout_proxy_input = resolve_proxy_input(checkout_proxy_raw, timeout=8, attempts=1) if checkout_proxy_raw else ""
    provider_proxy_input = resolve_proxy_input(provider_proxy_raw, timeout=8, attempts=1) if provider_proxy_raw else ""
    proxy_input = checkout_proxy_input
    if not dynamic_api and looks_like_dynamic_proxy_api(proxy_input):
        dynamic_api = proxy_input
    if checkout_proxy_input or provider_proxy_input:
        checkout_result = _probe_one(checkout_proxy_input) if checkout_proxy_input else {"ok": True, "proxy": "", "ip": ""}
        provider_result = _probe_one(provider_proxy_input) if provider_proxy_input else {"ok": True, "proxy": "", "ip": ""}
        errors = []
        if not checkout_result.get("ok"):
            errors.append(f"JP: {checkout_result.get('error') or 'failed'}")
        if not provider_result.get("ok"):
            errors.append(f"US: {provider_result.get('error') or 'failed'}")
        return ProxyCheckResponse(
            ok=not errors,
            source="manual_stage_proxy",
            phase="stage_probe",
            proxy_used=checkout_proxy_input or provider_proxy_input,
            ip=str(checkout_result.get("ip") or provider_result.get("ip") or ""),
            checkout_proxy_used=str(checkout_result.get("proxy") or ""),
            checkout_ip=str(checkout_result.get("ip") or ""),
            provider_proxy_used=str(provider_result.get("proxy") or ""),
            provider_ip=str(provider_result.get("ip") or ""),
            error=" | ".join(errors),
        )
    # 默认用 Kookeey JP API 检测
    if not dynamic_api and not proxy_input and KOOKEEY_JP_API:
        dynamic_api = KOOKEEY_JP_API
    if dynamic_api:
        return _check_dynamic_proxy_once(dynamic_api, proxy_input)
        fetched: list[str] = []
        last_errors: list[str] = []
        fb = str(req.proxy or "").strip()
        for i in range(5):
            try:
                fetched.append(fetch_dynamic_proxy(dynamic_api, fallback_proxy=fb, timeout=10, attempts=1))
            except Exception as exc:
                last_errors.append(f"[{i+1}/5] {exc}")
        if not fetched:
            return ProxyCheckResponse(
                ok=False,
                source="dynamic_api",
                phase="api_fetch",
                error=f"kookeey API 连接失败（5次全部失败）：{' | '.join(last_errors[-3:])}",
            )
        results: list[dict] = []
        with ThreadPoolExecutor(max_workers=min(len(fetched), 5)) as executor:
            futures = {executor.submit(_probe_one, p): p for p in fetched}
            for future in as_completed(futures):
                r = future.result()
                if r["ok"]:
                    return ProxyCheckResponse(
                        ok=True,
                        source="dynamic_api",
                        proxy_used=r["proxy"],
                        ip=r["ip"],
                    )
                results.append(r)
        combined = "; ".join(r["error"][:80] for r in results if r.get("error"))
        return ProxyCheckResponse(ok=False, source="dynamic_api", phase="proxy_probe", error=combined or "all 5 proxies timed out")
    errors: list[str] = []
    for proxy in proxy_candidates(req.proxy):
        try:
            session = new_session()
            set_proxy_url(session, proxy)
            ip_response = session.get("https://api.ipify.org?format=json", timeout=5)
            ip_response.raise_for_status()
            ip_payload = ip_response.json() or {}
            return ProxyCheckResponse(
                ok=True,
                source="manual_proxy",
                phase="ip_probe",
                proxy_used=proxy,
                ip=str(ip_payload.get("ip") or ""),
            )
        except Exception as exc:
            errors.append(f"{proxy or 'direct'}: {exc}")
    return ProxyCheckResponse(ok=False, source="manual_proxy", phase="proxy_probe", error=" | ".join(errors))


def _batch_worker(
    token: str,
    token_index: int,
    token_label: str,
    base_req: LongLinkRequest,
    dynamic_api: str,
    proxy_input: str,
    retries: int,
    request_id: str,
) -> LongLinkResponse | None:
    """
    独立线程：一个号循环代理直到成功或被 Cloudflare 拦截。
    返回 LongLinkResponse 表示成功，None 表示全部失败。
    """
    worker_logs: list[str] = []
    worker_id = f"号{token_index+1}"

    token_req = base_req.model_copy(update={"access_token": token})
    try:
        session = build_chatgpt_session(token_req)
    except Exception as exc:
        add_ui_log(worker_logs, "session", f"{worker_id} 初始化失败：{exc}")
        return None

    add_ui_log(worker_logs, "start", f"{worker_id}（{token_label}）开始，重试 {retries} 次")

    for attempt in range(1, retries + 1):
        proxy = ""
        if dynamic_api:
            try:
                proxy = fetch_dynamic_proxy(dynamic_api)
                proxy_ip, proxy_ip_error = probe_proxy_ip(proxy)
                add_ui_log(
                    worker_logs, "proxy.ip",
                    f"{worker_id} 第 {attempt}/{retries} 次代理：{mask_proxy(proxy)}"
                    + (f"，出口 IP：{proxy_ip}" if proxy_ip else f"，出口 IP 检测失败：{proxy_ip_error}"),
                )
            except Exception as exc:
                add_ui_log(worker_logs, "error", f"{worker_id} 提取代理失败：{exc}")
                time.sleep(random.uniform(0.5, 1.5))
                continue

        set_proxy_url(session, proxy)
        attempt_req = base_req.model_copy(update={"proxy": proxy, "fast_fail": bool(dynamic_api), "access_token": token})

        try:
            result = generate_long_link_once(
                attempt_req, proxy, attempt, retries, request_id, worker_logs, chatgpt_session=session
            )
            if not result.fallback:
                result.session_index = token_index + 1
                result.session_count = 1  # 由调用方覆盖
                result.session_label = token_label
                add_ui_log(worker_logs, "done", f"{worker_id}（{token_label}）成功！")
                result.logs = worker_logs
                return result
            else:
                add_ui_log(worker_logs, "fallback", f"{worker_id} 已回退 hosted，继续")
        except HTTPException as exc:
            error_text = str(exc.detail)
            if "<html" in error_text.lower():
                add_ui_log(worker_logs, "cf", f"{worker_id}（{token_label}）Cloudflare 拦截，线程停止")
                return None
            if exc.status_code in {400, 401, 409}:
                add_ui_log(worker_logs, "error", f"{worker_id} 致命错误 {exc.status_code}：{error_text[:120]}")
                return None
            if is_transient_transport_text(error_text):
                add_ui_log(worker_logs, "retry", f"{worker_id} 传输错误，重试：{error_text[:100]}")
            else:
                add_ui_log(worker_logs, "error", f"{worker_id} 失败：{error_text[:120]}")
        except Exception as exc:
            if is_transient_transport_error(exc):
                add_ui_log(worker_logs, "retry", f"{worker_id} 传输错误，重试：{exc}")
            else:
                add_ui_log(worker_logs, "error", f"{worker_id} 未知错误：{exc}")
                return None

        if attempt < retries:
            time.sleep(random.uniform(0.5, 1.5))

    add_ui_log(worker_logs, "done", f"{worker_id}（{token_label}）{retries} 次全部失败")
    return None


@app.post("/api/long-link", response_model=LongLinkResponse)
def generate_long_link(req: LongLinkRequest, request: Request) -> LongLinkResponse:
    _auth_required(request)
    try:
        return _generate_long_link_core(req)
    except HTTPException as exc:
        try:
            payload = json.loads(str(exc.detail))
            if isinstance(payload, dict) and "logs" in payload:
                return JSONResponse(status_code=exc.status_code, content=payload)
        except (json.JSONDecodeError, TypeError):
            pass
        raise


@app.post("/api/long-link-stream")
async def generate_long_link_stream(req: LongLinkRequest, request: Request):
    _auth_required(request)
    import queue as qmod
    import asyncio as aio

    log_queue: qmod.Queue = qmod.Queue()

    def stream_cb(line: str) -> None:
        log_queue.put({"type": "log", "message": line})

    result_container: dict = {}

    def run() -> None:
        set_log_callback(stream_cb)
        try:
            result = _generate_long_link_core(req)
            log_queue.put({"type": "result", "data": result.model_dump(mode="json")})
        except HTTPException as exc:
            try:
                payload = json.loads(str(exc.detail))
            except Exception:
                payload = {"detail": str(exc.detail)}
            log_queue.put({"type": "error", "detail": payload.get("detail", str(exc.detail)), "logs": payload.get("logs", [])})
        except Exception as exc:
            log_queue.put({"type": "error", "detail": str(exc)})
        finally:
            set_log_callback(None)

    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(run)

    async def event_gen():
        while True:
            try:
                item = log_queue.get(timeout=0.15)
                yield f"data: {json.dumps(item, ensure_ascii=False, default=str)}\n\n"
                if item["type"] in ("result", "error"):
                    break
            except qmod.Empty:
                if future.done():
                    exc = future.exception()
                    if exc:
                        yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)}, ensure_ascii=False)}\n\n"
                    break
                await aio.sleep(0.05)
        executor.shutdown(wait=False)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


def _generate_long_link_core(req: LongLinkRequest) -> LongLinkResponse:
    request_id = uuid.uuid4().hex[:10]
    dynamic_api = checkout_stage_dynamic_api(req)
    proxy_input = checkout_stage_proxy(req)
    # 默认使用 Kookeey JP 动态 API 做 checkout
    if not dynamic_api and not proxy_input and KOOKEEY_JP_API:
        dynamic_api = KOOKEEY_JP_API
    retry_limit = max(1, min(DEFAULT_DYNAMIC_PROXY_RETRIES, int(req.dynamic_proxy_retries or DEFAULT_DYNAMIC_PROXY_RETRIES)))
    candidates = [""] * retry_limit if dynamic_api else proxy_candidates(proxy_input)

    all_tokens = parse_batch_tokens(req.access_token)
    if not all_tokens:
        resolved_token = resolve_access_token(req.access_token, req=req)
        if resolved_token:
            req = req.model_copy(update={"access_token": resolved_token})
            all_tokens = [resolved_token]
    if not all_tokens:
        if input_has_session_cookies(req.access_token):
            raise HTTPException(
                status_code=401,
                detail=(
                    "session JSON 只有 ChatGPT cookies，没有 accessToken；"
                    "当前环境用 cookies 请求 /api/auth/session 被 ChatGPT/Cloudflare 拒绝。"
                    "请提供包含 accessToken 的 /api/auth/session JSON 或直接粘贴 access token。"
                ),
            )
        raise HTTPException(status_code=400, detail="accessToken is required")
    batch_mode = len(all_tokens) > 1

    last_status = 502
    errors: list[str] = []
    ui_logs: list[str] = []
    attempted_count = 0
    seen_proxy_ips: set[str] = set()

    # --- session pool for batch mode ---
    session_pool: list[dict[str, Any]] = []
    shared_session: Any = None
    if batch_mode:
        # === 批量模式：每个号独立线程，各自循环代理，先成功先返回 ===
        retries_per_worker = max(1, len(candidates))
        add_ui_log(ui_logs, "start", f"批量模式：{len(all_tokens)} 个号独立线程，每号重试 {retries_per_worker} 次代理")
        for i, token in enumerate(all_tokens):
            try:
                token_req = req.model_copy(update={"access_token": token})
                sess = build_chatgpt_session(token_req)
                email = extract_email_from_token(token)
                label = email if email else (token[:8] + "…" + token[-4:] if len(token) > 16 else token[:4] + "…" + token[-4:])
                session_pool.append({"session": sess, "label": label, "blocked": False, "index": i, "token": token})
            except Exception as exc:
                add_ui_log(ui_logs, "session", f"号 {i+1}/{len(all_tokens)} 初始化失败：{exc}")
        if not session_pool:
            raise HTTPException(status_code=400, detail="所有号初始化失败")
        add_ui_log(ui_logs, "session", f"会话池就绪：{len(session_pool)} 个号（{', '.join(s['label'] for s in session_pool)}）")

        with ThreadPoolExecutor(max_workers=min(len(session_pool), 3)) as executor:
            futures = {
                executor.submit(
                    _batch_worker,
                    entry["token"],
                    entry["index"],
                    entry["label"],
                    req,
                    dynamic_api,
                    proxy_input,
                    retries_per_worker,
                    request_id,
                ): entry
                for entry in session_pool
            }
            for future in as_completed(futures):
                entry = futures[future]
                try:
                    result = future.result()
                except Exception as exc:
                    add_ui_log(ui_logs, "error", f"号 {entry['index']+1}（{entry['label']}）线程异常：{exc}")
                    continue
                if result is not None:
                    result.session_count = len(all_tokens)
                    merged_logs = list(ui_logs)
                    merged_logs.append(f"{time.strftime('%H:%M:%S')} [batch] 成功：号 {result.session_index}/{len(all_tokens)}（{result.session_label}）")
                    merged_logs.extend(result.logs)
                    result.logs = merged_logs
                    return result
                else:
                    add_ui_log(ui_logs, "batch", f"号 {entry['index']+1}（{entry['label']}）线程结束，未成功")

        add_ui_log(ui_logs, "batch", "所有号线程结束，无成功")
        raise HTTPException(
            status_code=502,
            detail=json.dumps({
                "detail": f"all {len(session_pool)} sessions failed after {retries_per_worker} retries each",
                "logs": ui_logs,
            }, ensure_ascii=False),
        )
    else:
        # 单号模式：默认走基准快路径，失败再由用户决定是否增强重试
        link_type = normalize_link_type(req.link_type)
        fast_req = req.model_copy(update={"fast_fail": link_type in {"paypal", "gopay"}})
        first_proxy = ""
        if not dynamic_api and proxy_input:
            first_proxy = candidates[0] if candidates else ""
            fast_req = fast_req.model_copy(update={"proxy": first_proxy})
        elif dynamic_api and str(req.dynamic_proxy_api or "").strip():
            add_ui_log(ui_logs, "proxy", "single mode: fetch dynamic JP proxy")
            first_proxy = fetch_dynamic_proxy(dynamic_api, timeout=8, attempts=1)
        add_ui_log(ui_logs, "start", f"开始生成，快路径：checkout=3, provider={PROVIDER_MAX_RETRIES}, timeout={request_timeout(fast_req)}s")
        add_ui_log(ui_logs, "limits", f"checkout=3, provider={PROVIDER_MAX_RETRIES}, timeout={request_timeout(fast_req)}s")
        try:
            result = generate_long_link_once(fast_req, first_proxy, 1, 1, request_id, ui_logs)
            result.session_index = 1
            result.session_count = 1
            result.logs = ui_logs
            return result
        except HTTPException as exc:
            first_error_text = str(exc.detail)
            retryable_paypal_setup_failure = (
                link_type == "paypal"
                and int(getattr(req, "mode", 2) or 2) != 1
                and not str(req.payment_email or "").strip()
                and is_terminal_provider_failure_text(first_error_text)
            )
            if retryable_paypal_setup_failure:
                add_ui_log(ui_logs, "retry", "paypal setup failed; retry once with mode=1 random billing email")
                retry_req = fast_req.model_copy(update={"mode": 1, "payment_email": "", "fast_fail": True})
                retry_proxy = ""
                if not dynamic_api and proxy_input:
                    retry_proxy = candidates[0] if candidates else ""
                    retry_req = retry_req.model_copy(update={"proxy": retry_proxy})
                elif dynamic_api:
                    add_ui_log(ui_logs, "proxy", "retry mode: fetch fresh dynamic JP proxy")
                    retry_proxy = fetch_dynamic_proxy(dynamic_api, timeout=8, attempts=1)
                try:
                    result = generate_long_link_once(retry_req, retry_proxy, 1, 1, request_id, ui_logs)
                    result.session_index = 1
                    result.session_count = 1
                    result.logs = ui_logs
                    return result
                except HTTPException as retry_exc:
                    retry_error_text = str(retry_exc.detail)
                    if is_terminal_provider_failure_text(retry_error_text):
                        raise HTTPException(
                            status_code=409,
                            detail=(
                                "session valid, but paypal setup was declined in both token-email and random-email attempts; "
                                "this account is very likely not usable for the current PayPal long-link flow. "
                                f"first={first_error_text}; second={retry_error_text}"
                            ),
                        )
                    exc = retry_exc
            try:
                payload = json.loads(str(exc.detail))
                if isinstance(payload, dict) and "logs" in payload:
                    raise HTTPException(status_code=exc.status_code, detail=json.dumps(payload, ensure_ascii=False))
            except (json.JSONDecodeError, TypeError):
                pass
            raise exc


def generate_long_link_once(
    req: LongLinkRequest,
    proxy_used: str,
    proxy_attempt: int,
    proxy_total: int,
    request_id: str,
    ui_logs: list[str],
    chatgpt_session: Any = None,
) -> LongLinkResponse:
    link_type = normalize_link_type(req.link_type)
    checkout_proxy_input = checkout_stage_proxy(req)
    checkout_dynamic_api = checkout_stage_dynamic_api(req)
    use_auto_proxy = bool(checkout_dynamic_api) or not checkout_proxy_input

    TOTAL_MAX = max(1, int(PROVIDER_MAX_RETRIES))
    attempt = 0

    # 拉第一个 JP 代理（隧道优先）
    jp_proxy = proxy_used or checkout_proxy_input
    if not jp_proxy and use_auto_proxy:
        try:
            jp_proxy = fetch_dynamic_proxy(checkout_dynamic_api, timeout=8, attempts=1) if checkout_dynamic_api else _jp_proxy(timeout=8, attempts=1)
        except Exception as exc:
            add_ui_log(ui_logs, "proxy", f"JP proxy fetch failed: {exc}")
    jp_proxy = ensure_proxy_ready(
        "JP",
        jp_proxy,
        ui_logs,
        target="chatgpt.com:443",
        dynamic_api=checkout_dynamic_api if use_auto_proxy else "",
    )
    if not jp_proxy:
        raise HTTPException(status_code=400, detail="no JP proxy available")

    # 拉第一个 US 代理（隧道优先）
    us_proxy = ""
    if link_type in {"paypal", "gopay"}:
        provider_dynamic_api = provider_stage_dynamic_api(req)
        us_proxy = provider_stage_proxy(req)
        if not us_proxy and provider_dynamic_api:
            try:
                us_proxy = fetch_dynamic_proxy(provider_dynamic_api, timeout=8, attempts=1)
            except Exception as exc:
                add_ui_log(ui_logs, "proxy", f"US proxy fetch failed: {exc}")
        us_proxy = ensure_proxy_ready("US", us_proxy, ui_logs, target="api.stripe.com:443", dynamic_api=provider_dynamic_api)

    # 创建 session + checkout（代理失败自动换 IP 重试 3 次）
    last_checkout_err = ""
    for checkout_retry in range(3):
        if checkout_retry > 0:
            add_ui_log(ui_logs, "proxy", f"checkout retry {checkout_retry+1}/3, refresh JP proxy")
            if use_auto_proxy:
                jp_proxy = _refresh_proxy("JP", ui_logs, dynamic_api=checkout_dynamic_api)
            else:
                jp_proxy = checkout_proxy_input
            jp_proxy = ensure_proxy_ready(
                "JP",
                jp_proxy,
                ui_logs,
                target="chatgpt.com:443",
                dynamic_api=checkout_dynamic_api if use_auto_proxy else "",
            )
        if not jp_proxy:
            raise HTTPException(status_code=400, detail="no JP proxy available")
        add_ui_log(ui_logs, "proxy", f"checkout JP={mask_proxy(jp_proxy)}")
        add_ui_log(ui_logs, "checkout", "checkout: create")
        try:
            req_jp = req.model_copy(update={"proxy": jp_proxy})
            chatgpt = build_chatgpt_session(req_jp)
            checkout = create_checkout(req, chatgpt)
            add_ui_log(ui_logs, "checkout", f"checkout: cs_id={checkout['cs_id']}")
            break
        except Exception as exc:
            if isinstance(exc, HTTPException) and exc.status_code == 401:
                raise
            last_checkout_err = str(exc)[:200]
            if is_session_expired_text(last_checkout_err):
                raise HTTPException(
                    status_code=401,
                    detail="session/access token 已过期或不可解析，请换一个新的 session/token 后再试",
                )
            add_ui_log(ui_logs, "checkout", f"checkout FAIL: {last_checkout_err}")
            if checkout_retry >= 2:
                raise HTTPException(status_code=502, detail=f"initial checkout failed after 3 retries: {last_checkout_err}")
    else:
        raise HTTPException(status_code=502, detail=f"initial checkout failed: {last_checkout_err}")
    checkout_pk = str(checkout.get("publishable_key") or "").strip()
    if checkout_pk and not req.stripe_publishable_key.strip():
        req = req.model_copy(update={"stripe_publishable_key": checkout_pk})
    stripe_pk = req.stripe_publishable_key.strip() or DEFAULT_STRIPE_PK

    if link_type not in {"paypal", "gopay"}:
        init_payload = stripe_init(checkout["cs_id"], req, proxy_override="")
        raw_hosted_url = str(init_payload.get("stripe_hosted_url") or "")
        hosted_url = to_openai_pay_url(raw_hosted_url)
        return LongLinkResponse(
            ok=True, cs_id=checkout["cs_id"], processor_entity=checkout["processor_entity"],
            billing_country=checkout["billing_country"], currency=checkout["currency"],
            payment_locale=locale_parts(req.payment_locale)[0], link_type=link_type,
            payment_method_type="", payment_method_id="",
            stripe_redirect_url="", provider_redirect_url="",
            fallback=False, provider_error="", proxy_used=jp_proxy,
            proxy_attempt=1, proxy_total=1, stripe_hosted_url=raw_hosted_url,
            hosted_long_url=hosted_url,
            long_url=hosted_url,
        )

    add_ui_log(ui_logs, "proxy", f"provider US={mask_proxy(us_proxy)}")

    while attempt < TOTAL_MAX:
        attempt += 1
        add_ui_log(ui_logs, "loop", f"===== round {attempt}/{TOTAL_MAX} cs_live={checkout['cs_id']} =====")

        # 1. US Stripe init
        add_ui_log(ui_logs, "stripe", f"[{attempt}] stripe init US={mask_proxy(us_proxy)}")
        try:
            init_payload = stripe_init(checkout["cs_id"], req, proxy_override=us_proxy)
        except Exception as exc:
            err = str(exc)
            add_ui_log(ui_logs, "stripe", f"[{attempt}] stripe init FAIL: {err[:150]}")
            if "not_active" in err.lower():
                add_ui_log(ui_logs, "checkout", f"[{attempt}] cs_live expired")
                try:
                    chatgpt, checkout, jp_proxy, us_proxy = _safe_recreate_checkout(
                        req, use_auto_proxy, ui_logs, attempt)
                except HTTPException:
                    raise
            else:
                us_proxy = ensure_proxy_ready("US", "", ui_logs, target="api.stripe.com:443")
            continue
        hosted_url = str(init_payload.get("stripe_hosted_url") or "")
        if not hosted_url:
            add_ui_log(ui_logs, "stripe", f"[{attempt}] no hosted_url, keys={sorted(init_payload.keys())[:5]}")
            continue

        # 2. US 创建 PM
        add_ui_log(ui_logs, "pm", f"[{attempt}] create PM US={mask_proxy(us_proxy)}")
        stripe = build_stripe_session(req, proxy_override=us_proxy)
        billing = billing_for_link_type(link_type, checkout["billing_country"], payment_email_for_req(req))
        add_ui_log(
            ui_logs,
            "pm",
            f"[{attempt}] billing country={billing.get('country','')} email={billing.get('email','')} city={billing.get('city','')}",
        )
        ctx = stripe_context(checkout["cs_id"], init_payload, req)
        try:
            pm_id = stripe_create_payment_method(stripe, checkout["cs_id"], stripe_pk, billing, link_type, ctx, req)
        except Exception as exc:
            add_ui_log(ui_logs, "pm", f"[{attempt}] create PM FAIL: {exc}")
            us_proxy = ensure_proxy_ready("US", "", ui_logs, target="api.stripe.com:443")
            continue
        add_ui_log(ui_logs, "pm", f"[{attempt}] PM={pm_id}")

        # 3. US confirm
        add_ui_log(ui_logs, "confirm", f"[{attempt}] confirm")
        try:
            confirm_payload = stripe_confirm(stripe, checkout["cs_id"], pm_id, stripe_pk, link_type, init_payload, ctx, checkout, req, hosted_url)
        except Exception as exc:
            err = str(exc)
            add_ui_log(ui_logs, "confirm", f"[{attempt}] confirm FAIL: {err[:150]}")
            if "not_active" in err.lower():
                add_ui_log(ui_logs, "checkout", f"[{attempt}] cs_live expired")
                try:
                    chatgpt, checkout, jp_proxy, us_proxy = _safe_recreate_checkout(
                        req, use_auto_proxy, ui_logs, attempt)
                except HTTPException:
                    raise
            else:
                us_proxy = ensure_proxy_ready("US", "", ui_logs, target="api.stripe.com:443")
            continue
        confirm_failure = setup_intent_failure_detail(confirm_payload)
        if confirm_failure:
            save_debug_payload("confirm", checkout["cs_id"], confirm_payload)
            add_ui_log(ui_logs, "confirm", f"[{attempt}] setup failure: {confirm_failure[:180]}")
            raise HTTPException(status_code=502, detail=f"paypal setup failed: {confirm_failure}")
        add_ui_log(ui_logs, "confirm", f"[{attempt}] confirm ok")

        # 4. 先查 confirm 里有没有 redirect
        redirect_url = extract_redirect_to_url(confirm_payload)
        if redirect_url:
            add_ui_log(ui_logs, "redirect", f"[{attempt}] redirect in confirm: {redirect_url[:100]}")
        else:
            # 5. approve（JP 代理），失败不阻塞，继续 poll redirect
            add_ui_log(ui_logs, "approve", f"[{attempt}] calling approve JP={mask_proxy(jp_proxy)}")
            set_proxy_url(chatgpt, jp_proxy)
            try:
                chatgpt_approve(chatgpt, checkout["cs_id"], checkout, req)
                add_ui_log(ui_logs, "approve", f"[{attempt}] approved")
            except Exception as exc:
                err_text = str(exc)
                add_ui_log(ui_logs, "approve", f"[{attempt}] approve error: {err_text[:120]}")
                if is_session_expired_text(err_text):
                    raise HTTPException(
                        status_code=401,
                        detail="session/access token 已过期或不可解析，请换一个新的 session/token 后再试",
                    )
                add_ui_log(ui_logs, "approve", f"[{attempt}] non-auth approve error, polling anyway")

            # 6a. 方案 A：轮询 Stripe API 拿 redirect
            add_ui_log(ui_logs, "redirect", f"[{attempt}] polling Stripe API...")
            try:
                redirect_url = stripe_payment_page_redirect_url(stripe, checkout["cs_id"], stripe_pk, req, timeout_seconds=25, hosted_url=hosted_url)
            except HTTPException as exc:
                err_text = str(exc.detail)
                add_ui_log(ui_logs, "redirect", f"[{attempt}] Stripe API redirect failed: {err_text[:180]}")
                if is_terminal_provider_failure_text(err_text):
                    raise
                redirect_url = ""
            except Exception as exc:
                add_ui_log(ui_logs, "redirect", f"[{attempt}] Stripe API redirect error: {str(exc)[:120]}")
                redirect_url = ""

            # 6b. 方案 B：API 没拿到，直接访问 hosted URL 跟踪重定向链
            if not redirect_url and hosted_url:
                add_ui_log(ui_logs, "redirect", f"[{attempt}] fallback: follow hosted URL redirect")
                oai_url = to_openai_pay_url(hosted_url)
                fallback_urls = list(dict.fromkeys([oai_url, hosted_url]))
                for try_url in fallback_urls:
                    if not try_url:
                        continue
                    try:
                        add_ui_log(ui_logs, "redirect", f"[{attempt}] try GET {try_url[:80]}...")
                        r = request_with_retry(stripe, "get", try_url, allow_redirects=True, timeout=8, _retries=0)
                        final = r.url or ""
                        add_ui_log(ui_logs, "redirect", f"[{attempt}] landed: {final[:100]}")
                        history_candidates: list[Any] = [final]
                        for item in getattr(r, "history", []) or []:
                            history_candidates.append(getattr(item, "url", ""))
                            history_candidates.append(dict(getattr(item, "headers", {}) or {}))
                        try:
                            history_candidates.append(r.text[:20000])
                        except Exception:
                            pass
                        provider_candidate = best_provider_candidate_url(history_candidates, preferred_hosts=("paypal.com",))
                        if provider_candidate and is_paypal_billing_agreement_url(provider_candidate):
                            redirect_url = provider_candidate
                            break
                    except Exception as exc:
                        add_ui_log(ui_logs, "redirect", f"[{attempt}] fallback GET failed: {str(exc)[:100]}")

        if not redirect_url:
            hosted_long_url = to_openai_pay_url(hosted_url)
            if hosted_long_url and link_type != "paypal":
                provider_error = "provider redirect not found; returned hosted fallback"
                add_ui_log(ui_logs, "fallback", f"[{attempt}] {provider_error}")
                return LongLinkResponse(
                    ok=True, cs_id=checkout["cs_id"], processor_entity=checkout["processor_entity"],
                    billing_country=checkout["billing_country"], currency=checkout["currency"],
                    payment_locale=locale_parts(req.payment_locale)[0], link_type=link_type,
                    payment_method_type=link_type, payment_method_id=pm_id,
                    stripe_redirect_url="", provider_redirect_url="",
                    fallback=True, provider_error=provider_error, proxy_used=jp_proxy,
                    proxy_attempt=attempt, proxy_total=TOTAL_MAX,
                    stripe_hosted_url=hosted_url,
                    hosted_long_url=hosted_long_url,
                    long_url=hosted_long_url,
                )
            add_ui_log(ui_logs, "checkout", f"[{attempt}] redirect not found, recreate checkout")
            try:
                chatgpt, checkout, jp_proxy, us_proxy = _safe_recreate_checkout(
                    req, use_auto_proxy, ui_logs, attempt)
            except HTTPException:
                raise
            continue

        # 成功
        add_ui_log(ui_logs, "success", f"[{attempt}] redirect={redirect_url[:120]}")
        preferred_hosts = ("paypal.com",) if link_type == "paypal" else ()
        provider_url = resolve_external_redirect(stripe, redirect_url, preferred_hosts=preferred_hosts, req=req)
        add_ui_log(ui_logs, "success", f"[{attempt}] provider_url={provider_url[:120]}")
        hosted_long_url = to_openai_pay_url(hosted_url)
        if link_type == "paypal" and not is_paypal_billing_agreement_url(provider_url):
            add_ui_log(ui_logs, "checkout", f"[{attempt}] paypal BA link not reached, recreate checkout")
            try:
                chatgpt, checkout, jp_proxy, us_proxy = _safe_recreate_checkout(
                    req, use_auto_proxy, ui_logs, attempt)
            except HTTPException:
                raise
            continue
        return LongLinkResponse(
            ok=True, cs_id=checkout["cs_id"], processor_entity=checkout["processor_entity"],
            billing_country=checkout["billing_country"], currency=checkout["currency"],
            payment_locale=locale_parts(req.payment_locale)[0], link_type=link_type,
            payment_method_type=link_type, payment_method_id=pm_id,
            stripe_redirect_url=redirect_url, provider_redirect_url=provider_url,
            fallback=False, provider_error="", proxy_used=jp_proxy,
            proxy_attempt=attempt, proxy_total=TOTAL_MAX,
            stripe_hosted_url=hosted_url,
            hosted_long_url=hosted_long_url,
            long_url=final_long_url(link_type, {"provider_redirect_url": provider_url}, hosted_long_url),
        )

    raise HTTPException(status_code=504, detail=f"all {TOTAL_MAX} rounds exhausted")


def _recreate_checkout(
    req: LongLinkRequest, use_auto_proxy: bool, ui_logs: list[str], attempt: int
) -> tuple[Any, dict[str, Any], str, str]:
    """重建 checkout，代理失败自动换 IP 重试，最多 3 次"""
    manual_jp_proxy = checkout_stage_proxy(req)
    checkout_dynamic_api = checkout_stage_dynamic_api(req)
    for retry in range(3):
        jp_proxy = manual_jp_proxy if manual_jp_proxy else _refresh_proxy("JP", ui_logs, dynamic_api=checkout_dynamic_api)
        if not jp_proxy:
            add_ui_log(ui_logs, "proxy", f"[{attempt}] JP proxy fetch FAIL, retry {retry+1}/3")
            continue
        try:
            req_jp = req.model_copy(update={"proxy": jp_proxy})
            chatgpt = build_chatgpt_session(req_jp)
            checkout = create_checkout(req, chatgpt)
            provider_dynamic_api = provider_stage_dynamic_api(req)
            us_proxy = provider_stage_proxy(req)
            if not us_proxy and provider_dynamic_api:
                us_proxy = fetch_dynamic_proxy(provider_dynamic_api, timeout=8, attempts=1)
            add_ui_log(ui_logs, "checkout", f"[{attempt}] new cs_id={checkout['cs_id']}")
            return chatgpt, checkout, jp_proxy, us_proxy
        except Exception as exc:
            if isinstance(exc, HTTPException) and exc.status_code == 401:
                raise
            add_ui_log(ui_logs, "checkout", f"[{attempt}] recreate checkout FAIL: {str(exc)[:120]}, retry {retry+1}/3")
    raise HTTPException(status_code=502, detail="recreate checkout failed after 3 proxy retries")


def _safe_recreate_checkout(
    req: LongLinkRequest,
    use_auto_proxy: bool,
    ui_logs: list[str],
    attempt: int,
    label: str = "",
) -> tuple[Any, dict[str, Any], str, str]:
    """安全重建 checkout：代理失败自动换 IP，最多 3 次"""
    prefix = f"[{attempt}] " if attempt else ""
    last_err = ""
    manual_jp_proxy = checkout_stage_proxy(req)
    checkout_dynamic_api = checkout_stage_dynamic_api(req)
    for retry in range(3):
        jp_proxy = manual_jp_proxy if manual_jp_proxy else _refresh_proxy("JP", ui_logs, dynamic_api=checkout_dynamic_api)
        if not jp_proxy:
            add_ui_log(ui_logs, "proxy", f"{prefix}JP proxy fetch FAIL (retry {retry+1}/3)")
            last_err = "JP proxy fetch returned empty"
            continue
        jp_proxy = ensure_proxy_ready(
            "JP",
            jp_proxy,
            ui_logs,
            target="chatgpt.com:443",
            dynamic_api=checkout_dynamic_api,
        )
        if not jp_proxy:
            last_err = "JP proxy preflight failed"
            continue
        try:
            req_jp = req.model_copy(update={"proxy": jp_proxy})
            chatgpt = build_chatgpt_session(req_jp)
            checkout = create_checkout(req, chatgpt)
            provider_dynamic_api = provider_stage_dynamic_api(req)
            us_proxy = provider_stage_proxy(req)
            if not us_proxy and provider_dynamic_api:
                us_proxy = fetch_dynamic_proxy(provider_dynamic_api, timeout=8, attempts=1)
            us_proxy = ensure_proxy_ready("US", us_proxy, ui_logs, target="api.stripe.com:443", dynamic_api=provider_dynamic_api)
            tag = f" {label}" if label else ""
            add_ui_log(ui_logs, "checkout", f"{prefix}new cs_id={checkout['cs_id']}{tag}")
            return chatgpt, checkout, jp_proxy, us_proxy
        except Exception as exc:
            if isinstance(exc, HTTPException) and exc.status_code == 401:
                raise
            last_err = str(exc)[:200]
            if is_session_expired_text(last_err):
                raise HTTPException(
                    status_code=401,
                    detail="session/access token 已过期或不可解析，请换一个新的 session/token 后再试",
                )
            add_ui_log(ui_logs, "checkout", f"{prefix}checkout FAIL: {last_err} (retry {retry+1}/3)")
    raise HTTPException(status_code=502, detail=f"recreate checkout failed after 3 retries: {last_err}")


def _refresh_proxy(region: str, ui_logs: list[str], label: str = "", dynamic_api: str = "") -> str:
    """按地区刷新代理：JP/US 优先隧道，fallback 动态 API"""
    tag = label or region
    try:
        if dynamic_api:
            new_p = fetch_dynamic_proxy(dynamic_api, timeout=8, attempts=1)
        else:
            new_p = _jp_proxy(timeout=8, attempts=1) if region.upper() == "JP" else _us_proxy(timeout=8, attempts=1)
        add_ui_log(ui_logs, "proxy", f"new {tag} proxy={mask_proxy(new_p)}")
        return new_p
    except Exception as exc:
        add_ui_log(ui_logs, "proxy", f"fetch {tag} proxy FAIL: {exc}")
        return ""
