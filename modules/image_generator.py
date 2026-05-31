import base64
import json
import logging
import math
import random
from datetime import date
from pathlib import Path

import requests
from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont

from config import IMAGE_OUTPUT_DIR, OPENAI_API_KEY, REMOVEBG_API_KEY

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}

FONT_PATH = "assets/Caveat-Bold.ttf"


def _remove_background(image_url: str, dest_path: Path) -> Path | None:
    try:
        response = requests.post(
            "https://api.remove.bg/v1.0/removebg",
            data={"image_url": image_url, "size": "auto"},
            headers={"X-Api-Key": REMOVEBG_API_KEY},
            timeout=30,
        )
        if response.status_code == 200:
            dest_path.write_bytes(response.content)
            logger.info(f"Background removed: {dest_path}")
            return dest_path
        else:
            logger.warning(f"Remove.bg failed ({response.status_code}): {response.text[:200]}")
            return None
    except Exception as e:
        logger.warning(f"Remove.bg error: {e}")
        return None


def _download_image(image_url: str, dest_path: Path) -> Path | None:
    try:
        r = requests.get(image_url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        dest_path.write_bytes(r.content)
        return dest_path
    except Exception as e:
        logger.warning(f"Image download failed: {e}")
        return None


GRID_COLS = 4
GRID_ROWS = 6


def _make_grid_image(image_path: Path) -> tuple[str, int, int]:
    """
    Overlay a labeled grid on the image and return it as a base64 string.
    Grid cells are labeled col(1-4) x row(1-6).
    Returns (base64_string, img_width, img_height).
    """
    img = Image.open(image_path).convert("RGB")
    w, h = img.size
    grid_img = img.copy()
    draw = ImageDraw.Draw(grid_img)

    cell_w = w / GRID_COLS
    cell_h = h / GRID_ROWS

    try:
        label_font = ImageFont.truetype(FONT_PATH, size=max(16, w // 35))
    except Exception:
        label_font = ImageFont.load_default()

    # Draw grid lines
    for col in range(1, GRID_COLS):
        x = int(col * cell_w)
        draw.line([(x, 0), (x, h)], fill=(255, 0, 0, 120), width=1)
    for row in range(1, GRID_ROWS):
        y = int(row * cell_h)
        draw.line([(0, y), (w, y)], fill=(255, 0, 0, 120), width=1)

    # Label each cell center
    for row in range(GRID_ROWS):
        for col in range(GRID_COLS):
            cx = int((col + 0.5) * cell_w)
            cy = int((row + 0.5) * cell_h)
            label = f"c{col+1}r{row+1}"
            draw.text((cx - 15, cy - 8), label, font=label_font, fill=(255, 0, 0))

    import io
    buf = io.BytesIO()
    grid_img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("utf-8"), w, h


def _get_annotations(image_path: Path, product_title: str, brand_name: str) -> list[dict]:
    """
    Send GPT-4o a grid-labeled version of the image so it can precisely identify
    which cell each annotation feature is in.
    Returns a list of dicts: [{text, x, y}, ...] where x/y are 0.0-1.0 fractions.
    """
    client = OpenAI(api_key=OPENAI_API_KEY)
    grid_b64, img_w, img_h = _make_grid_image(image_path)

    prompt = f"""You are annotating a fashion product photo for Pinterest.

The image has a {GRID_COLS}-column x {GRID_ROWS}-row grid overlay. Each cell is labeled "c{{col}}r{{row}}" (e.g. c2r3 = column 2, row 3).

Product: {product_title}
Brand: {brand_name}

Identify 2-3 interesting garment features to annotate (fabric, cut, seams, details, etc).
For each, use the grid label to specify exactly which cell the feature is located in.

Respond ONLY with a JSON array. Each item must have:
- "text": short label, 2-4 words max (e.g. "perfect pleats", "silky drape")
- "cell": the grid cell label where the feature is (e.g. "c2r3")

Example:
[
  {{"text": "open neckline", "cell": "c2r1"}},
  {{"text": "flowy hem", "cell": "c3r5"}},
  {{"text": "wide sleeves", "cell": "c1r3"}}
]"""

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{grid_b64}"}},
                ],
            }
        ],
        max_tokens=300,
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    items = json.loads(raw.strip())

    # Convert grid cells to x/y fractions
    annotations = []
    for item in items:
        cell = item.get("cell", "c2r3")
        try:
            col = int(cell[1]) - 1
            row = int(cell[3]) - 1
        except (IndexError, ValueError):
            col, row = 1, 2
        x = (col + 0.5) / GRID_COLS
        y = (row + 0.5) / GRID_ROWS
        annotations.append({"text": item["text"], "x": x, "y": y})

    logger.info(f"Annotations from GPT-4o: {annotations}")
    return annotations


