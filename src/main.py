from pathlib import Path
import time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/anany208/polite-scraper)"
TIMEOUT_SECONDS = 10
CACHE_DIR = Path("cache")
START_URL = "https://books.toscrape.com/catalogue/page-1.html"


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


def discover_books(max_pages: int = 3) -> list[tuple[str, str]]:
    """Follows 'next' links up to max_pages and returns unique (book_url, source_page) pairs."""
    current_url = START_URL
    seen_urls: set[str] = set()
    discovered: list[tuple[str, str]] = []
    pages_crawled = 0

    while current_url and pages_crawled < max_pages:
        pages_crawled += 1
        html, _ = fetch_page(
            current_url, f"catalogue-page-{pages_crawled}.html", delay=0.5)
        soup = BeautifulSoup(html, "html.parser")

        for article in soup.select("article.product_pod h3 a"):
            href = article.get("href")
            if href:
                abs_url = urljoin(current_url, href)
                if abs_url not in seen_urls:
                    seen_urls.add(abs_url)
                    discovered.append((abs_url, current_url))

        next_link = soup.select_one("li.next a")
        current_url = urljoin(
            current_url, next_link["href"]) if next_link and next_link.get("href") else None

    print(
        f"catalogue_pages={pages_crawled}, discovered={len(discovered)}, unique_urls={len(seen_urls)}")
    return discovered


if __name__ == "__main__":
    discover_books(max_pages=3)
