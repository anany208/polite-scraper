# Polite Scraper (Week 5 Assignment A9)

A polite, cached, schema-validated scraping pipeline in **Python** that crawls the first three catalogue pages of **Books to Scrape**, extracts all 60 book detail pages, normalizes prices, validates every record via Pydantic, survives broken pages without crashing, and writes a structured run report.

## Target Classification
- **Target:** `[https://books.toscrape.com/](https://books.toscrape.com/)` (Books to Scrape)
- **Why:** As stated on `toscrape.com`, Books to Scrape is a public sandbox specifically built for practising web scraping safely.
- **Scope:** First 3 catalogue pages only (60 book detail pages total).
- **Data Collected:** Book title, canonical product URL, raw & numeric GBP price, stock availability text, star rating, description, source catalogue page URL, and fetch timestamp.
- **Robots.txt Result:** Requested `[https://books.toscrape.com/robots.txt](https://books.toscrape.com/robots.txt)` — returned `404 Not Found` (no robots file found).
- **Appropriateness & Rule:** Collecting this data is appropriate because the target is an explicit educational sandbox. I will not reuse this code on another site without checking its rules and terms first.

## Lane & Installation (Python 3.10+)

1. **Clone the repository and enter the directory:**

       git clone [https://github.com/anany208/polite-scraper.git](https://github.com/anany208/polite-scraper.git)
       cd polite-scraper

2. **Install dependencies:**

       pip install -r requirements.txt

3. **Run the scraper (one command):**

       python src/main.py

   *(Optional failure-survival verification with 1 deliberate broken URL: `python src/main.py --test-broken`)*

## Record Schema (`output/books.json`)

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `title` | `string` | Yes | Book title from `div.product_main h1` |
| `product_url` | `string` (`https://...`) | Yes | Canonical absolute URL (deduplication key) |
| `price_text` | `string` | Yes | Raw price string (e.g. `"£51.77"`) |
| `price_gbp` | `float` (`> 0`) | Yes | Normalized numeric price (e.g. `51.77`) |
| `availability_text` | `string` | Yes | Normalized stock availability text |
| `rating_text` | `string` | Yes | Star rating word (`One`–`Five`) |
| `description` | `string \| null` | No | Product description (`null` when absent) |
| `source_page` | `string` (`https://...`) | Yes | Catalogue page URL where the link was found |
| `fetched_at` | `string` (ISO-8601 UTC) | Yes | Provenance timestamp of the fetch |

## Politeness Rules & Architecture
- **User-Agent:** Sends `FlyRankInternship-A9/1.0 (+[https://github.com/anany208/polite-scraper](https://github.com/anany208/polite-scraper))` on every HTTP request.
- **Rate Delay:** Waits at least `500 ms` (`0.5s`) before every real network request (`0s` delay on local cache hits).
- **Timeout:** Enforces a strict `10s` timeout per request so a stalled connection never hangs forever.
- **Local Cache:** Saves fetched HTML under `cache/` so reruns and development never re-hit the server.
- **Failure Handling:** Retries once only on timeouts or `5xx` server errors; never retries `403` or `404`.
- **Why No Browser Was Needed:** All product titles, prices, ratings, and descriptions are already rendered directly in the static HTML returned by the server, so launching a headless browser would only add CPU, memory, and latency overhead with zero benefit.

## Honest Limitation
This scraper relies on CSS selectors tied to Books to Scrape's current HTML structure (`article.product_page`, `p.price_color`) and parses single-currency `£` strings; if the site redesigns its markup or introduces JavaScript-rendered fields, the selectors would need updating.

## Sample Run Report (`output/run-report.json`)

```json
{
  "start_time": "2026-12-08T19:45:44Z",
  "duration_seconds": 1.075,
  "pages_fetched": 0,
  "cache_hits": 63,
  "valid_records": 60,
  "invalid_records": 0,
  "failed_pages": 0,
  "failures": []
}
```

## Ethics Note
Always check for and prefer an official API before scraping any website. Never bypass authentication logins, paywalls, CAPTCHAs, or rate-limit blocks, and collect only the minimum public data necessary for your stated purpose.
