import sys
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

DEFAULT_UA = "DataEngineeringBot/1.0"


def inspect_robots(target_url, test_urls=None, user_agent=DEFAULT_UA):
    parsed = urlparse(target_url)
    if not parsed.scheme or not parsed.netloc:
        print(f"[ERROR] Invalid URL: {target_url}")
        return

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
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
    except Exception as exc:
        print(f"[WARN] Could not fetch {robots_url}: {exc}")
        return

    for url in [target_url] + list(test_urls or []):
        allowed = rp.can_fetch(user_agent, url)
        status = "ALLOWED" if allowed else "DISALLOWED"
        print(f"[{status}] {url}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 check_robots.py <url> [extra_url ...]")
        sys.exit(1)
    inspect_robots(sys.argv[1], sys.argv[2:])
