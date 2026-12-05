import asyncio
import httpx
import pytest
from fastapi import HTTPException
from PIL import Image

from app.config import Settings
from app.models import BBox, PhotoMeta
from app.services import vision_service
from app.services.vision_service import (
    _extract_interaction_text,
    build_prompt,
    parse_ai_items,
    parse_number,
    recognize_photo_via_api,
)


def _photos() -> list[PhotoMeta]:
    return [
        PhotoMeta(photo_id="a" * 32, photo_index=1, filename="booth1.jpg", width=800, height=600, url="/u/1"),
        PhotoMeta(photo_id="b" * 32, photo_index=2, filename="booth2.jpg", width=800, height=600, url="/u/2"),
    ]


def test_parse_number_messy_strings():
    assert parse_number("¥12.50") == 12.5
    assert parse_number("24个/箱") == 24.0
    assert parse_number("1,200 pcs") == 1200.0
    assert parse_number("0.085m³") == 0.085
    assert parse_number("无") is None


def test_parse_gemini_fenced_json_picks_primary_centered_item():
    raw = """
好的，已为你识别照片中的商品信息：
```json
{
  "items": [
    {
      "photo_index": 1,
      "item_no": "EDGE-01",
      "pcs_per_ctn": 96,
      "price": 4.2,
      "box_2d": [200, 10, 550, 180]
    },
    {
      "photo_index": 1,
      "item_no": "XM-01",
      "size": "30*20*15cm",
      "ctns": "5箱",
      "pcs_per_ctn": "24pcs",
      "price": "￥12.80",
      "cbm": "0.045",
      "box_2d": [150, 250, 600, 750]
    }
  ]
}
```
"""
    items, warnings = parse_ai_items(raw, _photos())
    assert warnings == []
    assert len(items) == 1
    assert items[0]["photo_id"] == "a" * 32
    assert items[0]["item_no"] == "XM-01"
    assert items[0]["ctns"] == 5.0
    assert items[0]["pcs_per_ctn"] == 24.0
    assert items[0]["price"] == 12.8
    assert items[0]["unit"] == "pcs"
    assert items[0]["bbox"] == BBox(x1=250, y1=150, x2=750, y2=600)


def test_parse_single_object_response():
    raw = """
{
  "photo_index": 1,
  "item_no": "M26-1",
  "ctns": 2,
  "pcs_per_ctn": 48,
  "price": null,
  "box_2d": [120, 220, 620, 780]
}
"""
    items, warnings = parse_ai_items(raw, _photos())
    assert warnings == []
    assert len(items) == 1
    assert items[0]["item_no"] == "M26-1"
    assert items[0]["ctns"] == 2.0
    assert items[0]["price"] is None


def test_parse_chatgpt_xy_array_format():
    raw = """
[
  {
    "photo_index": 2,
    "item_no": "CG-99",
    "ctns": 3,
    "pcs_per_ctn": 36,
    "price": 8.2,
    "bbox": {"x1": 100, "y1": 200, "x2": 500, "y2": 700}
  }
]
"""
    items, warnings = parse_ai_items(raw, _photos())
    assert warnings == []
    assert len(items) == 1
    assert items[0]["photo_id"] == "b" * 32
    assert items[0]["price"] == 8.2
    assert items[0]["bbox"].x1 <= 100 and items[0]["bbox"].x2 >= 500


def test_build_prompt_targets():
    photos = _photos()
    p_gem = build_prompt(photos, target="gemini")
    p_single = build_prompt([photos[0]], target="gemini", single_object=True)
    p_gpt = build_prompt(photos, target="chatgpt")
    assert "box_2d" in p_gem
    assert "text_box_2d" in p_gem
    assert '"items"' in p_gem
    assert '"items"' not in p_single
    assert "bbox" in p_gpt
    assert "图1: booth1.jpg" in p_gem


