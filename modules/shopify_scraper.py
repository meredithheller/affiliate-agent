import logging
import requests
from database import Database

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}


def scrape_brand(brand: dict, db: Database) -> list[dict]:
    """
    Fetch new arrivals from a Shopify brand's collection JSON endpoint.
    Returns a list of new product dicts (not yet seen in the DB).
    Each dict has keys: id (DB row), brand, product_id, title, product_url, image_url
    """
    url = f"{brand['collection_json_url']}?limit=20&sort_by=created-descending&page=1"
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.error(f"[{brand['name']}] Failed to fetch collection: {e}")
        return []

    data = response.json()
    products_raw = data.get("products", [])

    new_products = []
    for item in products_raw:
        product_id = str(item.get("id", ""))
        title = item.get("title", "").strip()
        handle = item.get("handle", "")
        images = item.get("images", [])

        if not product_id or not handle:
            continue

        image_url = images[0]["src"] if images else None
        if not image_url:
            logger.warning(f"[{brand['name']}] Skipping '{title}' — no image")
            continue

        product_url = f"{brand['base_url']}/products/{handle}"

        if db.product_exists(brand["name"], product_id):
            continue  # already processed

        row_id = db.insert_product(
            brand=brand["name"],
            product_id=product_id,
            title=title,
            product_url=product_url,
            image_url=image_url,
        )

        new_products.append({
            "id": row_id,
            "brand": brand["name"],
            "product_id": product_id,
            "title": title,
            "product_url": product_url,
            "image_url": image_url,
        })

    logger.info(f"[{brand['name']}] {len(new_products)} new product(s) found")
    return new_products
