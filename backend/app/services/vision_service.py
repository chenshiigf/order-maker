import asyncio
import json
import re
import uuid
from pathlib import Path
from typing import Any, Literal, Optional

import httpx
from fastapi import HTTPException

from app.config import Settings
from app.models import BBox, PhotoMeta
from app.services.image_service import make_ai_resized_b64, normalize_bbox

_NUMBER_RE = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?")


def parse_number(val: Any) -> Optional[float]:
    """Extract a clean float from messy values like '¥12.50', '24pcs/箱', '0.085m³'."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip()
    if not text:
        return None
    match = _NUMBER_RE.search(text)
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None


def extract_json_payload(raw_text: str) -> list[dict]:
    """Parse AI response text (with optional markdown code fences) into a list of item dicts."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("内容为空，请粘贴 AI 返回的 JSON")

    # Strip markdown code block fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    def _try_loads(candidate: str) -> Any:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            # Remove trailing commas before } or ]
            cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
            return json.loads(cleaned)

    parsed: Any = None
    try:
        parsed = _try_loads(text)
    except json.JSONDecodeError:
        # Locate outermost {...} or [...]
        obj_start, obj_end = text.find("{"), text.rfind("}")
        arr_start, arr_end = text.find("["), text.rfind("]")
        candidates: list[str] = []
        if arr_start != -1 and arr_end > arr_start:
            candidates.append(text[arr_start : arr_end + 1])
        if obj_start != -1 and obj_end > obj_start:
            candidates.append(text[obj_start : obj_end + 1])
        for cand in candidates:
            try:
                parsed = _try_loads(cand)
                break
            except json.JSONDecodeError:
                continue
        if parsed is None:
            raise ValueError("未能解析出合法 JSON，请确认复制了完整的 JSON 代码块")

    if isinstance(parsed, dict):
        items = parsed.get("items") or parsed.get("products") or parsed.get("data")
        if isinstance(items, list):
            return [x for x in items if isinstance(x, dict)]
        # Single-item object fallback
        if any(k in parsed for k in ("price", "ctns", "pcs_per_ctn", "item_no", "box_2d", "bbox")):
            return [parsed]
        raise ValueError("JSON 中缺少 items 数组")

    if isinstance(parsed, list):
        return [x for x in parsed if isinstance(x, dict)]

    raise ValueError("JSON 根节点必须是对象或数组")


def _match_photo(raw_item: dict, photos: list[PhotoMeta]) -> Optional[PhotoMeta]:
    if not photos:
        return None
    idx_val = raw_item.get("photo_index")
    if idx_val is None:
        idx_val = raw_item.get("image_index")
    if idx_val is not None:
        num = parse_number(idx_val)
        if num is not None:
            idx = int(round(num))
            for p in photos:
                if p.photo_index == idx:
                    return p

    fname = str(raw_item.get("filename") or raw_item.get("image_name") or "").strip().lower()
    if fname:
        for p in photos:
            if p.filename.lower() == fname or fname in p.filename.lower():
                return p

    if len(photos) == 1:
        return photos[0]
    return None


def _positive_or_none(val: Any) -> Optional[float]:
    num = parse_number(val)
    if num is None or num <= 0:
        return None
    return num


def _normalize_item_no(val: Any) -> str:
    text = str(val or "").strip()
    if not text:
        return ""
    return re.sub(r"\s*-\s*", "-", text).upper()


def _parse_optional_bbox(raw_box: Any, coord_format: str = "gemini_yx") -> Optional[BBox]:
    if raw_box is None:
        return None
    box = normalize_bbox(raw_box, coord_format=coord_format, padding_ratio=0.0)
    if box == BBox(x1=0, y1=0, x2=1000, y2=1000) and not (
        isinstance(raw_box, (list, tuple)) and list(raw_box) == [0, 0, 1000, 1000]
    ):
        return None
    return box


