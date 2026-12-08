from pathlib import Path
import time
import requests

USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/anany208/polite-scraper)"
TIMEOUT_SECONDS = 10
CACHE_DIR = Path("cache")


def fetch_page(url: str, cache_name: str, delay: float = 0.5) -> tuple[str, bool]:
    """Returns (html_text, from_cache)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / cache_name

    if cache_path.exists():
        html = cache_path.read_text(encoding="utf-8")
        print(f"CACHE HIT | {cache_name} | {len(html)} bytes")
        return html, True

    time.sleep(delay)
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(url, headers=headers, timeout=TIMEOUT_SECONDS)

    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code} for {url}")

    resp.encoding = "utf-8"
    html = resp.text
    cache_path.write_text(html, encoding="utf-8")
    print(f"FETCH | {cache_name} | {len(html)} bytes")
    return html, False


if __name__ == "__main__":
    fetch_page("https://books.toscrape.com/catalogue/page-1.html",
               "catalogue-page-1.html", delay=0)
