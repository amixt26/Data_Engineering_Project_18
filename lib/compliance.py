import hashlib
import json
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.robotparser import RobotFileParser
from playwright.sync_api import Error as PlaywrightError, sync_playwright

DEFAULT_USER_AGENT = (
    "Project18DataBot/1.0 (+https://example.org/project18; academic-data-engineering)"
)
LOCALE_PREFIXES = {"es", "pt", "de", "fr", "ja"}
TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
}


def build_headers(user_agent: str | None = None) -> dict[str, str]:
    return {
        "User-Agent": user_agent or DEFAULT_USER_AGENT,
        "Accept": "application/json, text/html, application/xml;q=0.9, */*;q=0.8",
    }


def is_allowed_by_robots(url: str, user_agent: str | None = None, timeout: int = 15) -> bool:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return False
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    agent = user_agent or DEFAULT_USER_AGENT
    rp = RobotFileParser()
    rp.set_url(robots_url)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            try:
                context = browser.new_context(
                    user_agent=agent,
                    extra_http_headers=build_headers(agent),
                    ignore_https_errors=True,
                )
                page = context.new_page()
                page.set_default_timeout(timeout * 1000)
                resp = page.request.get(robots_url, timeout=timeout * 1000)
                if resp.status == 404:
                    return True
                if resp.status >= 400:
                    return False
                body = resp.text()
                rp.parse(body.splitlines())
                return rp.can_fetch(agent, url) and rp.can_fetch("*", url)
            finally:
                browser.close()
    except PlaywrightError:
        return False


def canonicalize_url(url: str) -> str:
    p = urlparse((url or "").strip())
    scheme = (p.scheme or "https").lower()
    netloc = p.netloc.lower()
    clean_path = p.path.rstrip("/") or "/"
    filtered_params = sorted(
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS
    )
    clean_query = urlencode(filtered_params)
    return urlunparse((scheme, netloc, clean_path, "", clean_query, ""))


def extract_route_meta(url: str) -> tuple[str, str]:
    p = urlparse(url)
    parts = [seg for seg in p.path.strip("/").split("/") if seg]
    locale = "root"
    slug_parts = parts
    if parts and parts[0].lower() in LOCALE_PREFIXES:
        locale = parts[0].lower()
        slug_parts = parts[1:]
    slug = "/".join(slug_parts) if slug_parts else "root"
    return slug, locale


def compute_payload_sha256(payload_obj: dict | list) -> tuple[str, bytes]:
    raw_bytes = json.dumps(payload_obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw_bytes).hexdigest(), raw_bytes


def deduplicate_by_key(records: list[dict], key_field: str) -> list[dict]:
    seen: set[str] = set()
    unique: list[dict] = []
    for rec in records:
        key_val = str(rec.get(key_field, "")).strip()
        if not key_val or key_val in seen:
            continue
        seen.add(key_val)
        unique.append(rec)
    return unique