def _pick_primary_per_photo(items: list[dict]) -> list[dict]:
    """Keep strictly 1 primary centered product per photo_id; preserve unmatched items."""
    by_photo: dict[str, list[dict]] = {}
    unmatched: list[dict] = []
    for item in items:
        pid = item.get("photo_id")
        if not pid:
            unmatched.append(item)
            continue
        by_photo.setdefault(pid, []).append(item)

    def _center_rank(item: dict) -> float:
        b: BBox = item["bbox"]
        cx = (b.x1 + b.x2) / 2.0
        cy = (b.y1 + b.y2) / 2.0
        dist = (cx - 500.0) ** 2 + (cy - 480.0) ** 2
        # Prefer complete centered items that include ctns over edge fragments
        if item.get("ctns") is not None:
            dist -= 15000.0
        return dist

    chosen = [min(group, key=_center_rank) for group in by_photo.values()]
    combined = chosen + unmatched
    combined.sort(key=lambda item: (item["photo_index"] if item["photo_index"] is not None else 999999, item["bbox"].x1))
    return combined


def parse_ai_items(
    raw_text: str,
    photos: list[PhotoMeta],
    coord_format: str = "auto",
) -> tuple[list[dict], list[str]]:
    """
    Convert raw AI JSON into normalized product items (strictly 1 primary item per photo).
    """
    raw_items = extract_json_payload(raw_text)
    results: list[dict] = []
    warnings: list[str] = []

    for i, raw in enumerate(raw_items, start=1):
        photo = _match_photo(raw, photos)
        if photo is None and photos:
            warnings.append(f"第 {i} 条商品未匹配到照片编号（photo_index），已保留数据但未裁剪图片")

        fmt = coord_format if coord_format != "auto" else "auto"
        if "box_2d" in raw and raw["box_2d"] is not None:
            bbox: BBox = normalize_bbox(raw["box_2d"], coord_format="gemini_yx", padding_ratio=0.0)
        elif "bbox" in raw and raw["bbox"] is not None:
            bbox = normalize_bbox(raw["bbox"], coord_format=fmt, padding_ratio=0.0)
        else:
            bbox = BBox(x1=0, y1=0, x2=1000, y2=1000)

        text_bbox: Optional[BBox] = None
        if raw.get("text_box_2d") is not None:
            text_bbox = _parse_optional_bbox(raw["text_box_2d"], coord_format="gemini_yx")
        elif raw.get("text_bbox") is not None:
            text_bbox = _parse_optional_bbox(raw["text_bbox"], coord_format=fmt)

        unit_raw = str(raw.get("unit") or "").strip().lower()
        results.append(
            {
                "id": uuid.uuid4().hex[:12],
                "photo_id": photo.photo_id if photo else None,
                "photo_index": photo.photo_index if photo else None,
                "bbox": bbox,
                "text_bbox": text_bbox,
                "raw_label": str(raw.get("raw_label") or "").strip(),
                "rotation": 0,
                "item_no": _normalize_item_no(raw.get("item_no")),
                "size": str(raw.get("size") or "").strip(),
                "ctns": _positive_or_none(raw.get("ctns")),
                "pcs_per_ctn": _positive_or_none(raw.get("pcs_per_ctn")),
                "unit": unit_raw or "pcs",
                "price": _positive_or_none(raw.get("price")),
                "cbm": _positive_or_none(raw.get("cbm")),
                "weight": _positive_or_none(raw.get("weight")),
            }
        )

    return _pick_primary_per_photo(results), warnings


