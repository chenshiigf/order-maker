import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

from app.config import Settings, get_settings
from app.main import app


def _make_jpg_bytes() -> bytes:
    img = Image.new("RGB", (400, 300), (180, 70, 50))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _override_settings(tmp_path: Path, access_password: str = "", mock_ai: bool = True) -> Settings:
    return Settings(
        temp_root=str(tmp_path / "sessions"),
        templates_dir=str(tmp_path / "templates"),
        access_password=access_password,
        mock_ai=mock_ai,
        cookie_secret="test-secret-key",
    )


def test_full_api_workflow_and_cleanup(tmp_path: Path):
    cfg = _override_settings(tmp_path)
    app.dependency_overrides[get_settings] = lambda: cfg
    try:
        client = TestClient(app)
        assert client.get("/api/health").json() == {"status": "ok"}

        # 1. Create session
        sid = client.post("/api/sessions").json()["session_id"]

        # 2. Upload photo
        up = client.post(
            f"/api/sessions/{sid}/photos",
            files=[("files", ("site1.jpg", _make_jpg_bytes(), "image/jpeg"))],
        )
        assert up.status_code == 200
        up_data = up.json()
        assert len(up_data["photos"]) == 1
        photo_id = up_data["photos"][0]["photo_id"]
        assert "box_2d" in up_data["prompts"]["gemini"]

        # 3. Import AI JSON (2 candidates on same photo -> keeps strictly 1 centered primary item)
        raw_ai = json.dumps(
            {
                "items": [
                    {
                        "photo_index": 1,
                        "item_no": "A-100",
                        "size": "25*20*10cm",
                        "ctns": 6,
                        "pcs_per_ctn": 12,
                        "price": 15.5,
                        "cbm": 0.03,
                        "box_2d": [200, 250, 650, 750],
                    },
                    {
                        "photo_index": 1,
                        "item_no": "A-EDGE",
                        "pcs_per_ctn": 24,
                        "price": 9.8,
                        "box_2d": [50, 10, 300, 200],
                    },
                ]
            }
        )
        imp = client.post(
            f"/api/sessions/{sid}/import-ai-json",
            json={"raw_text": raw_ai, "coord_format": "auto"},
        )
        assert imp.status_code == 200
        items = imp.json()["items"]
        assert len(items) == 1
        assert items[0]["item_no"] == "A-100"
        assert items[0]["crop_image_id"]

        # 4. Fetch cropped image & manual re-crop
        crop_get = client.get(items[0]["crop_url"])
        assert crop_get.status_code == 200
        recrop = client.post(
            f"/api/sessions/{sid}/crop",
            json={"photo_id": photo_id, "bbox": {"x1": 100, "y1": 100, "x2": 700, "y2": 700}, "rotation": 90},
        )
        assert recrop.status_code == 200
        items[0]["crop_image_id"] = recrop.json()["crop_image_id"]

        # 5. Mock API recognize endpoint
        rec = client.post(f"/api/sessions/{sid}/photos/{photo_id}/recognize")
        assert rec.status_code == 200
        assert len(rec.json()["items"]) == 1

        # 6. List, inspect, and save-default custom template
        tpls = client.get("/api/templates").json()["templates"]
        assert any(t["template_id"] == "default_order.xlsx" for t in tpls)

        custom_wb_bytes = (tmp_path / "templates" / "default_order.xlsx").read_bytes()
        up_insp = client.post(
            "/api/templates/inspect",
            data={"session_id": sid},
            files={"file": ("buyer_template.xlsx", custom_wb_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert up_insp.status_code == 200
        up_tpl_id = up_insp.json()["uploaded_template_id"]
        save_def = client.post(
            "/api/templates/save-default",
            json={"session_id": sid, "uploaded_template_id": up_tpl_id, "filename": "buyer_template.xlsx"},
        )
        assert save_def.status_code == 200
        assert save_def.json()["default_template_id"] == "buyer_template.xlsx"
        assert save_def.json()["templates"][0]["template_id"] == "buyer_template.xlsx"
        assert save_def.json()["templates"][0]["is_default"] is True

        insp = client.post(
            "/api/templates/inspect",
            data={"session_id": sid, "template_id": "default_order.xlsx"},
        )
        assert insp.status_code == 200
        insp_data = insp.json()
        assert insp_data["data_start_row"] == 5

        # 7. Export Excel
        exp = client.post(
            "/api/export/excel",
            json={
                "session_id": sid,
                "template_id": "default_order.xlsx",
                "data_start_row": insp_data["data_start_row"],
                "preallocated_rows": insp_data["preallocated_rows"],
                "trim_unused_rows": True,
                "column_mapping": insp_data["suggested_mapping"],
                "items": items,
                "filename": "测试订货单.xlsx",
            },
        )
        assert exp.status_code == 200
        wb = load_workbook(io.BytesIO(exp.content))
        ws = wb.active
        assert ws["B5"].value == "A-100"
        assert len(ws._images) == 1

        # 8. Delete session verifies temp directory is removed
        assert (tmp_path / "sessions" / sid).is_dir()
        del_resp = client.delete(f"/api/sessions/{sid}")
        assert del_resp.status_code == 200
        assert not (tmp_path / "sessions" / sid).exists()
    finally:
        app.dependency_overrides.clear()


def test_password_auth_protection(tmp_path: Path):
    cfg = _override_settings(tmp_path, access_password="secret-pass")
    app.dependency_overrides[get_settings] = lambda: cfg
    try:
        client = TestClient(app)
        assert client.post("/api/sessions").status_code == 401
        assert client.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
        ok = client.post("/api/auth/login", json={"password": "secret-pass"})
        assert ok.status_code == 200
        assert client.post("/api/sessions").status_code == 200
    finally:
        app.dependency_overrides.clear()