def test_zero_hallucination_normalization_and_sorting():
    raw = """
{
  "items": [
    {
      "photo_index": 2,
      "item_no": "m26 - 14",
      "ctns": 2,
      "pcs_per_ctn": 36,
      "price": 0,
      "cbm": 0,
      "weight": 0,
      "box_2d": [200, 300, 550, 700],
      "text_box_2d": [580, 320, 740, 680],
      "raw_label": "2x36pcs m26-14"
    },
    {
      "photo_index": 1,
      "item_no": "m26-1",
      "ctns": 2,
      "pcs_per_ctn": 48,
      "box_2d": [200, 250, 550, 750]
    }
  ]
}
"""
    items, warnings = parse_ai_items(raw, _photos())
    assert warnings == []
    # Sorted by photo_index asc
    assert [(i["photo_index"], i["item_no"]) for i in items] == [
        (1, "M26-1"),
        (2, "M26-14"),
    ]
    assert items[1]["price"] is None
    assert items[1]["cbm"] is None
    assert items[1]["weight"] is None
    assert items[1]["text_bbox"] == BBox(x1=320, y1=580, x2=680, y2=740)
    assert items[1]["raw_label"] == "2x36pcs m26-14"


def test_extract_interaction_text():
    payload = {
        "id": "v1_test",
        "status": "completed",
        "steps": [
            {"type": "thought", "summary": [{"type": "text", "text": "thinking"}]},
            {"type": "model_output", "content": [{"type": "text", "text": '{"items": []}'}]},
        ],
    }
    assert _extract_interaction_text(payload) == '{"items": []}'


def _make_dummy_jpeg(tmp_path) -> object:
    img_path = tmp_path / "sample.jpg"
    Image.new("RGB", (64, 64), color=(200, 180, 160)).save(img_path, format="JPEG")
    return img_path


def test_gemini_custom_base_url_and_empty_fallback(monkeypatch, tmp_path):
    img_path = _make_dummy_jpeg(tmp_path)
    photo = _photos()[0]
    called_urls: list[str] = []

    class FakeResponse:
        status_code = 200

        def json(self):
            return {
                "output_text": '{"photo_index": 1, "item_no": "M26-1", "box_2d": [100, 200, 600, 700]}'
            }

    async def fake_post(self, url, headers=None, json=None):
        called_urls.append(url)
        return FakeResponse()

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    custom_settings = Settings(
        gemini_api_key="test-key",
        gemini_base_url="https://order-maker.chenwanbo.com/",
        mock_ai=False,
    )
    items, _ = asyncio.run(recognize_photo_via_api(img_path, photo, custom_settings))
    assert len(items) == 1
    assert called_urls[-1] == "https://order-maker.chenwanbo.com/v1beta/interactions"

    fallback_settings = Settings(
        gemini_api_key="test-key",
        gemini_base_url="",
        mock_ai=False,
    )
    asyncio.run(recognize_photo_via_api(img_path, photo, fallback_settings))
    assert called_urls[-1] == "https://generativelanguage.googleapis.com/v1beta/interactions"


def test_gemini_network_error_returns_502(monkeypatch, tmp_path):
    img_path = _make_dummy_jpeg(tmp_path)
    photo = _photos()[0]
    attempts = 0

    async def fake_post_timeout(self, url, headers=None, json=None):
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectTimeout("timeout")

    monkeypatch.setattr(vision_service, "_RETRY_DELAY_SEC", 0)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post_timeout)

    settings = Settings(gemini_api_key="test-key", mock_ai=False)
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(recognize_photo_via_api(img_path, photo, settings))
    assert exc_info.value.status_code == 502
    assert "GEMINI_BASE_URL" in exc_info.value.detail
    assert attempts == 2


def test_gemini_retries_once_on_timeout_then_succeeds(monkeypatch, tmp_path):
    img_path = _make_dummy_jpeg(tmp_path)
    photo = _photos()[0]
    attempts = 0

    class FakeResponse:
        status_code = 200

        def json(self):
            return {
                "output_text": '{"photo_index": 1, "item_no": "M26-9", "box_2d": [100, 200, 600, 700]}'
            }

    async def fake_post_flaky(self, url, headers=None, json=None):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ReadTimeout("read timeout")
        return FakeResponse()

    monkeypatch.setattr(vision_service, "_RETRY_DELAY_SEC", 0)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post_flaky)

    settings = Settings(gemini_api_key="test-key", mock_ai=False)
    items, _ = asyncio.run(recognize_photo_via_api(img_path, photo, settings))
    assert len(items) == 1
    assert items[0]["item_no"] == "M26-9"
    assert attempts == 2
