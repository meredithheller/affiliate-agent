# Pinterest Affiliate Automation System — Technical Design

**Version:** 1.0 (MVP)  
**Author:** Meredith Heller  
**Stack:** Python 3.11+, local Mac execution  
**Goal:** Daily automated pipeline that scrapes new arrivals from 5 Shopify fashion brands, generates annotated Pinterest images via AI, and posts pins linked to ShopMy affiliate links.

---

## 1. System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        CRON JOB (8am daily)                  │
│                        orchestrator.py                        │
└──────────────┬──────────────────────────────────────────────┘
               │
       ┌───────▼────────┐
       │  1. SCRAPER     │  shopify_scraper.py
       │  Fetch new      │  → hits /collections/{slug}.json
       │  arrivals JSON  │  → deduplicates via SQLite
       └───────┬────────┘
               │  products[]
       ┌───────▼────────┐
       │  2. LINK        │  link_builder.py
       │  BUILDER        │  → constructs ShopMy affiliate URL
       └───────┬────────┘
               │  affiliate_url
       ┌───────▼────────┐
       │  3. IMAGE       │  image_generator.py
       │  GENERATOR      │  → Remove.bg (background removal)
       │                 │  → GPT Image 1 Mini (annotation)
       └───────┬────────┘
               │  image_path
       ┌───────▼────────┐
       │  4. PINTEREST   │  pinterest_poster.py
       │  POSTER         │  → Pinterest API v5
       │                 │  → marks product as posted in DB
       └────────────────┘
```

---

## 2. Project Structure

```
pinterest-affiliate-bot/
├── orchestrator.py          # Main entry point, runs all modules in sequence
├── config.py                # All API keys, brand configs, prompt templates
├── database.py              # SQLite setup and queries
│
├── modules/
│   ├── shopify_scraper.py   # Fetches new arrivals from Shopify JSON API
│   ├── link_builder.py      # Constructs ShopMy affiliate links
│   ├── image_generator.py   # Background removal + AI annotation
│   └── pinterest_poster.py  # Posts pins via Pinterest API v5
│
├── data/
│   └── products.db          # SQLite database (auto-created on first run)
│
├── output/
│   └── images/              # Generated images, organized by date
│
├── logs/
│   └── run.log              # Daily run logs
│
├── requirements.txt
└── .env                     # API keys (never committed to git)
```

---

## 3. Configuration (config.py)

```python
SHOPMY_USERNAME = "meredithheller"
SHOPMY_BASE_URL = "https://go.shopmy.us/ap/{username}?url={product_url}"

BRANDS = [
    {
        "name": "VRG GRL",
        "base_url": "https://www.vrggrl.com",
        "collection_slug": "new",
        "collection_json_url": "https://www.vrggrl.com/collections/new.json",
    },
    {
        "name": "Form",
        "base_url": "https://joinform.com",
        "collection_slug": "new-arrivals",
        "collection_json_url": "https://joinform.com/collections/new-arrivals.json",
    },
    {
        "name": "Faithfull The Brand",
        "base_url": "https://faithfullthebrand.com",
        "collection_slug": "new-arrivals",
        "collection_json_url": "https://faithfullthebrand.com/collections/new-arrivals.json",
    },
    {
        "name": "Splits59",
        "base_url": "https://www.splits59.com",
        "collection_slug": "new-arrivals-1",
        "collection_json_url": "https://www.splits59.com/collections/new-arrivals-1.json",
    },
    {
        "name": "Damson Madder",
        "base_url": "https://damsonmadder.com",
        "collection_slug": "new-in",
        "collection_json_url": "https://damsonmadder.com/en-us/collections/new-in.json",
    },
]

# Pinterest board to post to (get this from Pinterest developer dashboard)
PINTEREST_BOARD_ID = "YOUR_BOARD_ID"

# Max pins to post per day across all brands (stay under Pinterest's spam threshold)
MAX_PINS_PER_DAY = 20

# Max new products to process per brand per run
MAX_PRODUCTS_PER_BRAND = 4