def build_prompt(
    photos: list[PhotoMeta],
    target: Literal["gemini", "chatgpt"] = "gemini",
    single_object: bool = False,
) -> str:
    """Build a concise 1-photo-1-primary-product prompt encoding floor handwriting rules and anti-hallucination."""
    photo_list = "\n".join(f"- 图{p.photo_index}: {p.filename}" for p in photos) or "- 图1: 当前上传照片"

    if target == "gemini":
        box_spec = (
            '      "box_2d": [ymin, xmin, ymax, xmax],\n'
            '      "text_box_2d": [ymin, xmin, ymax, xmax],'
        )
        coord_hint = "box_2d 为商品实物框 [ymin, xmin, ymax, xmax]（0~1000整数，只框实物，严禁包含地上黑字）；text_box_2d 为紧贴其下方对应的手写标注框（无字填 null）。"
    else:
        box_spec = (
            '      "bbox": {"x1": 0, "y1": 0, "x2": 1000, "y2": 1000},\n'
            '      "text_bbox": {"x1": 0, "y1": 0, "x2": 1000, "y2": 1000},'
        )
        coord_hint = "bbox 为商品实物框 {x1,y1,x2,y2}（0~1000整数，只框实物，严禁包含地上黑字）；text_bbox 为紧贴其下方对应的手写标注框（无字填 null）。"

    if single_object:
        json_block = f"""{{
  "photo_index": {photos[0].photo_index if photos else 1},
{box_spec}
  "raw_label": "",
  "item_no": null,
  "size": null,
  "ctns": null,
  "pcs_per_ctn": null,
  "unit": "pcs",
  "price": null,
  "cbm": null,
  "weight": null
}}"""
    else:
        json_block = f"""{{
  "items": [
    {{
      "photo_index": 1,
{box_spec}
      "raw_label": "",
      "item_no": null,
      "size": null,
      "ctns": null,
      "pcs_per_ctn": null,
      "unit": "pcs",
      "price": null,
      "cbm": null,
      "weight": null
    }}
  ]
}}"""

    return f"""你是一位极其严谨的陶瓷/家居工艺品外贸制单专家。我将发给你 {max(1, len(photos))} 张展厅地面实拍照片：
{photo_list}

【一、核心铁律：一图只认中心 1 个主商品】
1. 每张照片只输出位于画面中下方**正中心、前景最突出且标注完整的那 1 件主商品**（每张 photo_index 严格只输出 1 条记录）。
2. 左右边缘邻居（哪怕只缺部分字）、上方远景后排商品、顶部货架摆件，**全部直接忽略**！
3. 如果中心位置摆着同一款式的多个颜色/花色（如 2 个花瓶、3 个猫碗、4 个蛋杯）且共用下方**同一组**手写字，合为这 **1 条记录**，box_2d 把这一组整体框在一起。

【二、现场地上 3 种手写标注写法（务必严格套用）】
- 写法 A（箱数×装箱数+货号）：例如 `2X 48ps / M26-1`、`2X 12set / M26-10`、`4x8pcs / M26-93`
  -> 乘号左边固定是箱数 ctns，右边固定是装箱数 pcs_per_ctn（如 `4x8pcs` 是 ctns=4, pcs_per_ctn=8，**严禁自己相乘算出 32！**）；`ps`/`pcs` 记 unit="pcs"，`set` 记 unit="set"。
- 写法 B（尺寸 + 装箱数 + 单价 + 画圈数字）：例如 `10.5x2.5cm` / `96pcs` / `¥4.2` / `②`（或 `48pcs / ¥4.8 / ①`）
  -> `...cm` 是尺寸 size；`...pcs` 是装箱数 pcs_per_ctn；`¥` 后面是单价 price；**画圆圈的大数字（如 ① ② ③ ④）固定是箱数 ctns**。
- 写法 C（含税报价写法）：例如 `¥: 9.6 (13%)` / `13x22cm` / `18pcs / 0.079` / `MOQ: 10CTN`
  -> `¥:` 后是单价 price=9.6（忽略括号内 `13%`）；`13x22cm` 是 size；斜杠前 `18` 是 pcs_per_ctn，斜杠后 `0.079` 是体积 cbm；`MOQ: 10CTN` 的 `10` 记为 ctns。

【三、空间隔离与零胡编铁律】
4. 先定位中心商品 `box_2d` 和紧贴其下方的专属标注 `text_box_2d`，再原样抄写进 `raw_label`，最后**只能从该条 raw_label 提取数值**，绝不把旁边或后排其他商品的数字串过来！
5. **没写出来的字段一律返回 null（字符串填 ""），严禁猜测、严禁填 0、严禁把货号数字或装箱数抄进单价/体积/重量！**
6. 货号统一大写（如 M26-14），注意区分手写 2 与 Z；mix 等字样无需写入任何数值栏。
7. {coord_hint}

【四、输出 JSON 格式（严禁输出多余解释）】
```json
{json_block}
```"""


_GEMINI_SINGLE_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "photo_index": {"type": "integer"},
        "box_2d": {"type": "array", "items": {"type": "integer"}},
        "text_box_2d": {"type": ["array", "null"], "items": {"type": "integer"}},
        "raw_label": {"type": ["string", "null"]},
        "item_no": {"type": ["string", "null"]},
        "size": {"type": ["string", "null"]},
        "ctns": {"type": ["number", "null"]},
        "pcs_per_ctn": {"type": ["number", "null"]},
        "unit": {"type": ["string", "null"]},
        "price": {"type": ["number", "null"]},
        "cbm": {"type": ["number", "null"]},
        "weight": {"type": ["number", "null"]},
    },
    "required": ["photo_index", "box_2d"],
}


