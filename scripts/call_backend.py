"""Private, same-origin API for owner-authorized Vyapaar outbound calls.

All provider and Manus credentials are read at runtime from environment variables.
This module intentionally keeps request/status state in memory for this demo.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

BOLNA_URL = "https://api.bolna.ai"
AGENTS = (
    ("collections", "Meera Collections", "BOLNA_AGENT_ID_COLLECTIONS"),
    ("ledger", "Priya Ledger", "BOLNA_AGENT_ID_LEDGER"),
    ("supplier", "Aarav Supplier", "BOLNA_AGENT_ID_SUPPLIER"),
)
AGENT_BY_KEY = {key: (name, env_key) for key, name, env_key in AGENTS}
PHONE_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")
REQUEST_ID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")
TERMINAL = {"completed", "no-answer", "busy", "failed", "canceled", "stopped", "error", "balance-low"}
KNOWN_STATUSES = TERMINAL | {"queued", "initiated", "ringing", "in-progress", "call-disconnected"}
MAX_BODY = 16 * 1024
IDENTITY_CACHE_TTL = 300
STATUS_CACHE_TTL = 5
MAX_IDENTITY_CACHE = 256
MAX_CALL_RECORDS = 8192
MAX_STATUS_CACHE = 2048
MAX_OAUTH_NONCES = 4096

class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message

class AuthFailure(Exception):
    pass

class ProviderFailure(Exception):
    def __init__(self, message: str, uncertain: bool = True):
        super().__init__(message)
        self.uncertain = uncertain

@dataclass(frozen=True)
class Identity:
    open_id: str
    email: str
    name: str

@dataclass
class CallRecord:
    owner: str
    execution_id: str
    created: float
    cached_at: float = 0.0
    status: str = "queued"
    duration: float | int | None = None

_lock = threading.RLock()
_identity_cache: dict[str, tuple[float, Identity]] = {}
_idempotency: dict[tuple[str, str], dict[str, Any]] = {}
_call_records: dict[str, CallRecord] = {}
_status_cache_order: deque[str] = deque()
_rate_windows: dict[str, deque[float]] = defaultdict(deque)
_recipient_cooldowns: dict[tuple[str, str, str], float] = {}
_agent_provider_cache: dict[str, tuple[float, str, bool]] = {}
_oauth_consumed_nonces: dict[str, int] = {}


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64u(value: str) -> bytes:
    if not isinstance(value, str) or len(value) > 16384 or not re.fullmatch(r"[A-Za-z0-9_-]*", value):
        raise ValueError("invalid base64url")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _json_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _decode_json(data: bytes) -> Any:
    return json.loads(data.decode("utf-8"), object_pairs_hook=_json_no_duplicates,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("invalid constant")))


def _jwt_secret() -> bytes:
    value = os.environ.get("MANUS_JWT_SECRET")
    if not value:
        raise AuthFailure("Authentication is unavailable")
    return value.encode("utf-8")


def _verify_session_jwt(token: str, now: int | None = None) -> dict[str, Any]:
    if not isinstance(token, str) or len(token) > 8192:
        raise AuthFailure("Invalid session")
    parts = token.split(".")
    if len(parts) != 3:
        raise AuthFailure("Invalid session")
    try:
        header = _decode_json(_unb64u(parts[0]))
        claims = _decode_json(_unb64u(parts[1]))
        signature = _unb64u(parts[2])
        if not isinstance(header, dict) or header.get("alg") != "HS256":
            raise ValueError("unsupported token")
        expected = hmac.new(_jwt_secret(), (parts[0] + "." + parts[1]).encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        current = int(time.time()) if now is None else now
        if not isinstance(claims, dict) or isinstance(claims.get("exp"), bool) or not isinstance(claims.get("exp"), int) or claims["exp"] <= current:
            raise ValueError("expired token")
        project_id = os.environ.get("MANUS_PROJECT_ID")
        if not project_id or claims.get("appId") != project_id:
            raise ValueError("wrong app")
        if not isinstance(claims.get("openId"), str) or not claims["openId"] or len(claims["openId"]) > 512:
            raise ValueError("missing subject")
        return claims
    except (ValueError, UnicodeError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise AuthFailure("Invalid session") from exc


def _sign_jwt(claims: dict[str, Any]) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    head = _b64u(json.dumps(header, separators=(",", ":"), sort_keys=True).encode())
    body = _b64u(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(_jwt_secret(), (head + "." + body).encode("ascii"), hashlib.sha256).digest()
    return head + "." + body + "." + _b64u(signature)


def _https_endpoint(base: str, path: str) -> str:
    parsed = urlsplit(base)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise AuthFailure("Authentication service is unavailable")
    return base.rstrip("/") + path


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")
    request_headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, data=data, headers=request_headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            status = response.status
            raw = response.read(1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        # Never include provider/API error bodies or URLs in an outward error.
        raise ProviderFailure("Upstream request was rejected", uncertain=exc.code >= 500) from None
    except Exception as exc:
        raise ProviderFailure("Upstream request outcome is unknown", uncertain=True) from None
    if status < 200 or status >= 300 or len(raw) > 1024 * 1024:
        raise ProviderFailure("Upstream response was not usable", uncertain=True)
    try:
        value = _decode_json(raw)
    except Exception:
        raise ProviderFailure("Upstream response was not usable", uncertain=True) from None
    if not isinstance(value, dict):
        raise ProviderFailure("Upstream response was not usable", uncertain=True)
    return value


def _get_json(url: str, api_key: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + api_key, "Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            status = response.status
            raw = response.read(1024 * 1024 + 1)
    except Exception:
        raise ProviderFailure("Status is temporarily unavailable", uncertain=True) from None
    if status < 200 or status >= 300 or len(raw) > 1024 * 1024:
        raise ProviderFailure("Status is temporarily unavailable", uncertain=True)
    try:
        value = _decode_json(raw)
    except Exception:
        raise ProviderFailure("Status is temporarily unavailable", uncertain=True) from None
    if not isinstance(value, dict):
        raise ProviderFailure("Status is temporarily unavailable", uncertain=True)
    return value


def _get_user_info(token: str, claims: dict[str, Any]) -> Identity:
    cache_key = hashlib.sha256(token.encode()).hexdigest()
    now = time.monotonic()
    with _lock:
        cached = _identity_cache.get(cache_key)
        if cached and cached[0] > now:
            return cached[1]
        if cached:
            _identity_cache.pop(cache_key, None)
    base = os.environ.get("MANUS_OAUTH_API_URL", "")
    project_id = os.environ.get("MANUS_PROJECT_ID", "")
    if not base or not project_id:
        raise AuthFailure("Identity service is unavailable")
    try:
        value = _post_json(_https_endpoint(base, "/webdev.v1.WebDevAuthPublicService/GetUserInfoWithJwt"),
                           {"jwtToken": token, "projectId": project_id})
    except ProviderFailure as exc:
        raise AuthFailure("Identity could not be verified") from exc
    # The platform contract returns openId, email and name at the top level.
    open_id, email, name = value.get("openId"), value.get("email"), value.get("name", "")
    if not isinstance(open_id, str) or not open_id or open_id != claims.get("openId"):
        raise AuthFailure("Identity could not be verified")
    if not isinstance(email, str) or not email:
        raise AuthFailure("Identity could not be verified")
    if not isinstance(name, str):
        name = ""
    identity = Identity(open_id=open_id, email=email, name=name[:200])
    with _lock:
        if len(_identity_cache) >= MAX_IDENTITY_CACHE:
            oldest = min(_identity_cache, key=lambda key: _identity_cache[key][0])
            _identity_cache.pop(oldest, None)
        _identity_cache[cache_key] = (now + IDENTITY_CACHE_TTL, identity)
    return identity


def _identity_from_cookie(token: str) -> Identity:
    claims = _verify_session_jwt(token)
    return _get_user_info(token, claims)


def _authorized(identity: Identity) -> bool:
    owner = os.environ.get("CALLS_OWNER_EMAIL", "")
    return bool(owner and identity.email.casefold() == owner.casefold())


def _agent_statuses() -> tuple[bool, list[dict[str, Any]]]:
    has_key = bool(os.environ.get("BOLNA_API_KEY"))
    agents: list[dict[str, Any]] = []
    for key, name, env_key in AGENTS:
        configured = has_key and bool(os.environ.get(env_key, "").strip())
        agents.append({"key": key, "name": name, "configured": configured})
    return any(item["configured"] for item in agents), agents


def session_info(cookie_token: str | None) -> dict[str, Any]:
    configured, agents = _agent_statuses()
    result: dict[str, Any] = {"authenticated": False, "authorized": False, "configured": configured, "agents": agents}
    if not cookie_token:
        result["message"] = "Sign in with the authorized account to enable calls."
        return result
    try:
        identity = _identity_from_cookie(cookie_token)
    except AuthFailure:
        result["message"] = "Sign in again to enable calls."
        return result
    result["authenticated"] = True
    result["authorized"] = _authorized(identity)
    if result["authorized"]:
        result["csrfToken"] = csrf_token(cookie_token)
    else:
        result["message"] = "This account is not authorized to place calls."
    return result


def csrf_token(session_token: str, now: int | None = None) -> str:
    current = int(time.time()) if now is None else now
    subject = hashlib.sha256(session_token.encode()).hexdigest()
    payload = _b64u(json.dumps({"sub": subject, "exp": current + 600}, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(_jwt_secret(), payload.encode("ascii"), hashlib.sha256).digest()
    return payload + "." + _b64u(signature)


def _check_csrf(session_token: str, supplied: str | None) -> None:
    try:
        if not isinstance(supplied, str) or len(supplied) > 2048:
            raise ValueError("missing token")
        payload_part, sig_part = supplied.split(".")
        expected = hmac.new(_jwt_secret(), payload_part.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_unb64u(sig_part), expected):
            raise ValueError("bad signature")
        payload = _decode_json(_unb64u(payload_part))
        expected_subject = hashlib.sha256(session_token.encode()).hexdigest()
        if not isinstance(payload, dict) or payload.get("sub") != expected_subject:
            raise ValueError("wrong session")
        if isinstance(payload.get("exp"), bool) or not isinstance(payload.get("exp"), int) or payload["exp"] <= int(time.time()):
            raise ValueError("expired csrf")
    except Exception:
        raise ApiError(403, "A valid session token is required.") from None


def _strict_body(body: bytes) -> dict[str, Any]:
    if len(body) > MAX_BODY:
        raise ApiError(413, "Request body is too large.")
    try:
        value = _decode_json(body)
    except Exception:
        raise ApiError(400, "Request body must be valid JSON.") from None
    if not isinstance(value, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    return value


def _clean_context(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    allowed = {"invoice", "name", "amount", "supplierId"}
    if not isinstance(value, dict) or set(value) - allowed:
        raise ApiError(400, "Call context contains unsupported fields.")
    clean: dict[str, Any] = {}
    for key, item in value.items():
        if key == "amount":
            if isinstance(item, bool) or not isinstance(item, (str, int, float)):
                raise ApiError(400, "Call context is invalid.")
            if isinstance(item, float) and not math.isfinite(item):
                raise ApiError(400, "Call context is invalid.")
            if isinstance(item, str) and (len(item) > 40 or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,4})?", item)):
                raise ApiError(400, "Call context is invalid.")
            clean[key] = item
            continue
        if not isinstance(item, str) or len(item) > 200 or any(ord(ch) < 32 for ch in item):
            raise ApiError(400, "Call context is invalid.")
        clean[key] = item
    return clean


def _validate_call_body(body: bytes) -> dict[str, Any]:
    value = _strict_body(body)
    allowed = {"agent", "recipientPhone", "fromPhone", "consent", "requestId", "context"}
    required = {"agent", "recipientPhone", "fromPhone", "consent", "requestId"}
    if set(value) - allowed or not required.issubset(value):
        raise ApiError(400, "Request contains unsupported or missing fields.")
    agent = value["agent"]
    recipient = value["recipientPhone"]
    caller = value["fromPhone"]
    request_id = value["requestId"]
    if not isinstance(agent, str) or agent not in AGENT_BY_KEY:
        raise ApiError(400, "Unknown calling agent.")
    if not isinstance(recipient, str) or not PHONE_RE.fullmatch(recipient):
        raise ApiError(400, "Recipient phone must use E.164 format.")
    if not isinstance(caller, str) or (caller and not PHONE_RE.fullmatch(caller)):
        raise ApiError(400, "Caller phone must use E.164 format.")
    if value["consent"] is not True:
        raise ApiError(400, "Explicit consent is required before calling.")
    if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
        raise ApiError(400, "A UUID requestId is required.")
    try:
        parsed_id = uuid.UUID(request_id)
        if parsed_id.version != 4 or str(parsed_id) != request_id.lower():
            raise ValueError("not canonical v4")
    except ValueError:
        raise ApiError(400, "A UUID v4 requestId is required.") from None
    context = _clean_context(value.get("context")) if "context" in value else None
    return {"agent": agent, "recipientPhone": recipient, "fromPhone": caller,
            "requestId": str(parsed_id), "context": context}


def _provider_call_payload(request_data: dict[str, Any]) -> dict[str, Any]:
    agent_key = request_data["agent"]
    _name, env_key = AGENT_BY_KEY[agent_key]
    agent_id = os.environ.get(env_key, "").strip()
    api_key = os.environ.get("BOLNA_API_KEY", "")
    if not api_key or not agent_id:
        raise ApiError(503, "This calling agent is not configured.")
    payload: dict[str, Any] = {"agent_id": agent_id, "recipient_phone_number": request_data["recipientPhone"]}
    if request_data["fromPhone"]:
        payload["from_phone_number"] = request_data["fromPhone"]
    if request_data["context"]:
        payload["user_data"] = request_data["context"]
    return payload


def _agent_requires_caller_number(agent_key: str) -> bool:
    """Read-only inspect Bolna task providers; fail closed on unknown config."""
    _name, env_key = AGENT_BY_KEY[agent_key]
    agent_id = os.environ.get(env_key, "").strip()
    api_key = os.environ.get("BOLNA_API_KEY", "")
    if not api_key or not agent_id:
        raise ApiError(503, "This calling agent is not configured.")
    fingerprint = hashlib.sha256(agent_id.encode()).hexdigest()
    now = time.monotonic()
    with _lock:
        cached = _agent_provider_cache.get(agent_key)
        if cached and cached[0] > now and cached[1] == fingerprint:
            return cached[2]
    try:
        url = BOLNA_URL + "/v2/agent/" + quote(agent_id, safe="")
        config = _get_json(url, api_key)
    except ProviderFailure:
        raise ApiError(503, "Calling agent configuration could not be verified.") from None
    tasks = config.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ApiError(503, "Calling agent configuration could not be verified.")
    requires_caller = False
    for task in tasks:
        tools = task.get("tools_config") if isinstance(task, dict) else None
        input_config = tools.get("input") if isinstance(tools, dict) else None
        output_config = tools.get("output") if isinstance(tools, dict) else None
        input_provider = input_config.get("provider") if isinstance(input_config, dict) else None
        output_provider = output_config.get("provider") if isinstance(output_config, dict) else None
        if not isinstance(input_provider, str) or not input_provider or not isinstance(output_provider, str) or not output_provider:
            raise ApiError(503, "Calling agent configuration could not be verified.")
        if input_provider.casefold() in {"trunk", "sip-trunk"} or output_provider.casefold() in {"trunk", "sip-trunk"}:
            requires_caller = True
    with _lock:
        # There are only three configured logical agents; evict expired entries if a key rotated.
        for key, entry in list(_agent_provider_cache.items()):
            if entry[0] <= now:
                _agent_provider_cache.pop(key, None)
        _agent_provider_cache[agent_key] = (now + 300, fingerprint, requires_caller)
    return requires_caller


def _request_fingerprint(data: dict[str, Any]) -> str:
    stable = {key: data[key] for key in ("agent", "recipientPhone", "fromPhone", "context")}
    packed = json.dumps(stable, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(packed).hexdigest()


def _cleanup_rate(owner: str, now: float) -> deque[float]:
    window = _rate_windows[owner]
    while window and window[0] <= now - 3600:
        window.popleft()
    return window


def _perform_provider_call(payload: dict[str, Any]) -> tuple[str, str]:
    api_key = os.environ.get("BOLNA_API_KEY", "")
    request = urllib.request.Request(
        BOLNA_URL + "/call", data=json.dumps(payload, separators=(",", ":"), allow_nan=False).encode(),
        headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status_code = response.status
            raw = response.read(256 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        # 4xx is a definite rejection; all transport/5xx failures are outcome-uncertain.
        raise ProviderFailure("Provider rejected the call request", uncertain=exc.code >= 500) from None
    except Exception:
        raise ProviderFailure("Call request outcome is unknown; do not retry automatically", uncertain=True) from None
    if status_code < 200 or status_code >= 300:
        raise ProviderFailure("Call request outcome is unknown; do not retry automatically", uncertain=True)
    if len(raw) > 256 * 1024:
        raise ProviderFailure("Call request outcome is unknown; do not retry automatically", uncertain=True)
    try:
        result = _decode_json(raw)
        execution_id = result.get("execution_id") if isinstance(result, dict) else None
        provider_status = result.get("status", "queued") if isinstance(result, dict) else "queued"
        parsed = uuid.UUID(execution_id) if isinstance(execution_id, str) else None
        if parsed is None or parsed.version not in (1, 3, 4, 5):
            raise ValueError("missing execution id")
        if not isinstance(provider_status, str) or provider_status not in KNOWN_STATUSES:
            provider_status = "queued"
        return str(parsed), provider_status
    except Exception:
        raise ProviderFailure("Call request outcome is unknown; do not retry automatically", uncertain=True) from None


def start_call(cookie_token: str | None, csrf_header: str | None, body: bytes) -> dict[str, Any]:
    if not cookie_token:
        raise ApiError(401, "Sign in with the authorized account to place calls.")
    try:
        identity = _identity_from_cookie(cookie_token)
    except AuthFailure:
        raise ApiError(401, "Sign in again to place calls.") from None
    if not _authorized(identity):
        raise ApiError(403, "This account is not authorized to place calls.")
    _check_csrf(cookie_token, csrf_header)
    data = _validate_call_body(body)
    provider_payload = _provider_call_payload(data)
    if _agent_requires_caller_number(data["agent"]) and not data["fromPhone"]:
        raise ApiError(400, "Caller phone is required for this configured calling trunk.")
    owner = identity.open_id
    request_key = (owner, data["requestId"])
    fingerprint = _request_fingerprint(data)
    cooldown_key = (owner, data["agent"], data["recipientPhone"])
    now = time.monotonic()
    with _lock:
        existing = _idempotency.get(request_key)
        if existing:
            if existing["fingerprint"] != fingerprint:
                raise ApiError(409, "This requestId was already used for different call details.")
            if existing["state"] == "completed":
                return dict(existing["response"])
            if existing["state"] == "rejected":
                raise ApiError(502, "The provider rejected this call request; use a new request only after reviewing the details.")
            if existing["state"] == "uncertain":
                raise ApiError(502, "Call outcome is uncertain; do not retry this request automatically.")
            raise ApiError(409, "This call request is still being processed.")
        if len(_idempotency) >= MAX_CALL_RECORDS or len(_call_records) >= MAX_CALL_RECORDS:
            raise ApiError(503, "Call service is at capacity; try again later.")
        rate = _cleanup_rate(owner, now)
        minute_count = sum(1 for timestamp in rate if timestamp > now - 60)
        if minute_count >= 5 or len(rate) >= 20:
            raise ApiError(429, "Call rate limit reached; try again later.")
        if _recipient_cooldowns.get(cooldown_key, 0) > now:
            raise ApiError(429, "Please wait before calling this recipient again.")
        rate.append(now)
        _recipient_cooldowns[cooldown_key] = now + 30
        _idempotency[request_key] = {"fingerprint": fingerprint, "state": "pending", "created": now}
    try:
        execution_id, provider_status = _perform_provider_call(provider_payload)
    except ProviderFailure as exc:
        with _lock:
            _idempotency[request_key]["state"] = "uncertain" if exc.uncertain else "rejected"
        if exc.uncertain:
            raise ApiError(502, "Call outcome is uncertain; do not retry this request automatically.") from None
        raise ApiError(502, "The provider rejected this call request; use a new request only after reviewing the details.") from None
    response = {"executionId": execution_id, "status": provider_status, "agent": data["agent"]}
    with _lock:
        _idempotency[request_key].update({"state": "completed", "response": response})
        _call_records[execution_id] = CallRecord(owner=owner, execution_id=execution_id, created=time.monotonic(), status=provider_status)
    return response


def _duration_value(value: Any) -> float | int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        return None
    return value


def get_call_status(cookie_token: str | None, execution_id: str) -> dict[str, Any]:
    if not cookie_token:
        raise ApiError(401, "Sign in with the authorized account to view call status.")
    try:
        identity = _identity_from_cookie(cookie_token)
    except AuthFailure:
        raise ApiError(401, "Sign in again to view call status.") from None
    if not _authorized(identity):
        raise ApiError(403, "This account is not authorized to view call status.")
    try:
        parsed_id = uuid.UUID(execution_id)
        if str(parsed_id) != execution_id.lower():
            raise ValueError()
    except (ValueError, AttributeError):
        raise ApiError(404, "Call execution was not found.") from None
    with _lock:
        record = _call_records.get(str(parsed_id))
        if not record or record.owner != identity.open_id:
            raise ApiError(404, "Call execution was not found.")
        now = time.monotonic()
        if record.cached_at and now - record.cached_at < STATUS_CACHE_TTL:
            result = {"executionId": record.execution_id, "status": record.status, "terminal": record.status in TERMINAL}
            if record.duration is not None:
                result["duration"] = record.duration
            return result
    api_key = os.environ.get("BOLNA_API_KEY", "")
    if not api_key:
        raise ApiError(503, "Call status is temporarily unavailable.")
    try:
        result = _get_json(BOLNA_URL + "/executions/" + str(parsed_id), api_key)
    except ProviderFailure:
        raise ApiError(502, "Call status is temporarily unavailable.") from None
    status = result.get("status")
    if not isinstance(status, str) or status not in KNOWN_STATUSES:
        status = "unknown"
    duration = _duration_value(result.get("conversation_duration"))
    with _lock:
        record = _call_records.get(str(parsed_id))
        if not record or record.owner != identity.open_id:
            raise ApiError(404, "Call execution was not found.")
        record.status = status
        record.duration = duration
        record.cached_at = time.monotonic()
        _status_cache_order.append(str(parsed_id))
        while len(_status_cache_order) > MAX_STATUS_CACHE:
            old_id = _status_cache_order.popleft()
            old_record = _call_records.get(old_id)
            if old_record and old_record.cached_at:
                old_record.cached_at = 0
        response = {"executionId": record.execution_id, "status": status, "terminal": status in TERMINAL}
        if duration is not None:
            response["duration"] = duration
        return response


def _oauth_origin(origin: str, host_header: str, request_origin: str | None) -> tuple[str, bool]:
    if not isinstance(origin, str) or len(origin) > 512:
        raise ApiError(400, "Invalid browser origin.")
    parsed = urlsplit(origin)
    if parsed.scheme not in ("https", "http") or not parsed.netloc or parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ApiError(400, "Invalid browser origin.")
    if request_origin is not None:
        if request_origin != origin:
            raise ApiError(403, "Browser origin must match the requested origin.")
    elif parsed.netloc.casefold() != (host_header or "").casefold():
        # Non-browser fallback is limited to direct requests where the public origin is
        # actually represented by Host; do not infer public HTTPS from proxy headers.
        raise ApiError(400, "Browser origin must match this application.")
    secure = parsed.scheme == "https"
    if not secure and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ApiError(400, "Insecure browser origins are not allowed.")
    return parsed.scheme + "://" + parsed.netloc, secure


def oauth_start(origin: str, host_header: str, request_origin: str | None) -> dict[str, Any]:
    if request_origin is not None and request_origin != origin:
        raise ApiError(403, "Browser origin must match this application.")
    normalized_origin, secure = _oauth_origin(origin, host_header, request_origin)
    project_id = os.environ.get("MANUS_PROJECT_ID", "")
    portal = os.environ.get("MANUS_OAUTH_PORTAL_URL", "")
    if not project_id or not portal:
        raise ApiError(503, "Sign-in is temporarily unavailable.")
    portal_parts = urlsplit(portal)
    if portal_parts.scheme != "https" or not portal_parts.netloc or portal_parts.username or portal_parts.password or portal_parts.query or portal_parts.fragment:
        raise ApiError(503, "Sign-in is temporarily unavailable.")
    redirect_uri = normalized_origin + "/api/oauth/callback"
    nonce = secrets.token_urlsafe(32)
    expires = int(time.time()) + 600
    state_payload = {"nonce": nonce, "redirectUri": redirect_uri, "exp": expires, "secure": secure}
    payload_part = _b64u(json.dumps(state_payload, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(_jwt_secret(), payload_part.encode("ascii"), hashlib.sha256).digest()
    cookie_value = payload_part + "." + _b64u(signature)
    state = _b64u(json.dumps({"redirectUri": redirect_uri, "nonce": nonce}, separators=(",", ":"), sort_keys=True).encode())
    query = urlencode({"appId": project_id, "redirectUri": redirect_uri, "state": state, "responseType": "code"})
    return {"url": portal.rstrip("/") + "/app-auth?" + query, "stateCookie": cookie_value,
            "secure": secure, "localHttp": not secure}


def _verify_oauth_state(state: str | None, cookie_value: str | None) -> dict[str, Any]:
    try:
        if not isinstance(state, str) or len(state) > 8192 or not isinstance(cookie_value, str) or len(cookie_value) > 8192:
            raise ValueError("missing state")
        cookie_payload, cookie_sig = cookie_value.split(".")
        expected = hmac.new(_jwt_secret(), cookie_payload.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_unb64u(cookie_sig), expected):
            raise ValueError("bad signature")
        signed = _decode_json(_unb64u(cookie_payload))
        state_data = _decode_json(_unb64u(state))
        if not isinstance(signed, dict) or not isinstance(state_data, dict):
            raise ValueError("bad state")
        expires = signed.get("exp")
        nonce = signed.get("nonce")
        if isinstance(expires, bool) or not isinstance(expires, int) or expires <= int(time.time()):
            raise ValueError("expired state")
        if not isinstance(nonce, str) or not nonce or state_data.get("nonce") != nonce or state_data.get("redirectUri") != signed.get("redirectUri"):
            raise ValueError("state mismatch")
        with _lock:
            now = int(time.time())
            for existing_nonce, existing_expiry in list(_oauth_consumed_nonces.items()):
                if existing_expiry <= now:
                    _oauth_consumed_nonces.pop(existing_nonce, None)
            if nonce in _oauth_consumed_nonces:
                raise ApiError(400, "Sign-in state is invalid or expired.")
            if len(_oauth_consumed_nonces) >= MAX_OAUTH_NONCES:
                raise ApiError(503, "Sign-in is temporarily unavailable.")
            _oauth_consumed_nonces[nonce] = expires
        return signed
    except ApiError:
        raise
    except Exception:
        raise ApiError(400, "Sign-in state is invalid or expired.") from None


def oauth_callback(code: str | None, state: str | None, state_cookie: str | None) -> tuple[str, bool]:
    signed = _verify_oauth_state(state, state_cookie)
    if not isinstance(code, str) or not code or len(code) > 4096:
        raise ApiError(400, "Sign-in could not be completed.")
    project_id = os.environ.get("MANUS_PROJECT_ID", "")
    base = os.environ.get("MANUS_OAUTH_API_URL", "")
    if not project_id or not base:
        raise ApiError(503, "Sign-in is temporarily unavailable.")
    try:
        exchange = _post_json(_https_endpoint(base, "/webdev.v1.WebDevAuthPublicService/ExchangeToken"),
                              {"clientId": project_id, "grantType": "authorization_code", "code": code,
                               "redirectUri": signed["redirectUri"]})
        access_token = exchange.get("accessToken")
        if not isinstance(access_token, str) or not access_token:
            raise AuthFailure("Exchange failed")
        user_data = _post_json(_https_endpoint(base, "/webdev.v1.WebDevAuthPublicService/GetUserInfo"),
                               {"accessToken": access_token})
        # GetUserInfo's documented shape is top-level {openId, name, email, platforms}.
        open_id, email, name = user_data.get("openId"), user_data.get("email"), user_data.get("name", "")
        if not isinstance(open_id, str) or not open_id or not isinstance(email, str) or not email:
            raise AuthFailure("Profile unavailable")
        if not isinstance(name, str):
            name = ""
        session_jwt = _sign_jwt({"appId": project_id, "openId": open_id, "name": name[:200], "exp": int(time.time()) + 12 * 3600})
        identity = Identity(open_id, email, name[:200])
        cache_key = hashlib.sha256(session_jwt.encode()).hexdigest()
        with _lock:
            if len(_identity_cache) >= MAX_IDENTITY_CACHE:
                oldest = min(_identity_cache, key=lambda key: _identity_cache[key][0])
                _identity_cache.pop(oldest, None)
            _identity_cache[cache_key] = (time.monotonic() + IDENTITY_CACHE_TTL, identity)
        return session_jwt, bool(signed.get("secure"))
    except (ProviderFailure, AuthFailure):
        raise ApiError(502, "Sign-in could not be verified.") from None


def reset_state_for_tests() -> None:
    """Clear in-memory demo state; never call during normal server operation."""
    with _lock:
        _identity_cache.clear()
        _idempotency.clear()
        _call_records.clear()
        _status_cache_order.clear()
        _rate_windows.clear()
        _recipient_cooldowns.clear()
        _agent_provider_cache.clear()
        _oauth_consumed_nonces.clear()
