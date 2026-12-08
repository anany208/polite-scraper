import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from typing import Optional
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError, field_validator

USER_AGENT = "FlyRankInternship-A9/1.0 (+https://github.com/anany208/polite-scraper)"
TIMEOUT_SECONDS = 10
CACHE_DIR = Path("cache")
OUTPUT_DIR = Path("output")
START_URL = "https://books.toscrape.com/catalogue/page-1.html"
FAKE_BROKEN_URL = "https://books.toscrape.com/catalogue/this-book-does-not-exist-99999/index.html"


class FetchError(Exception):
    def __init__(self, url: str, reason: str, status_code: Optional[int] = None):
        super().__init__(reason)
        self.url = url
        self.reason = reason
        self.status_code = status_code


class BookRecord(BaseModel):
    title: str = Field(min_length=1)
    product_url: str
    price_text: str = Field(min_length=1)
    price_gbp: float = Field(gt=0)
    availability_text: str = Field(min_length=1)
    rating_text: str = Field(min_length=1)
    description: Optional[str] = None
    source_page: str
    fetched_at: str

    @field_validator("product_url", "source_page")
    @classmethod
    def must_be_https(cls, v: str) -> str:
        if not v.startswith("https://"):
            raise ValueError("URL must start with https://")
        return v


def fetch_page(url: str, cache_rel_path: str, delay: float = 0.5) -> tuple[str, bool]:
    """Fetches URL with caching, polite delay, and 1 retry ONLY on timeout or 5xx (never 403/404)."""
    cache_path = CACHE_DIR / cache_rel_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    if cache_path.exists():
        html = cache_path.read_text(encoding="utf-8")
        print(f"CACHE HIT | {cache_rel_path} | {len(html)} bytes")
        return html, True

    headers = {"User-Agent": USER_AGENT}
    last_error: Optional[FetchError] = None

    for attempt in (1, 2):
        time.sleep(delay if attempt == 1 else 1.0)
        try:
            resp = requests.get(url, headers=headers, timeout=TIMEOUT_SECONDS)
        except requests.Timeout as exc:
            last_error = FetchError(url, f"Timeout after {TIMEOUT_SECONDS}s: {exc}")
            if attempt == 1:
                continue
            raise last_error from exc
        except requests.RequestException as exc:
            raise FetchError(url, f"Network error: {exc}") from exc

        if resp.status_code == 200:
            resp.encoding = "utf-8"
            html = resp.text
            cache_path.write_text(html, encoding="utf-8")
            print(f"FETCH | {cache_rel_path} | {len(html)} bytes")
            return html, False

        if resp.status_code in (403, 404):
            raise FetchError(url, f"HTTP {resp.status_code} (no retry)", status_code=resp.status_code)

        if 500 <= resp.status_code < 600:
            last_error = FetchError(url, f"HTTP {resp.status_code} server error", status_code=resp.status_code)
            if attempt == 1:
                continue
            raise last_error

        raise FetchError(url, f"HTTP {resp.status_code}", status_code=resp.status_code)

    assert last_error is not None
    raise last_error


def discover_books(max_pages: int = 3) -> tuple[list[tuple[str, str]], int, int]:
    """Follows 'next' links up to max_pages and returns (discovered, pages_fetched, cache_hits)."""
    current_url = START_URL
    seen_urls: set[str] = set()
    discovered: list[tuple[str, str]] = []
    pages_crawled = 0
    pages_fetched = 0
    cache_hits = 0

    while current_url and pages_crawled < max_pages:
        pages_crawled += 1
        html, from_cache = fetch_page(current_url, f"catalogue-page-{pages_crawled}.html", delay=0.5)
        if from_cache:
            cache_hits += 1
        else:
            pages_fetched += 1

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
    return discovered, pages_fetched, cache_hits


def book_cache_name(book_url: str) -> str:
    parts = [p for p in urlparse(book_url).path.split("/") if p and p != "index.html"]
    slug = parts[-1] if parts else "book"
    return f"books/{slug}.html"


def extract_book_record(html: str, product_url: str, source_page: str, fetched_at: str) -> dict:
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


def parse_price_gbp(price_text: str) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)", price_text)
    if not match:
        raise ValueError(f"Cannot parse numeric price from '{price_text}'")
    return round(float(match.group(1)), 2)


def normalize_and_validate(raw_records: list[dict]) -> tuple[list[dict], list[dict]]:
    valid_by_url: dict[str, dict] = {}
    errors: list[dict] = []

    for raw in raw_records:
        try:
            candidate = {**raw, "price_gbp": parse_price_gbp(raw.get("price_text", ""))}
            validated = BookRecord(**candidate)
            record_dict = validated.model_dump()
            valid_by_url[record_dict["product_url"]] = record_dict
        except (ValueError, ValidationError) as exc:
            errors.append({"raw": raw, "reason": str(exc)})

    return list(valid_by_url.values()), errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Polite scraper for Books to Scrape (first 3 pages).")
    parser.add_argument(
        "--test-broken",
        action="store_true",
        help="Inject one non-existent book URL to verify failure handling and run reporting.",
    )
    args = parser.parse_args()

    started_dt = datetime.now(timezone.utc)
    start_perf = time.perf_counter()

    book_links, pages_fetched, cache_hits = discover_books(max_pages=3)
    if args.test_broken:
        book_links.append((FAKE_BROKEN_URL, START_URL))

    raw_records: list[dict] = []
    failed_pages: list[dict] = []

    for book_url, source_page in book_links:
        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            html, from_cache = fetch_page(book_url, book_cache_name(book_url), delay=0.5)
            if from_cache:
                cache_hits += 1
            else:
                pages_fetched += 1
            raw_records.append(extract_book_record(html, book_url, source_page, fetched_at))
        except (FetchError, ValueError) as exc:
            print(f"FAILED | {book_url} | {exc}")
            failed_pages.append({"url": book_url, "reason": str(exc)})

    valid_books, errors = normalize_and_validate(raw_records)
    duration_seconds = round(time.perf_counter() - start_perf, 3)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "books.json").write_text(
        json.dumps(valid_books, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUTPUT_DIR / "errors.json").write_text(
        json.dumps(errors, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    report = {
        "start_time": started_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": duration_seconds,
        "pages_fetched": pages_fetched,
        "cache_hits": cache_hits,
        "valid_records": len(valid_books),
        "invalid_records": len(errors),
        "failed_pages": len(failed_pages),
        "failures": failed_pages,
    }
    (OUTPUT_DIR / "run-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
