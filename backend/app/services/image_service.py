import base64
import io
import statistics
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:
    # Keep running for standard formats even if HEIF opener is unavailable.
    pass

from app.models import BBox


def _to_rgb_image(img: Image.Image) -> Image.Image:
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    return img.convert("RGB")


def normalize_uploaded_image(raw_bytes: bytes) -> tuple[bytes, int, int]:
    """Apply EXIF orientation first, convert to RGB JPEG, and return (bytes, width, height)."""
    with Image.open(io.BytesIO(raw_bytes)) as opened:
        transposed = ImageOps.exif_transpose(opened)
        rgb = _to_rgb_image(transposed)
        width, height = rgb.size
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=92, optimize=True)
        return buf.getvalue(), width, height


def make_ai_resized_b64(img_path: Path, max_side: int = 2048) -> str:
    """Create a sharp base64 JPEG resized so its longest edge is at most max_side pixels."""
    with Image.open(img_path) as img:
        rgb = _to_rgb_image(img)
        w, h = rgb.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            rgb = rgb.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=90, subsampling=0, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def _clamp(val: float, low: int = 0, high: int = 1000) -> int:
    return max(low, min(high, int(round(val))))


def normalize_bbox(
    raw_bbox: Any,
    coord_format: str = "auto",
    padding_ratio: float = 0.02,
) -> BBox:
    """
    Parse various AI/manual bounding box formats into normalized 0..1000 {x1,y1,x2,y2}.

    Falls back to full frame [0, 0, 1000, 1000] if missing or degenerate.
    """
    x1 = y1 = 0.0
    x2 = y2 = 1000.0
    parsed = False

    if isinstance(raw_bbox, BBox):
        x1, y1, x2, y2 = raw_bbox.x1, raw_bbox.y1, raw_bbox.x2, raw_bbox.y2
        parsed = True
    elif isinstance(raw_bbox, dict):
        if all(k in raw_bbox for k in ("x1", "y1", "x2", "y2")):
            x1 = float(raw_bbox["x1"])
            y1 = float(raw_bbox["y1"])
            x2 = float(raw_bbox["x2"])
            y2 = float(raw_bbox["y2"])
            parsed = True
        elif all(k in raw_bbox for k in ("ymin", "xmin", "ymax", "xmax")):
            y1 = float(raw_bbox["ymin"])
            x1 = float(raw_bbox["xmin"])
            y2 = float(raw_bbox["ymax"])
            x2 = float(raw_bbox["xmax"])
            parsed = True
    elif isinstance(raw_bbox, (list, tuple)) and len(raw_bbox) == 4:
        try:
            a, b, c, d = (float(v) for v in raw_bbox)
            if coord_format == "xy":
                x1, y1, x2, y2 = a, b, c, d
            else:
                # Gemini native box_2d and default list format use [ymin, xmin, ymax, xmax]
                y1, x1, y2, x2 = a, b, c, d
            parsed = True
        except (TypeError, ValueError):
            parsed = False

    if not parsed:
        return BBox(x1=0, y1=0, x2=1000, y2=1000)

    # Handle 0..1 normalized coordinates if a model returns unit floats
    if max(abs(x1), abs(y1), abs(x2), abs(y2)) <= 1.0 and max(x2, y2) > 0:
        x1, y1, x2, y2 = x1 * 1000.0, y1 * 1000.0, x2 * 1000.0, y2 * 1000.0

    if x1 > x2:
        x1, x2 = x2, x1
    if y1 > y2:
        y1, y2 = y2, y1

    bw = x2 - x1
    bh = y2 - y1
    if bw < 20 or bh < 20:
        return BBox(x1=0, y1=0, x2=1000, y2=1000)

    if padding_ratio > 0:
        pad_x = bw * padding_ratio
        pad_y = bh * padding_ratio
        x1 -= pad_x
        x2 += pad_x
        y1 -= pad_y
        y2 += pad_y

    return BBox(
        x1=_clamp(x1),
        y1=_clamp(y1),
        x2=_clamp(x2),
        y2=_clamp(y2),
    )


def _encode_high_quality_jpeg(img: Image.Image, max_side: int = 1400) -> bytes:
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, subsampling=0, optimize=True)
    return buf.getvalue()


