import base64
import logging
from pathlib import Path

import requests

from config import PINTEREST_ACCESS_TOKEN, PINTEREST_BOARD_ID

logger = logging.getLogger(__name__)

PINTEREST_API_BASE = "https://api.pinterest.com/v5"


def build_pin_description(product: dict) -> str:
    return (
        f"New arrival from {product['brand']} \u2728 "
        f"Shop {product['title']} via the link \u2014 "
        f"affiliate link, I may earn a small commission."
    )


def post_pin(product: dict, image_path: str) -> str:
    """
    Upload a pin to Pinterest via API v5.
    Returns the Pinterest pin ID string.
    Raises on failure.

    product dict must have keys: title, brand, affiliate_url
    """
    image_bytes = Path(image_path).read_bytes()
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")

    payload = {
        "board_id": PINTEREST_BOARD_ID,
        "title": f"{product['title']} \u2014 {product['brand']}",
        "description": build_pin_description(product),
        "link": product["affiliate_url"],
        "media_source": {
            "source_type": "image_base64",
            "content_type": "image/png",
            "data": image_b64,
        },
    }

    headers = {
        "Authorization": f"Bearer {PINTEREST_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }

    response = requests.post(
        f"{PINTEREST_API_BASE}/pins",
        json=payload,
        headers=headers,
        timeout=30,
    )

    if response.status_code in (200, 201):
        pin_data = response.json()
        pin_id = pin_data.get("id", "")
        logger.info(f"Pin created: {pin_id} | {product['title']}")
        return pin_id
    else:
        raise RuntimeError(
            f"Pinterest API error {response.status_code}: {response.text[:300]}"
        )