IMAGE_OUTPUT_DIR = "output/images"
LOG_FILE = "logs/run.log"
DB_PATH = "data/products.db"
```

---

## 4. Database Schema (SQLite)

```sql
CREATE TABLE IF NOT EXISTS products (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    brand           TEXT NOT NULL,
    product_id      TEXT NOT NULL,          -- Shopify product ID
    title           TEXT NOT NULL,
    product_url     TEXT NOT NULL,
    image_url       TEXT NOT NULL,          -- Original brand image URL
    affiliate_url   TEXT,                   -- Constructed ShopMy link
    generated_image TEXT,                   -- Local path to AI-generated image
    pinterest_pin_id TEXT,                  -- Returned by Pinterest API after posting
    status          TEXT DEFAULT 'scraped', -- scraped | image_ready | posted | failed
    scraped_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    posted_at       TIMESTAMP,
    UNIQUE(brand, product_id)               -- Prevents double-processing
);
```

**Status flow:** `scraped` → `image_ready` → `posted` (or `failed` at any step)

---

## 5. Module Specs

### 5.1 shopify_scraper.py

**Input:** Brand config from `BRANDS` list  
**Output:** List of new product dicts, inserted into DB with status `scraped`

**How it works:**
- Hits `{collection_json_url}?limit=20&sort_by=created-descending`
- Shopify returns a JSON object: `{ "products": [ { "id", "title", "handle", "images": [{"src"}], ... } ] }`
- Extracts: `product_id`, `title`, `product_url` (constructed from handle), `image_url` (first image src)
- Checks DB for existing `(brand, product_id)` — skips if already exists
- Inserts new products only

**Key detail:** Shopify's `.json` endpoint requires no authentication, no browser, and returns clean structured data. One HTTP GET per brand.

```python
product_url = f"{brand['base_url']}/products/{product['handle']}"
image_url = product['images'][0]['src'] if product['images'] else None
```

---

### 5.2 link_builder.py

**Input:** Raw product URL (e.g. `https://www.vrggrl.com/products/imogen-maxi-dress`)  
**Output:** ShopMy affiliate URL

```python
from urllib.parse import quote

def build_affiliate_link(product_url: str, username: str = "meredithheller") -> str:
    encoded = quote(product_url, safe="")
    return f"https://go.shopmy.us/ap/{username}?url={encoded}"
```

**Note:** This format is inferred from ShopMy's auto-link script behavior. Must be manually validated before running at scale (see Section 8 — Open Questions).

---

### 5.3 image_generator.py

**Input:** Product image URL, product title, brand name  
**Output:** Local path to generated PNG image

**Two-step pipeline:**

#### Step A — Background Removal (Remove.bg API)
```
POST https://api.remove.bg/v1.0/removebg
  { image_url: "...", size: "auto" }
→ returns PNG with transparent background
```
- Cost: ~$0.02/image
- Fallback: if Remove.bg fails, skip background removal and pass original image to Step B

#### Step B — AI Annotation (OpenAI GPT Image 1 Mini)
Pass the background-removed PNG as input image with the following prompt:

```
ANNOTATION_PROMPT = """
You are creating a Pinterest fashion pin graphic.

Take this product image and create a casual, influencer-style annotated graphic:

1. BACKGROUND: Place the subject on a pure white background. 
   Maintain natural lighting and subtle ground shadow so it doesn't look floating.

2. ANNOTATIONS: Add 2-3 hand-drawn annotations pointing to key features of the product.

3. ANNOTATION STYLE (CRITICAL):
   - Color: vivid, slightly translucent marker red
   - Arrows: simple, curved, hand-sketched arrows pointing to specific details. 
     They should look quickly drawn, not digital.
   - Typography: authentic human scrawl — slightly messy, varied letter sizes, 
     uneven baseline. NOT perfect digital handwriting fonts.
   - Content: short, punchy descriptions, 2-4 words max.
     Examples: "breezy summer feel", "perfect pleats", "silky material"

4. OVERALL AESTHETIC: Should look like a fashion editor or influencer quickly 
   marked up a photo with a red Sharpie to highlight what they love about the piece.

Product name for context: {product_title}
Brand: {brand_name}
"""
```

**API call:**
```python
response = openai_client.images.edit(
    model="gpt-image-1",          # GPT Image 1 Mini
    image=open(bg_removed_path, "rb"),
    prompt=ANNOTATION_PROMPT.format(
        product_title=product["title"],
        brand_name=product["brand"]
    ),
    size="1024x1536",             # Portrait — ideal for Pinterest
    quality="low",                # GPT Image 1 Mini low = ~$0.005/image
)
```

**Output:** Saved to `output/images/{brand}/{date}/{product_id}.png`

---

### 5.4 pinterest_poster.py

**Input:** Generated image path, product title, brand name, affiliate URL  
**Output:** Pinterest pin ID, stored in DB

**API:** Pinterest API v5 — `POST /pins`

```python
pin_payload = {
    "board_id": PINTEREST_BOARD_ID,
    "title": f"{product['title']} — {product['brand']}",
    "description": build_pin_description(product),
    "link": product["affiliate_url"],    # ShopMy affiliate link as destination
    "media_source": {
        "source_type": "image_base64",
        "content_type": "image/png",
        "data": base64_encode(image_path)
    }
}
```

