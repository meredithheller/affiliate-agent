import logging
import time

from config import BRANDS, DB_PATH, LOG_FILE, MAX_PINS_PER_DAY, MAX_PRODUCTS_PER_BRAND
from database import Database
from modules.image_generator import generate_image
from modules.link_builder import build_affiliate_link
from modules.pinterest_poster import post_pin
from modules.shopify_scraper import scrape_brand


def setup_logging():
    import os
    os.makedirs("logs", exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE),
            logging.StreamHandler(),
        ],
    )


def run():
    setup_logging()
    logger = logging.getLogger(__name__)
    logger.info("=== Affiliate bot run started ===")

    db = Database(DB_PATH)
    total_posted = 0

    for brand in BRANDS:
        if total_posted >= MAX_PINS_PER_DAY:
            logger.info("Daily pin limit reached, stopping.")
            break

        # Step 1: Scrape
        products = scrape_brand(brand, db)
        logger.info(f"{brand['name']}: {len(products)} new product(s) found")

        for product in products[:MAX_PRODUCTS_PER_BRAND]:
            if total_posted >= MAX_PINS_PER_DAY:
                break

            try:
                # Step 2: Build affiliate link
                affiliate_url = build_affiliate_link(product["product_url"])
                product["affiliate_url"] = affiliate_url
                db.update_status(product["id"], "scraped", affiliate_url=affiliate_url)

                # Step 3: Generate image
                image_path = generate_image(product)
                db.update_status(product["id"], "image_ready", image_path=image_path)

                # Step 4: Post to Pinterest
                pin_id = post_pin(product, image_path)
                db.update_status(product["id"], "posted", pin_id=pin_id)

                total_posted += 1
                logger.info(f"Posted ({total_posted}/{MAX_PINS_PER_DAY}): {product['title']} [{brand['name']}]")

                time.sleep(30)  # Rate limit buffer between pins

            except Exception as e:
                db.update_status(product["id"], "failed")
                logger.error(f"Failed: {product['title']} [{brand['name']}] — {e}")
                continue

    logger.info(f"=== Run complete. {total_posted} pin(s) posted. ===")


if __name__ == "__main__":
    run()