def _draw_annotations(image_path: Path, annotations: list[dict], output_path: Path) -> Path:
    """
    Draw red marker-style annotations with curved arrows onto the image using Pillow.
    The original photo is never modified — annotations are composited on top.
    """
    img = Image.open(image_path).convert("RGBA")
    w, h = img.size

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    try:
        font_large = ImageFont.truetype(FONT_PATH, size=max(28, w // 22))
        font_small = ImageFont.truetype(FONT_PATH, size=max(22, w // 28))
    except Exception:
        font_large = ImageFont.load_default()
        font_small = font_large

    red = (220, 30, 30, 230)

    m = int(w * 0.04)

    for i, ann in enumerate(annotations):
        tip_x = int(ann["x"] * w)
        tip_y = int(ann["y"] * h)
        text = ann["text"]
        font = font_large if i == 0 else font_small

        bbox = draw.textbbox((0, 0), text, font=font)
        txt_w = bbox[2] - bbox[0]
        txt_h = bbox[3] - bbox[1]

        # Variant A: label on the left or right side at the feature's height
        if ann["x"] <= 0.5:
            label_x = m
            arrow_sx = label_x + txt_w
        else:
            label_x = w - txt_w - m
            arrow_sx = label_x

        label_y = max(m, min(h - txt_h - m, tip_y - txt_h // 2))
        arrow_sy = label_y + txt_h // 2

        # Slight random rotation for hand-drawn feel
        angle = random.uniform(-10, 10)
        pad = 6
        txt_img = Image.new("RGBA", (txt_w + pad * 2, txt_h + pad * 2), (0, 0, 0, 0))
        txt_draw = ImageDraw.Draw(txt_img)
        txt_draw.text((pad, pad), text, font=font, fill=red)
        txt_img = txt_img.rotate(angle, expand=True)
        overlay.paste(txt_img, (label_x, label_y), txt_img)

        _draw_curved_arrow(draw, arrow_sx, arrow_sy, tip_x, tip_y, red)

    result = Image.alpha_composite(img, overlay).convert("RGB")
    result.save(output_path, "PNG")
    logger.info(f"Annotated image saved: {output_path}")
    return output_path


def _draw_curved_arrow(draw, x0, y0, x1, y1, color):
    """Draw a simple curved arrow from (x0,y0) to (x1,y1)."""
    # Control point for quadratic bezier curve
    mid_x = (x0 + x1) / 2 + random.randint(-40, 40)
    mid_y = (y0 + y1) / 2 + random.randint(-40, 40)

    points = []
    steps = 20
    for t_step in range(steps + 1):
        t = t_step / steps
        px = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * mid_x + t ** 2 * x1
        py = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * mid_y + t ** 2 * y1
        points.append((px, py))

    # Draw the curve with thick lines
    for j in range(len(points) - 1):
        draw.line([points[j], points[j + 1]], fill=color, width=3)

    # Arrowhead at tip
    if len(points) >= 2:
        dx = points[-1][0] - points[-2][0]
        dy = points[-1][1] - points[-2][1]
        angle = math.atan2(dy, dx)
        arrow_len = 14
        arrow_angle = 0.5
        ax1 = x1 - arrow_len * math.cos(angle - arrow_angle)
        ay1 = y1 - arrow_len * math.sin(angle - arrow_angle)
        ax2 = x1 - arrow_len * math.cos(angle + arrow_angle)
        ay2 = y1 - arrow_len * math.sin(angle + arrow_angle)
        draw.polygon([(x1, y1), (ax1, ay1), (ax2, ay2)], fill=color)


def generate_image(product: dict) -> str:
    """
    Full pipeline: background removal + GPT-4o annotation suggestions + Pillow overlay.
    Returns local path to the final annotated image.
    """
    brand_slug = product["brand"].lower().replace(" ", "_")
    today = date.today().isoformat()
    out_dir = Path(IMAGE_OUTPUT_DIR) / brand_slug / today
    out_dir.mkdir(parents=True, exist_ok=True)

    original_path = out_dir / f"{product['product_id']}_original.jpg"
    final_path = out_dir / f"{product['product_id']}.png"

    # Step A: Download original full-res image (used as the annotation base)
    source_image = _download_image(product["image_url"], original_path)
    if source_image is None:
        raise RuntimeError(f"Could not download image for product {product['product_id']}")

    # Step B: Ask GPT-4o what to annotate
    annotations = _get_annotations(source_image, product["title"], product["brand"])

    # Step C: Draw annotations with Pillow (photo is never touched by a generative model)
    _draw_annotations(source_image, annotations, final_path)

    # Cleanup temp files
    if original_path.exists():
        original_path.unlink()

    return str(final_path)
