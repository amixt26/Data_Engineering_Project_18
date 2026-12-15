#!/usr/bin/env python3
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

DEFAULT_UA = "DataEngineeringBot/1.0 (+student-hadoop-project)"

STRUCTURED_TYPES = {
    "application/json",
    "text/csv",
    "application/csv",
    "application/xml",
    "text/xml",
}


def classify_content_type(ctype: str) -> str:
    if ctype in STRUCTURED_TYPES or ctype.endswith("+json") or ctype.endswith("+xml"):
        return "STRUCTURED"
    if ctype.startswith(("image/", "audio/", "video/", "application/pdf", "application/octet-stream")):
        return "MEDIA/FILE"
    if ctype.startswith("text/html"):
        return "HTML"
    return "OTHER"


def probe_content_type(url: str, user_agent: str) -> str:
    """Fetch headers (or small range) to classify JSON/CSV/media vs HTML."""
    for method in ("HEAD", "GET"):
        headers = {
            "User-Agent": user_agent,
            "Accept": "application/json, text/csv, */*;q=0.1",
        }
        if method == "GET":
            headers["Range"] = "bytes=0-64"
        try:
            req = Request(url, headers=headers, method=method)
            with urlopen(req, timeout=10) as resp:
                ctype = resp.headers.get("Content-Type", "unknown").split(";")[0].strip().lower()
                kind = classify_content_type(ctype)
                return f"{resp.status} | {ctype} [{kind}]"
        except HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 404, 405, 501):
                continue
            return f"HTTP {exc.code} ({exc.reason})"
        except URLError as exc:
            return f"Network error ({exc.reason})"
    return "unknown"


def inspect_robots(target_url, test_urls=None, user_agent=DEFAULT_UA):
    parsed = urlparse(target_url)
    if not parsed.scheme or not parsed.netloc:
        print(f"[ERROR] Invalid URL: {target_url}")
        return

    base_origin = f"{parsed.scheme}://{parsed.netloc}"
    robots_url = f"{base_origin}/robots.txt"
    print(f"Base URL   : {target_url}")
    print(f"Robots URL : {robots_url}")
    print(f"User-Agent : {user_agent}\n")

    rp = RobotFileParser()
    rp.set_url(robots_url)

    try:
        req = Request(robots_url, headers={"User-Agent": user_agent})
        with urlopen(req, timeout=10) as resp:
            raw_text = resp.read().decode("utf-8", errors="ignore")
        print("--- Raw robots.txt ---")
        print(raw_text.strip() if raw_text.strip() else "(Empty robots.txt)")
        print("----------------------\n")
        rp.parse(raw_text.splitlines())
    except HTTPError as exc:
        if exc.code == 404:
            print(f"[INFO] No robots.txt found (404) at {robots_url}; defaulting to ALLOWED.\n")
            rp.allow_all = True
        else:
            print(f"[WARN] HTTP {exc.code} fetching {robots_url}: {exc.reason}")
            return
    except URLError as exc:
        print(f"[WARN] Could not reach {robots_url}: {exc.reason}")
        return

    urls_to_check = [target_url] + [urljoin(base_origin, u) for u in (test_urls or [])]
    for url in urls_to_check:
        allowed = rp.can_fetch(user_agent, url)
        status = "ALLOWED" if allowed else "DISALLOWED"
        info = probe_content_type(url, user_agent)
        print(f"[{status}] {url}  -->  {info}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 check_robots.py <url> [extra_url_or_path ...]")
        sys.exit(1)
    inspect_robots(sys.argv[1], sys.argv[2:])