**Pin description template:**
```python
def build_pin_description(product):
    return (
        f"New arrival from {product['brand']} ✨ "
        f"Shop {product['title']} via the link — "
        f"affiliate link, I may earn a small commission."
    )
```

**Rate limiting:** Sleep 30 seconds between pins to avoid triggering Pinterest's spam detection.

---

### 5.5 orchestrator.py

```python
def run():
    setup_logging()
    db = Database(DB_PATH)
    
    total_posted = 0
    
    for brand in BRANDS:
        if total_posted >= MAX_PINS_PER_DAY:
            log("Daily pin limit reached, stopping.")
            break
        
        # Step 1: Scrape
        products = scrape_brand(brand, db)
        log(f"{brand['name']}: {len(products)} new products found")
        
        for product in products[:MAX_PRODUCTS_PER_BRAND]:
            try:
                # Step 2: Build affiliate link
                product["affiliate_url"] = build_affiliate_link(product["product_url"])
                
                # Step 3: Generate image
                image_path = generate_image(product)
                db.update_status(product["id"], "image_ready", image_path=image_path)
                
                # Step 4: Post to Pinterest
                pin_id = post_pin(product, image_path)
                db.update_status(product["id"], "posted", pin_id=pin_id)
                
                total_posted += 1
                log(f"✓ Posted: {product['title']} ({brand['name']})")
                time.sleep(30)  # Rate limit buffer
                
            except Exception as e:
                db.update_status(product["id"], "failed")
                log(f"✗ Failed: {product['title']} — {e}")
                continue

if __name__ == "__main__":
    run()
```

---

## 6. Environment Variables (.env)

```bash
# OpenAI
OPENAI_API_KEY=sk-...

# Remove.bg
REMOVEBG_API_KEY=...

# Pinterest
PINTEREST_ACCESS_TOKEN=...
PINTEREST_BOARD_ID=...

# ShopMy
SHOPMY_USERNAME=meredithheller
```

---

## 7. Dependencies (requirements.txt)

```
requests==2.31.0          # HTTP calls (scraping + APIs)
openai==1.30.0            # GPT Image 1 Mini
python-dotenv==1.0.0      # Load .env file
Pillow==10.3.0            # Image handling
schedule==1.2.1           # Optional: alternative to cron
```

---

## 8. Cron Setup (Mac)

Run daily at 8:00am:

```bash
# Open crontab
crontab -e

# Add this line (adjust path to your project)
0 8 * * * /usr/bin/python3 /Users/yourname/pinterest-affiliate-bot/orchestrator.py >> /Users/yourname/pinterest-affiliate-bot/logs/cron.log 2>&1
```

---

## 9. Cost Estimate (Daily)

| Service | Cost per image | Images/day | Daily cost |
|---|---|---|---|
| Remove.bg | $0.02 | 20 | $0.40 |
| GPT Image 1 Mini (low) | $0.005 | 20 | $0.10 |
| **Total** | | | **~$0.50/day (~$15/month)** |

---

## 10. Open Questions (Resolve Before Full Launch)

1. **ShopMy affiliate link format** — the `go.shopmy.us/ap/{username}?url=` format needs manual validation. Construct one link, click it, confirm it appears in your ShopMy dashboard. If it doesn't track, pivot to the Browser Use automation approach.

2. **Pinterest API access** — apply at developers.pinterest.com. Approval typically takes 2-5 business days. Do this now so it's ready when the code is.

3. **Pinterest affiliate link policy** — confirm ShopMy links are not filtered by Pinterest as destination URLs. Test manually by creating one pin with a ShopMy link before automating.

4. **Image format prompt tuning** — the annotation prompt will need 5-10 test runs to dial in the aesthetic before running at scale. Budget ~$0.10 in API costs for testing.

5. **Damson Madder JSON URL** — the `/en-us/` prefix is non-standard for Shopify. Confirm `damsonmadder.com/en-us/collections/new-in.json` returns valid JSON before relying on it.

---

## 11. MVP Build Order

1. `database.py` — set up SQLite schema
2. `shopify_scraper.py` — validate all 5 brand JSON endpoints return clean data
3. `link_builder.py` — build and manually validate one ShopMy link
4. `image_generator.py` — test annotation prompt on 3-5 products, tune until aesthetic is right
5. `pinterest_poster.py` — post one test pin manually via API
6. `orchestrator.py` — wire all modules together
7. Cron setup — schedule daily run
8. Monitor for 3 days — check logs, DB status, Pinterest board, ShopMy dashboard

---

*This document is the source of truth for the Claude Code implementation. Each module should be built and tested independently before wiring into the orchestrator.*