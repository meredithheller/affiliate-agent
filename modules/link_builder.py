from urllib.parse import quote
from config import SHOPMY_USERNAME


def build_affiliate_link(product_url: str, username: str = SHOPMY_USERNAME) -> str:
    """
    Construct a ShopMy affiliate link for the given product URL.

    NOTE: Validate one link manually in your ShopMy dashboard before running at scale.
    Format: https://go.shopmy.us/ap/{username}?url={encoded_product_url}
    """
    encoded = quote(product_url, safe="")
    return f"https://go.shopmy.us/ap/{username}?url={encoded}"