def _sample_backdrop_color(img: Image.Image) -> tuple[int, int, int]:
    """Sample top/left/right 6px border strips; keep showroom tone if bright, else soft neutral."""
    w, h = img.size
    strip = min(6, max(1, min(w, h) // 10))
    samples: list[tuple[int, int, int]] = []
    step_x = max(1, w // 40)
    step_y = max(1, h // 40)

    for x in range(0, w, step_x):
        for y in range(0, strip):
            samples.append(img.getpixel((x, y)))
    for y in range(0, h, step_y):
        for x in range(0, strip):
            samples.append(img.getpixel((x, y)))
        for x in range(max(0, w - strip), w):
            samples.append(img.getpixel((x, y)))

    if not samples:
        return (246, 246, 244)
    med_r = int(statistics.median(p[0] for p in samples))
    med_g = int(statistics.median(p[1] for p in samples))
    med_b = int(statistics.median(p[2] for p in samples))
    lum = 0.299 * med_r + 0.587 * med_g + 0.114 * med_b
    return (med_r, med_g, med_b) if lum >= 165 else (246, 246, 244)


def crop_image(img_path: Path, bbox: BBox, rotation: int = 0) -> bytes:
    """Rotate (clockwise degrees: 0/90/180/270) and crop normalized 0..1000 bbox to JPEG bytes."""
    with Image.open(img_path) as opened:
        img = _to_rgb_image(opened)
        rot = rotation % 360
        if rot in (90, 180, 270):
            img = img.rotate(-rot, expand=True)

        w, h = img.size
        left = max(0, min(w - 1, int(round(bbox.x1 / 1000.0 * w))))
        top = max(0, min(h - 1, int(round(bbox.y1 / 1000.0 * h))))
        right = max(left + 1, min(w, int(round(bbox.x2 / 1000.0 * w))))
        bottom = max(top + 1, min(h, int(round(bbox.y2 / 1000.0 * h))))

        cropped = img.crop((left, top, right, bottom))
        return _encode_high_quality_jpeg(cropped)


def smart_crop_image(
    img_path: Path,
    bbox: BBox,
    text_bbox: Optional[BBox] = None,
    crop_mode: str = "auto_aspect",
    rotation: int = 0,
) -> bytes:
    """
    Crop product with aesthetic breathing room, avoiding floor handwriting (text_bbox),
    and naturally extending showroom background to 4:3 or 16:9 when requested.
    """
    with Image.open(img_path) as opened:
        img = _to_rgb_image(opened)
        rot = rotation % 360
        if rot in (90, 180, 270):
            img = img.rotate(-rot, expand=True)

        w, h = img.size
        x1 = max(0.0, min(float(w - 1), bbox.x1 / 1000.0 * w))
        y1 = max(0.0, min(float(h - 1), bbox.y1 / 1000.0 * h))
        x2 = max(x1 + 1.0, min(float(w), bbox.x2 / 1000.0 * w))
        y2 = max(y1 + 1.0, min(float(h), bbox.y2 / 1000.0 * h))

        bw = x2 - x1
        bh = y2 - y1

        max_y_allowed = float(h)
        if text_bbox is not None:
            ty1 = text_bbox.y1 / 1000.0 * h
            if ty1 > y1 + bh * 0.5:
                safe_limit = ty1 - max(4.0, bh * 0.02)
                if safe_limit >= y2 - bh * 0.03:
                    max_y_allowed = min(float(h), max(y2, safe_limit))

        pad_x = bw * 0.14
        pad_top = bh * 0.14
        pad_bottom = bh * 0.08

        ex1 = max(0.0, x1 - pad_x)
        ex2 = min(float(w), x2 + pad_x)
        ey1 = max(0.0, y1 - pad_top)
        ey2 = min(max_y_allowed, y2 + pad_bottom)

        if crop_mode == "free":
            rx1, ry1, rx2, ry2 = ex1, ey1, ex2, ey2
            target_ratio = None
        else:
            if crop_mode == "4:3":
                target_ratio = 4.0 / 3.0
            elif crop_mode == "16:9":
                target_ratio = 16.0 / 9.0
            else:
                target_ratio = 16.0 / 9.0 if (bw / bh) >= 1.45 else 4.0 / 3.0

            cw = max(1.0, ex2 - ex1)
            ch = max(1.0, ey2 - ey1)
            cx = (ex1 + ex2) / 2.0
            cy = (ey1 + ey2) / 2.0

            if (cw / ch) < target_ratio:
                need_w = ch * target_ratio
                rx1 = cx - need_w / 2.0
                rx2 = cx + need_w / 2.0
                if rx1 < 0.0:
                    shift = min(-rx1, 0.25 * cw)
                    rx1 += shift
                    rx2 += shift
                elif rx2 > w:
                    shift = min(rx2 - w, 0.25 * cw)
                    rx1 -= shift
                    rx2 -= shift
                rx1 = max(0.0, rx1)
                rx2 = min(float(w), rx2)
                ry1, ry2 = ey1, ey2
            else:
                need_h = cw / target_ratio
                ry1 = cy - need_h / 2.0
                ry2 = cy + need_h / 2.0
                if ry2 > max_y_allowed:
                    shift = min(ry2 - max_y_allowed, 0.35 * ch)
                    ry1 -= shift
                    ry2 -= shift
                elif ry1 < 0.0:
                    shift = min(-ry1, 0.35 * ch)
                    ry1 += shift
                    ry2 += shift
                ry1 = max(0.0, ry1)
                ry2 = min(max_y_allowed, ry2)
                rx1, rx2 = ex1, ex2

        left = max(0, min(w - 1, int(round(rx1))))
        top = max(0, min(h - 1, int(round(ry1))))
        right = max(left + 1, min(w, int(round(rx2))))
        bottom = max(top + 1, min(h, int(round(ry2))))

        cropped = img.crop((left, top, right, bottom))

        if target_ratio is not None:
            rw, rh = cropped.size
            actual_ratio = rw / float(rh)
            if abs(actual_ratio - target_ratio) / target_ratio > 0.01:
                if actual_ratio < target_ratio:
                    out_h = rh
                    out_w = max(rw, int(round(rh * target_ratio)))
                else:
                    out_w = rw
                    out_h = max(rh, int(round(rw / target_ratio)))
                bg_color = _sample_backdrop_color(cropped)
                canvas = Image.new("RGB", (out_w, out_h), bg_color)
                canvas.paste(cropped, ((out_w - rw) // 2, (out_h - rh) // 2))
                cropped = canvas

        return _encode_high_quality_jpeg(cropped)
