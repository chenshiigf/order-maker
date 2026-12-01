import io
from pathlib import Path

from PIL import Image

from app.models import BBox
from app.services.image_service import crop_image, normalize_bbox, normalize_uploaded_image, smart_crop_image


def _make_quadrant_image_with_exif6() -> bytes:
    """
    Create a pre-rotation image that, after EXIF orientation=6 (90° CW display),
    displays as:
      top-left = RED, top-right = GREEN
      bottom-left = BLUE, bottom-right = YELLOW
    """
    upright = Image.new("RGB", (200, 100))
    # Top-left (0..100, 0..50): RED
    upright.paste((220, 20, 20), (0, 0, 100, 50))
    # Top-right (100..200, 0..50): GREEN
    upright.paste((20, 200, 20), (100, 0, 200, 50))
    # Bottom-left (0..100, 50..100): BLUE
    upright.paste((20, 20, 220), (0, 50, 100, 100))
    # Bottom-right (100..200, 50..100): YELLOW
    upright.paste((230, 220, 20), (100, 50, 200, 100))

    # Rotate 90° CCW so applying EXIF=6 (90° CW) restores upright orientation
    stored = upright.rotate(90, expand=True)
    exif = stored.getexif()
    exif[0x0112] = 6  # Orientation: Rotate 90 CW

    buf = io.BytesIO()
    stored.save(buf, format="JPEG", exif=exif.tobytes(), quality=98)
    return buf.getvalue()


def test_exif_transpose_and_crop_gemini_box(tmp_path: Path):
    raw = _make_quadrant_image_with_exif6()
    norm_bytes, w, h = normalize_uploaded_image(raw)
    assert (w, h) == (200, 100)

    img_path = tmp_path / "norm.jpg"
    img_path.write_bytes(norm_bytes)

    # Gemini box_2d [ymin, xmin, ymax, xmax] targeting top-right GREEN quadrant
    bbox = normalize_bbox([50, 550, 450, 950], coord_format="gemini_yx", padding_ratio=0.0)
    cropped_bytes = crop_image(img_path, bbox)

    with Image.open(io.BytesIO(cropped_bytes)) as cropped:
        cw, ch = cropped.size
        r, g, b = cropped.getpixel((cw // 2, ch // 2))
        assert g > 150 and r < 80 and b < 80


def test_degenerate_bbox_fallback():
    assert normalize_bbox(None) == BBox(x1=0, y1=0, x2=1000, y2=1000)
    assert normalize_bbox([10, 10, 15, 15], coord_format="gemini_yx") == BBox(x1=0, y1=0, x2=1000, y2=1000)
    # Unit-normalized 0..1 coordinates
    bbox = normalize_bbox({"x1": 0.1, "y1": 0.2, "x2": 0.6, "y2": 0.8}, padding_ratio=0.0)
    assert bbox == BBox(x1=100, y1=200, x2=600, y2=800)


def test_smart_crop_aspect_ratios_and_text_avoidance(tmp_path: Path):
    # Create showroom light-gray image with a dark black handwriting strip below the product
    img = Image.new("RGB", (1000, 1000), (235, 235, 232))
    # Blue product at [300..700, 200..550]
    img.paste((40, 100, 210), (300, 200, 700, 550))
    # Dark black handwriting band at y=580..750
    img.paste((15, 15, 15), (320, 580, 680, 750))
    img_path = tmp_path / "showroom.jpg"
    img.save(img_path, format="JPEG", quality=95)

    product_box = BBox(x1=300, y1=200, x2=700, y2=550)
    text_box = BBox(x1=320, y1=580, x2=680, y2=750)

    # 1. Fixed 4:3 crop must achieve 4:3 ratio and NOT include the black handwriting strip
    bytes_43 = smart_crop_image(img_path, product_box, text_bbox=text_box, crop_mode="4:3")
    with Image.open(io.BytesIO(bytes_43)) as out43:
        w43, h43 = out43.size
        assert abs((w43 / h43) - (4 / 3)) < 0.03
        # Check bottom border pixels do not hit pure black handwriting
        bottom_px = out43.getpixel((w43 // 2, h43 - 3))
        assert min(bottom_px) > 120

    # 2. Fixed 16:9 crop must achieve 16:9 ratio
    bytes_169 = smart_crop_image(img_path, product_box, text_bbox=text_box, crop_mode="16:9")
    with Image.open(io.BytesIO(bytes_169)) as out169:
        w169, h169 = out169.size
        assert abs((w169 / h169) - (16 / 9)) < 0.03

    # 3. auto_aspect chooses 16:9 for wide multi-color horizontal group (bw/bh >= 1.45)
    wide_box = BBox(x1=100, y1=300, x2=900, y2=600)
    bytes_auto_wide = smart_crop_image(img_path, wide_box, crop_mode="auto_aspect")
    with Image.open(io.BytesIO(bytes_auto_wide)) as out_w:
        assert abs((out_w.size[0] / out_w.size[1]) - (16 / 9)) < 0.03
