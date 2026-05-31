import os
from dotenv import load_dotenv

load_dotenv()

# API keys
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
REMOVEBG_API_KEY = os.getenv("REMOVEBG_API_KEY")
PINTEREST_ACCESS_TOKEN = os.getenv("PINTEREST_ACCESS_TOKEN")
SHOPMY_USERNAME = os.getenv("SHOPMY_USERNAME", "meredithheller")

# Pinterest
PINTEREST_BOARD_ID = os.getenv("PINTEREST_BOARD_ID", "YOUR_BOARD_ID")

# Brands
BRANDS = [
    {
        "name": "VRG GRL",
        "base_url": "https://www.vrggrl.com",
        "collection_slug": "new",
        "collection_json_url": "https://www.vrggrl.com/collections/new/products.json",
    },
    {
        "name": "Form",
        "base_url": "https://joinform.com",
        "collection_slug": "new-arrivals",
        "collection_json_url": "https://joinform.com/collections/new-arrivals/products.json",
    },
    {
        "name": "Faithfull The Brand",
        "base_url": "https://faithfullthebrand.com",
        "collection_slug": "new-arrivals",
        "collection_json_url": "https://faithfullthebrand.com/collections/new-arrivals/products.json",
    },
    {
        "name": "Splits59",
        "base_url": "https://www.splits59.com",
        "collection_slug": "new-arrivals-1",
        "collection_json_url": "https://www.splits59.com/collections/new-arrivals-1/products.json",
    },
    {
        "name": "Damson Madder",
        "base_url": "https://damsonmadder.com",
        "collection_slug": "new-in",
        "collection_json_url": "https://damsonmadder.com/collections/new-in/products.json",
    },
]

# Limits
MAX_PINS_PER_DAY = 20
MAX_PRODUCTS_PER_BRAND = 4

# Paths
IMAGE_OUTPUT_DIR = "output/images"
LOG_FILE = "logs/run.log"
DB_PATH = "data/products.db"

# ShopMy
SHOPMY_BASE_URL = "https://go.shopmy.us/ap/{username}?url={product_url}"

# Image annotation prompt
ANNOTATION_PROMPT = """
You are overlaying hand-drawn annotations onto an existing photo. Do not alter the photo in any way.

CRITICAL — do not break these rules:
- DO NOT modify, redraw, rerender, or change anything in the original photo.
- DO NOT alter the model's face, body, pose, skin, hair, or clothing in any way.
- DO NOT change the background, lighting, shadows, or colors.
- The photo underneath must remain completely untouched.
- You are ONLY adding red marker annotations on top, nothing else.

WHAT TO ADD:
- 2-3 short handwritten labels in vivid red, pointing to specific features of the garment.
- Each label has a simple hand-drawn curved arrow pointing to a detail.
- Text should look like a quick human scrawl — slightly messy, 2-4 words max.
  Examples: "breezy summer feel", "perfect pleats", "silky material"
- NO product name, brand name, price, or any other text.

Think of it as physically scribbling on a printed photo with a red Sharpie — the photo itself is unchanged.

Product: {product_title}
Brand: {brand_name}
"""
