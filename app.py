from __future__ import annotations

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
import random
import re
import socket
import time
import uuid
import base64
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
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
PROXY_PROBE_TIMEOUT = 3
DEFAULT_TRANSPORT_RETRIES = 2
DEFAULT_FLOW_RETRIES = 2
DEFAULT_DYNAMIC_PROXY_RETRIES = 10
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
    "http://dsgytrca-region-JP-sid--t-5:@us2.cliproxy.io:3010",
).strip()
PROVIDER_STAGE_PROXY = os.getenv("OPENAI_PAY_PROVIDER_PROXY", "").strip()
GOPAY_PROVIDER_STAGE_PROXY = os.getenv(
    "OPENAI_PAY_GOPAY_PROVIDER_PROXY",
    "http://dsgytrca-region-ID-sid--t-5:udhhdhdhsjadsa@us2.cliproxy.io:3010",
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
    dynamic_proxy_api: str = ""
    dynamic_proxy_retries: int = DEFAULT_DYNAMIC_PROXY_RETRIES
    fast_fail: bool = False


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
    long_url: str


class ProxyCheckRequest(BaseModel):
    proxy: str = ""
    dynamic_proxy_api: str = ""


class ProxyCheckResponse(BaseModel):
    ok: bool
    source: str = ""
    phase: str = ""
    proxy_used: str = ""
    ip: str = ""
    chatgpt_status: int = 0
    error: str = ""


class ProxyPoolResponse(BaseModel):
    ok: bool
    pool: list[dict[str, Any]]


PROXY_POOL: list[dict[str, Any]] = []


def new_session() -> Any:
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


def fetch_dynamic_proxy(api_url: str, fallback_proxy: str = "", timeout: int = 10, attempts: int = 2) -> str:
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


def http_proxy_connect_preflight(proxy: str, target: str = "chatgpt.com:443", timeout: float = 5) -> tuple[bool, str]:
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


def normalize_proxy_urls(proxy: str) -> list[str]:
    value = str(proxy or "").strip()
    if not value:
        return []
    if "://" in value:
        return [value]
    return [f"socks5h://{value}"]


def set_proxy_url(session: Any, proxy: str) -> None:
    proxy = str(proxy or "").strip()
    if proxy:
        session.proxies = {"http": proxy, "https": proxy}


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


def add_ui_log(logs: list[str], stage: str, message: str) -> None:
    logs.append(f"{time.strftime('%H:%M:%S')} [{stage}] {message}")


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


def provider_stage_proxy(req: LongLinkRequest) -> str:
    explicit = str(req.proxy or "").strip()
    if explicit:
        return explicit
    if normalize_link_type(req.link_type) == "gopay":
        return GOPAY_PROVIDER_STAGE_PROXY or proxy_for_region(DEFAULT_PROXY, "ID")
    if PROVIDER_STAGE_PROXY:
        return PROVIDER_STAGE_PROXY
    return proxy_for_region(DEFAULT_PROXY, "US")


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


def effective_country(req: LongLinkRequest) -> str:
    link_type = normalize_link_type(req.link_type)
    if link_type == "paypal":
        return "US"
    if link_type == "gopay":
        return "ID"
    return normalize_country(req.billing_country)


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


def normalize_access_token(raw: str) -> str:
    token = str(raw or "").strip()
    if not token:
        return ""
    if token.startswith("{") or token.startswith("["):
        try:
            return find_token(json.loads(token)) or token
        except json.JSONDecodeError:
            return token
    return token


def parse_batch_tokens(raw: str) -> list[str]:
    text = str(raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                tokens: list[str] = []
                for item in data:
                    token = normalize_access_token(
                        json.dumps(item, ensure_ascii=False) if isinstance(item, (dict, list)) else str(item)
                    )
                    if token and not token.startswith("{"):
                        tokens.append(token)
                return list(dict.fromkeys(tokens))
        except (json.JSONDecodeError, TypeError):
            pass
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) > 1:
        return list(dict.fromkeys(lines))
    token = normalize_access_token(text)
    return [token] if token else []


def extract_email_from_token(token: str) -> str:
    try:
        parts = token.split(".")
        if len(parts) < 2:
            return ""
        payload = parts[1]
        payload = payload.replace("-", "+").replace("_", "/")
        payload += "=" * ((4 - len(payload) % 4) % 4)
        data = json.loads(base64.b64decode(payload))
        profile = data.get("https://api.openai.com/profile", {})
        if isinstance(profile, dict):
            email = str(profile.get("email", "") or data.get("email", "") or "").strip()
            if email:
                return email
        return str(data.get("email", "") or "").strip()
    except Exception:
        return ""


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
    access_token = normalize_access_token(req.access_token)
    if not access_token:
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


def final_long_url(link_type: str, provider: dict[str, str], hosted_long_url: str) -> str:
    normalized = normalize_link_type(link_type)
    provider_url = str(provider.get("provider_redirect_url") or "").strip()
    if normalized == "paypal" and url_matches_host(provider_url, ("paypal.com",)):
        return provider_url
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


def billing_for_link_type(link_type: str) -> dict[str, str]:
    normalized = normalize_link_type(link_type)
    if normalized == "paypal":
        first_name, last_name = random.choice(JAPAN_BILLING_NAMES)
        line1, city, state, postal_code = random.choice(JAPAN_BILLING_STREETS)
        suffix = random.randint(1000, 9999)
        return {
            "name": f"{first_name} {last_name}",
            "email": f"{first_name.lower()}.{last_name.lower()}{suffix}@example.com",
            "country": "JP",
            "line1": line1,
            "city": city,
            "state": state,
            "postal_code": postal_code,
        }
    if normalized == "gopay":
        first_name, last_name = random.choice(INDONESIA_BILLING_NAMES)
        line1, city, state, postal_code = random.choice(INDONESIA_BILLING_STREETS)
        suffix = random.randint(1000, 9999)
        return {
            "name": f"{first_name} {last_name}",
            "email": f"{first_name.lower()}.{last_name.lower()}{suffix}@example.com",
            "country": "ID",
            "line1": line1,
            "city": city,
            "state": state,
            "postal_code": postal_code,
        }
    first_name, last_name = random.choice(US_BILLING_NAMES)
    line1, city, state, postal_code = random.choice(US_BILLING_STREETS)
    suffix = random.randint(1000, 9999)
    return {
        "name": f"{first_name} {last_name}",
        "email": f"{first_name.lower()}.{last_name.lower()}{suffix}@example.com",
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
    return ""


def stripe_payment_page_redirect_url(stripe: Any, cs_id: str, stripe_pk: str, req: LongLinkRequest, timeout_seconds: float = 30) -> str:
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
            last_err = f"keys=[{','.join(sorted(payload.keys())[:8])}]"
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
        raise HTTPException(status_code=response.status_code, detail=f"chatgpt approve failed: {response.text[:500]}")
    try:
        result = (response.json() or {}).get("result")
    except Exception:
        result = ""
    if result != "approved":
        raise HTTPException(status_code=502, detail=f"chatgpt approve unexpected result: {result!r}")


def redirect_url_after_confirm(
    chatgpt: Any,
    stripe: Any,
    confirm_payload: dict[str, Any],
    cs_id: str,
    stripe_pk: str,
    checkout: dict[str, Any],
    req: LongLinkRequest,
) -> str:
    redirect_url = extract_redirect_to_url(confirm_payload)
    if redirect_url:
        return redirect_url
    # 不管 submission_attempt 状态，先 approve 触发 redirect
    try:
        chatgpt_approve(chatgpt, cs_id, checkout, req)
    except Exception:
        pass
    return stripe_payment_page_redirect_url(stripe, cs_id, stripe_pk, req, timeout_seconds=10)


def resolve_external_redirect(
    stripe: Any,
    redirect_url: str,
    preferred_hosts: tuple[str, ...] = (),
    max_hops: int = 5,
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
    request_id: str = "",
    ui_logs: list[str] | None = None,
    attempt_label: str = "",
) -> dict[str, str]:
    logs = ui_logs if ui_logs is not None else []
    prefix = f"[{attempt_label}] " if attempt_label else ""
    link_type = normalize_link_type(req.link_type)
    stripe_pk = req.stripe_publishable_key.strip() or DEFAULT_STRIPE_PK
    stripe = build_stripe_session(req, proxy_override=provider_proxy)
    ctx = stripe_context(checkout["cs_id"], init_payload, req)
    billing = billing_for_link_type(link_type)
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
    add_ui_log(logs, "provider.confirm", f"{prefix}confirm ok：keys={','.join(sorted(confirm_payload.keys())[:8])}")
    log_event(request_id, "provider.confirm", "ok", keys=sorted(confirm_payload.keys())[:12])
    add_ui_log(logs, "provider.redirect", f"{prefix}解析 provider redirect")
    log_event(request_id, "provider.redirect", "start")
    stripe_redirect_url = redirect_url_after_confirm(
        chatgpt,
        stripe,
        confirm_payload,
        checkout["cs_id"],
        stripe_pk,
        checkout,
        req,
    )
    add_ui_log(logs, "provider.redirect", f"{prefix}Stripe redirect：{stripe_redirect_url[:120]}")
    preferred_hosts = ("paypal.com",) if link_type == "paypal" else ()
    provider_url = resolve_external_redirect(stripe, stripe_redirect_url, preferred_hosts=preferred_hosts, req=req)
    if link_type == "paypal" and not url_matches_host(provider_url, preferred_hosts):
        raise HTTPException(status_code=502, detail=f"paypal redirect not reached: {provider_url or stripe_redirect_url}")
    add_ui_log(logs, "provider.redirect", f"{prefix}Provider redirect ok：{provider_url[:120]}")
    log_event(request_id, "provider.redirect", "ok", provider_url=provider_url[:200])
    return {
        "payment_method_id": pm_id,
        "stripe_redirect_url": stripe_redirect_url,
        "provider_redirect_url": provider_url,
        "long_url": provider_url,
    }


app = FastAPI(title="OpenAI Pay Long Link")
app.mount("/public", StaticFiles(directory=PUBLIC_DIR), name="public")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(PUBLIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/api/proxy-pool", response_model=ProxyPoolResponse)
def proxy_pool() -> ProxyPoolResponse:
    return ProxyPoolResponse(ok=True, pool=list(reversed(PROXY_POOL[-30:])))


def _probe_one(proxy: str) -> dict[str, Any]:
    try:
        session = new_session()
        set_proxy_url(session, proxy)
        ip_response = session.get("https://api.ipify.org?format=json", timeout=8)
        ip_response.raise_for_status()
        ip_payload = ip_response.json() or {}
        return {"ok": True, "proxy": proxy, "ip": str(ip_payload.get("ip") or "")}
    except Exception as exc:
        return {"ok": False, "proxy": proxy, "ip": "", "error": str(exc)}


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


@app.post("/api/proxy-check", response_model=ProxyCheckResponse)
def check_proxy(req: ProxyCheckRequest) -> ProxyCheckResponse:
    dynamic_api = str(req.dynamic_proxy_api or "").strip()
    proxy_input = str(req.proxy or "").strip()
    if not dynamic_api and looks_like_dynamic_proxy_api(proxy_input):
        dynamic_api = proxy_input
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
def generate_long_link(req: LongLinkRequest) -> LongLinkResponse:
    request_id = uuid.uuid4().hex[:10]
    dynamic_api = str(req.dynamic_proxy_api or "").strip()
    proxy_input = str(req.proxy or "").strip()
    if not dynamic_api and looks_like_dynamic_proxy_api(proxy_input):
        dynamic_api = proxy_input
        req = req.model_copy(update={"proxy": ""})
    retry_limit = max(1, min(DEFAULT_DYNAMIC_PROXY_RETRIES, int(req.dynamic_proxy_retries or DEFAULT_DYNAMIC_PROXY_RETRIES)))
    candidates = [""] * retry_limit if dynamic_api else proxy_candidates(req.proxy)

    all_tokens = parse_batch_tokens(req.access_token)
    if not all_tokens:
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
        return JSONResponse(
            status_code=502,
            content={
                "detail": f"all {len(session_pool)} sessions failed after {retries_per_worker} retries each",
                "logs": ui_logs,
            },
        )
    else:
        add_ui_log(ui_logs, "start", f"开始生成，{'动态网络重试' if dynamic_api else '代理候选'} {len(candidates)} 次")

    for index, candidate in enumerate(candidates, start=1):
        proxy = candidate
        if dynamic_api:
            try:
                add_ui_log(ui_logs, "proxy.api", f"提取动态代理 {index}/{len(candidates)}")
                proxy = fetch_dynamic_proxy(dynamic_api)
                if proxy.startswith(("socks5h://", "socks5://", "socks4://")):
                    pass  # SOCKS 代理无需 HTTP CONNECT 预检
                else:
                    preflight_ok, preflight_detail = http_proxy_connect_preflight(proxy)
                    if not preflight_ok:
                        error_text = f"代理 CONNECT 预检失败：{preflight_detail}"
                        add_ui_log(ui_logs, "proxy.preflight", error_text)
                        record_proxy_pool(proxy, "preflight_failed", error=error_text, attempt=f"{index}/{len(candidates)}")
                        errors.append(error_text)
                        continue
                    add_ui_log(ui_logs, "proxy.preflight", f"CONNECT 预检 ok：{preflight_detail}")
                proxy_ip, proxy_ip_error = probe_proxy_ip(proxy)
                if proxy_ip and proxy_ip in seen_proxy_ips:
                    # 重新调 API 拿新代理，不加端口猜测
                    new_proxy = ""
                    new_ip = ""
                    for retry in range(8):
                        try:
                            fresh = fetch_dynamic_proxy(dynamic_api, timeout=8, attempts=1)
                            fresh_ip, fresh_err = probe_proxy_ip(fresh)
                            if fresh_ip and fresh_ip not in seen_proxy_ips:
                                new_proxy = fresh
                                new_ip = fresh_ip
                                break
                        except Exception:
                            continue
                    if new_proxy and new_ip:
                        proxy = new_proxy
                        proxy_ip = new_ip
                        proxy_ip_error = ""
                        add_ui_log(ui_logs, "proxy.ip", f"重新提取代理，新 IP：{proxy_ip}")
                    else:
                        errors.append(f"出口 IP 未变化：{proxy_ip}（已重新提取 8 次）")
                        continue
                if proxy_ip:
                    seen_proxy_ips.add(proxy_ip)
                record_proxy_pool(proxy, "picked", proxy_ip, error=proxy_ip_error, attempt=f"{index}/{len(candidates)}")
                add_ui_log(
                    ui_logs,
                    "proxy.ip",
                    f"第 {index}/{len(candidates)} 次代理：{mask_proxy(proxy)}"
                    + (f"，出口 IP：{proxy_ip}" if proxy_ip else f"，出口 IP 检测失败：{proxy_ip_error}"),
                )
                log_event(request_id, "proxy.ip", "probed", index=index, proxy=mask_proxy(proxy), ip=proxy_ip)
            except Exception as exc:
                error_text = f"dynamic proxy API failed: {exc}"
                errors.append(error_text)
                add_ui_log(ui_logs, "error", error_text)
                record_proxy_pool("", "api_error", error=error_text, attempt=f"{index}/{len(candidates)}")
                continue
        attempt_req = req.model_copy(update={"proxy": proxy, "fast_fail": bool(dynamic_api)})

        # --- pick session for this proxy attempt ---
        current_session: Any = None
        if dynamic_api:
            if shared_session is None:
                shared_session = build_chatgpt_session(req)
            set_proxy_url(shared_session, proxy)
            current_session = shared_session
        attempted_count = index
        record_proxy_pool(proxy, "in_use", attempt=f"{index}/{len(candidates)}")
        add_ui_log(ui_logs, "proxy", f"尝试 {index}/{len(candidates)}：{mask_proxy(proxy)}")
        log_event(request_id, "proxy", "attempt", index=index, total=len(candidates), proxy=mask_proxy(proxy))
        flow_attempts = 1 if dynamic_api else DEFAULT_FLOW_RETRIES + 1
        for flow_try in range(1, flow_attempts + 1):
            if flow_try > 1:
                add_ui_log(ui_logs, "retry", f"重建会话重试 {flow_try}/{flow_attempts}")
                log_event(request_id, "retry", "rebuild sessions", flow_try=flow_try)
            try:
                result = generate_long_link_once(attempt_req, proxy, index, len(candidates), request_id, ui_logs, chatgpt_session=current_session)
                if result.fallback:
                    add_ui_log(ui_logs, "done", "生成状态：已回退 hosted，继续尝试下一个代理")
                    record_proxy_pool(proxy, "fallback", error=result.provider_error, attempt=f"{index}/{len(candidates)}")
                    log_event(request_id, "fallback", "continue next proxy", error=result.provider_error)
                    shared_session = None
                    break
                else:
                    add_ui_log(ui_logs, "done", "生成状态 OK")
                    record_proxy_pool(proxy, "success", attempt=f"{index}/{len(candidates)}")
                    result.session_index = 1
                    result.session_count = 1
                    result.logs = ui_logs
                    return result
            except HTTPException as exc:
                last_status = exc.status_code
                error_text = str(exc.detail)
                errors.append(f"{index}/{len(candidates)} {mask_proxy(proxy)}: {error_text}")
                add_ui_log(ui_logs, "error", error_text)
                record_proxy_pool(proxy, "failed", error=error_text, attempt=f"{index}/{len(candidates)}")
                log_event(request_id, "error", "attempt failed", status=exc.status_code, error=error_text)
                if "<html" in error_text.lower():
                    add_ui_log(ui_logs, "cf", "检测到 Cloudflare 拦截，等待后切换代理")
                    shared_session = None
                    time.sleep(random.uniform(2, 4))
                if exc.status_code in {400, 401, 409}:
                    raise
                if is_transient_transport_text(error_text):
                    if flow_try < flow_attempts:
                        continue
                break
            except Exception as exc:
                last_status = 502
                error_text = str(exc)
                errors.append(f"{index}/{len(candidates)} {mask_proxy(proxy)}: {error_text}")
                add_ui_log(ui_logs, "error", error_text)
                record_proxy_pool(proxy, "failed", error=error_text, attempt=f"{index}/{len(candidates)}")
                log_event(request_id, "error", "attempt failed", error=error_text)
                if is_transient_transport_error(exc):
                    if flow_try < flow_attempts:
                        continue
                break
    return JSONResponse(
        status_code=last_status,
        content={
            "detail": f"all proxies failed ({attempted_count or len(errors)} tried): " + " | ".join(errors),
            "logs": ui_logs
            + [
                (
                    f"{time.strftime('%H:%M:%S')} [fallback] 已停止：未生成可用长链；"
                    "如果日志没有出现 Stripe init ok，则 checkout/网络阶段失败，无法回退 hosted"
                )
            ],
        },
    )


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
    attempt_label = f"{proxy_attempt}/{proxy_total}"
    if chatgpt_session is not None:
        chatgpt = chatgpt_session
    else:
        add_ui_log(ui_logs, "session", f"[{attempt_label}] 创建 ChatGPT 会话")
        chatgpt = build_chatgpt_session(req)
    add_ui_log(ui_logs, "checkout", f"[{attempt_label}] 请求 OpenAI checkout")
    log_event(request_id, "checkout", "start", proxy=mask_proxy(proxy_used), link_type=link_type)
    checkout = create_checkout(req, chatgpt)
    add_ui_log(ui_logs, "checkout", f"[{attempt_label}] checkout ok：{checkout['cs_id']}")
    log_event(request_id, "checkout", "ok", cs_id=checkout["cs_id"])
    post_checkout_proxy = ""
    if link_type in {"paypal", "gopay"}:
        post_checkout_proxy = provider_stage_proxy(req)
        apply_provider_proxy(chatgpt, post_checkout_proxy)
        add_ui_log(ui_logs, "proxy", f"[{attempt_label}] provider 阶段代理：{mask_proxy(post_checkout_proxy)}")
    add_ui_log(ui_logs, "stripe_init", f"[{attempt_label}] 请求 Stripe init")
    log_event(request_id, "stripe_init", "start", proxy=mask_proxy(post_checkout_proxy or proxy_used))
    init_payload = stripe_init(checkout["cs_id"], req, proxy_override=post_checkout_proxy)
    stripe_hosted_url = str(init_payload.get("stripe_hosted_url") or "").strip()
    if not stripe_hosted_url:
        raise HTTPException(
            status_code=502,
            detail=f"stripe init response missing stripe_hosted_url, keys={sorted(init_payload.keys())}",
        )
    hosted_long_url = to_openai_pay_url(stripe_hosted_url)
    add_ui_log(ui_logs, "stripe_init", f"[{attempt_label}] Stripe init ok")
    provider = {
        "payment_method_id": "",
        "stripe_redirect_url": "",
        "provider_redirect_url": "",
        "long_url": hosted_long_url,
    }
    fallback = False
    provider_error = ""
    if link_type in {"paypal", "gopay"}:
        try:
            add_ui_log(ui_logs, "provider", f"[{attempt_label}] 开始提取 {link_type} redirect")
            log_event(request_id, "provider", "start", link_type=link_type)
            provider = create_provider_link(
                chatgpt,
                checkout,
                init_payload,
                stripe_hosted_url,
                req,
                provider_proxy=post_checkout_proxy,
                request_id=request_id,
                ui_logs=ui_logs,
                attempt_label=attempt_label,
            )
            add_ui_log(ui_logs, "provider", f"[{attempt_label}] provider redirect ok")
        except HTTPException as exc:
            fallback = True
            provider_error = str(exc.detail)
        except Exception as exc:
            if is_transient_transport_error(exc):
                raise
            fallback = True
            provider_error = str(exc)
        if fallback:
            add_ui_log(ui_logs, "fallback", f"[{attempt_label}] 已回退 hosted：{provider_error or 'provider redirect extraction failed'}")

    return LongLinkResponse(
        ok=True,
        cs_id=checkout["cs_id"],
        processor_entity=checkout["processor_entity"],
        billing_country=checkout["billing_country"],
        currency=checkout["currency"],
        payment_locale=locale_parts(req.payment_locale)[0],
        link_type=link_type,
        payment_method_type=link_type if link_type in {"paypal", "gopay"} else "",
        payment_method_id=provider["payment_method_id"],
        stripe_redirect_url=provider["stripe_redirect_url"],
        provider_redirect_url=provider["provider_redirect_url"],
        fallback=fallback,
        provider_error=provider_error,
        proxy_used=proxy_used,
        proxy_attempt=proxy_attempt,
        proxy_total=proxy_total,
        stripe_hosted_url=stripe_hosted_url,
        long_url=final_long_url(link_type, provider, hosted_long_url),
    )