def _extract_interaction_text(data: dict) -> str:
    """Extract final model text output from Gemini Interactions API JSON response."""
    output_text = data.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    chunks: list[str] = []
    for step in data.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        for part in step.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "text":
                txt = part.get("text")
                if isinstance(txt, str) and txt:
                    chunks.append(txt)
    result = "".join(chunks).strip()
    if not result:
        raise ValueError("Gemini Interactions 返回中未包含文本输出")
    return result


_RETRY_DELAY_SEC = 2.0
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


async def _post_json_with_retry(
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout: float,
    label: str,
    config_hint: str,
) -> httpx.Response:
    """POST JSON payload and retry once after a short delay on transient network or 5xx/429 errors."""
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, headers=headers, json=body)
        except httpx.HTTPError as exc:
            if attempt == 0:
                await asyncio.sleep(_RETRY_DELAY_SEC)
                continue
            raise HTTPException(
                status_code=502,
                detail=f"{label} 网络连接失败 ({exc.__class__.__name__})，请检查网络或 {config_hint}",
            )
        if resp.status_code in _RETRYABLE_STATUS_CODES and attempt == 0:
            await asyncio.sleep(_RETRY_DELAY_SEC)
            continue
        return resp
    raise AssertionError("unreachable")


async def recognize_photo_via_api(
    img_path: Path,
    photo: PhotoMeta,
    settings: Settings,
) -> tuple[list[dict], list[str]]:
    """Call Mock, Gemini Interactions API, or OpenAI-compatible Vision API for a single primary product."""
    if settings.mock_ai:
        mock_payload = json.dumps(
            {
                "photo_index": photo.photo_index,
                "item_no": f"66259-{photo.photo_index}",
                "size": "32*22*18cm",
                "ctns": 5,
                "pcs_per_ctn": 24,
                "unit": "pcs",
                "price": 12.5,
                "cbm": 0.045,
                "weight": 8.2,
                "box_2d": [150, 220, 620, 780],
                "text_box_2d": [650, 260, 860, 740],
                "raw_label": "5x24pcs",
            },
            ensure_ascii=False,
        )
        return parse_ai_items(mock_payload, [photo], coord_format="gemini_yx")

    img_b64 = make_ai_resized_b64(img_path, max_side=2048)

    if settings.gemini_api_key:
        prompt = build_prompt([photo], target="gemini", single_object=True)
        base_url = (settings.gemini_base_url or "https://generativelanguage.googleapis.com").strip().rstrip("/")
        url = f"{base_url}/v1beta/interactions"
        body = {
            "model": settings.gemini_model,
            "store": False,
            "input": [
                {"type": "text", "text": prompt},
                {"type": "image", "data": img_b64, "mime_type": "image/jpeg"},
            ],
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": _GEMINI_SINGLE_ITEM_SCHEMA,
            },
        }
        headers = {
            "x-goog-api-key": settings.gemini_api_key,
            "Content-Type": "application/json",
        }
        resp = await _post_json_with_retry(
            url,
            headers,
            body,
            timeout=90.0,
            label="Gemini API",
            config_hint="GEMINI_BASE_URL",
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"Gemini API 请求失败 ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        try:
            text = _extract_interaction_text(data)
            return parse_ai_items(text, [photo], coord_format="gemini_yx")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"AI 返回解析失败: {exc}")

    if settings.openai_api_key:
        prompt = build_prompt([photo], target="chatgpt", single_object=True)
        url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
        body = {
            "model": settings.openai_model,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                    ],
                }
            ],
        }
        headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
        resp = await _post_json_with_retry(
            url,
            headers,
            body,
            timeout=60.0,
            label="OpenAI 兼容接口",
            config_hint="OPENAI_BASE_URL",
        )
        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"OpenAI 兼容接口请求失败 ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"]
            return parse_ai_items(text, [photo], coord_format="auto")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=502, detail=f"AI 返回解析失败: {exc}")

    raise HTTPException(
        status_code=400,
        detail="未配置 API Key，请使用默认的「订阅接力模式」，或在 .env 中配置 GEMINI_API_KEY / OPENAI_API_KEY",
    )
