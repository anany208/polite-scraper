from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/anany208/polite-scraper)"
TIMEOUT_SECONDS = 10
CACHE_DIR = Path("cache")
START_URL = "https://books.toscrape.com/catalogue/page-1.html"


def fetch_page(url: str, cache_rel_path: str, delay: float = 0.5) -> tuple[str, bool]:
    """Returns (html_text, from_cache)."""
    cache_path = CACHE_DIR / cache_rel_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    if cache_path.exists():
        html = cache_path.read_text(encoding="utf-8")
        print(f"CACHE HIT | {cache_rel_path} | {len(html)} bytes")
        return html, True

    time.sleep(delay)
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(url, headers=headers, timeout=TIMEOUT_SECONDS)

    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code} for {url}")

    resp.encoding = "utf-8"
    html = resp.text
    cache_path.write_text(html, encoding="utf-8")
    print(f"FETCH | {cache_rel_path} | {len(html)} bytes")
    return html, False


def discover_books(max_pages: int = 3) -> list[tuple[str, str]]:
    """Follows 'next' links up to max_pages and returns unique (book_url, source_page) pairs."""
    current_url = START_URL
    seen_urls: set[str] = set()
    discovered: list[tuple[str, str]] = []
    pages_crawled = 0

    while current_url and pages_crawled < max_pages:
        pages_crawled += 1
        html, _ = fetch_page(current_url, f"catalogue-page-{pages_crawled}.html", delay=0.5)
        soup = BeautifulSoup(html, "html.parser")

        for article in soup.select("article.product_pod h3 a"):
            href = article.get("href")
            if href:
                abs_url = urljoin(current_url, href)
                if abs_url not in seen_urls:
                    seen_urls.add(abs_url)
                    discovered.append((abs_url, current_url))

        next_link = soup.select_one("li.next a")
        current_url = urljoin(current_url, next_link["href"]) if next_link and next_link.get("href") else None

    print(f"catalogue_pages={pages_crawled}, discovered={len(discovered)}, unique_urls={len(seen_urls)}")
    return discovered


def book_cache_name(book_url: str) -> str:
    """Builds a safe cache filename from the book's URL slug."""
    parts = [p for p in urlparse(book_url).path.split("/") if p and p != "index.html"]
    slug = parts[-1] if parts else "book"
    return f"books/{slug}.html"


def extract_book_record(html: str, product_url: str, source_page: str, fetched_at: str) -> dict:
    """Extracts the 8 required raw fields scoped strictly to article.product_page."""
    soup = BeautifulSoup(html, "html.parser")
    product = soup.select_one("article.product_page")
    if product is None:
        raise ValueError(f"Missing article.product_page in {product_url}")

    title_el = product.select_one("div.product_main h1")
    price_el = product.select_one("div.product_main p.price_color")
    avail_el = product.select_one("div.product_main p.instock.availability")
    rating_el = product.select_one("div.product_main p.star-rating")

    rating_text = None
    if rating_el:
        classes = [c for c in rating_el.get("class", []) if c != "star-rating"]
        rating_text = classes[0] if classes else None

    desc_header = product.select_one("#product_description")
    desc_p = desc_header.find_next_sibling("p") if desc_header else None
    description = desc_p.get_text(strip=True) if desc_p and desc_p.get_text(strip=True) else None

    return {
        "title": title_el.get_text(strip=True) if title_el else "",
        "product_url": product_url,
        "price_text": price_el.get_text(strip=True) if price_el else "",
        "availability_text": " ".join(avail_el.get_text().split()) if avail_el else "",
        "rating_text": rating_text or "",
        "description": description,
        "source_page": source_page,
        "fetched_at": fetched_at,
    }


def scrape_details(discovered: list[tuple[str, str]]) -> list[dict]:
    records: list[dict] = []
    for book_url, source_page in discovered:
        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        html, _ = fetch_page(book_url, book_cache_name(book_url), delay=0.5)
        record = extract_book_record(html, book_url, source_page, fetched_at)
        records.append(record)
    return records


if __name__ == "__main__":
    book_links = discover_books(max_pages=3)
    raw_records = scrape_details(book_links)
    print(json.dumps(raw_records[0], indent=2, ensure_ascii=False))
    print(f"detail_pages={len(raw_records)}")
