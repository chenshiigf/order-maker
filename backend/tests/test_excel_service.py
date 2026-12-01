import io
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image

from app.models import ExportExcelRequest, ProductItem
from app.services.default_template import ensure_default_template
from app.services.excel_service import export_to_excel, inspect_template

DEFAULT_MAPPING = {
    "B": "item_no",
    "C": "image",
    "D": "size",
    "E": "ctns",
    "F": "pcs_per_ctn",
    "G": "keep_formula",
    "H": "unit",
    "I": "price",
    "J": "keep_formula",
    "K": "cbm",
    "L": "weight",
}


def _make_sample_jpg(path: Path, color: tuple[int, int, int]) -> str:
    img = Image.new("RGB", (300, 200), color)
    img.save(path, format="JPEG")
    return path.stem


def _make_items(count: int, img_id: str) -> list[ProductItem]:
    items = []
    for i in range(1, count + 1):
        items.append(
            ProductItem(
                id=f"id-{i}",
                crop_image_id=img_id,
                item_no="" if i == 1 else f"SKU-{i}",
                size=f"{20+i}*15*10cm",
                ctns=float(i),
                pcs_per_ctn=24.0,
                unit="pcs",
                price=10.5,
                cbm=0.04,
                weight=7.5,
            )
        )
    return items


def test_inspect_default_order_template(tmp_path: Path):
    tpl = ensure_default_template(tmp_path)
    info = inspect_template(tpl)
    assert info["header_row"] == 4
    assert info["data_start_row"] == 5
    assert info["preallocated_rows"] == 24
    assert info["suggested_mapping"]["B"] == "item_no"
    assert info["suggested_mapping"]["C"] == "image"
    assert info["suggested_mapping"]["E"] == "ctns"
    assert info["suggested_mapping"]["F"] == "pcs_per_ctn"
    assert info["suggested_mapping"]["I"] == "price"
    assert info["suggested_mapping"]["G"] == "keep_formula"
    assert info["suggested_mapping"]["J"] == "keep_formula"


def test_export_fewer_than_preallocated_trims_and_embeds_images(tmp_path: Path):
    tpl = ensure_default_template(tmp_path)
    img_path = tmp_path / "crop1.jpg"
    _make_sample_jpg(img_path, (30, 120, 220))

    req = ExportExcelRequest(
        session_id="0" * 32,
        template_id="default_order.xlsx",
        data_start_row=5,
        preallocated_rows=24,
        trim_unused_rows=True,
        keep_template_item_no_if_empty=True,
        column_mapping=DEFAULT_MAPPING,
        header_overrides={"H2": "测试买家有限公司", "K2": "2026.12.01"},
        items=_make_items(5, "crop1"),
    )
    out_bytes = export_to_excel(tpl, req, image_resolver=lambda _: img_path)

    wb = load_workbook(io.BytesIO(out_bytes))
    ws = wb.active

    # Header overrides applied
    assert ws["H2"].value == "测试买家有限公司"
    assert ws["K2"].value == "2026.12.01"

    # Row 5 kept template item_no '66259-1', Row 6 overridden to 'SKU-2'
    assert ws["B5"].value == "66259-1"
    assert ws["B6"].value == "SKU-2"
    assert ws["E5"].value == 1.0
    assert ws["F5"].value == 24.0
    assert ws["I5"].value == 10.5
    assert ws["G5"].value == "=E5*F5"
    assert ws["J9"].value == "=G9*I9"

    # 5 embedded images anchored in Col C (index 2), rows 5..9 (0-based 4..8)
    assert len(ws._images) == 5
    anchor_rows = sorted(img.anchor._from.row for img in ws._images)
    assert anchor_rows == [4, 5, 6, 7, 8]
    assert all(img.anchor._from.col == 2 for img in ws._images)

    # Footer shifted up from row 30 to row 11 (5..9 data, 10 spacer, 11 footer)
    assert ws["B11"].value == "合计："
    assert ws["E11"].value == "=SUM(E5:E9)"
    assert ws["J11"].value == "=SUM(J5:J9)"
    assert ws["K11"].value == "=SUM(K5:K9)"


def test_export_more_than_preallocated_inserts_rows_and_translates_formulas(tmp_path: Path):
    tpl = ensure_default_template(tmp_path)
    img_path = tmp_path / "crop2.jpg"
    _make_sample_jpg(img_path, (200, 90, 40))

    req = ExportExcelRequest(
        session_id="0" * 32,
        template_id="default_order.xlsx",
        data_start_row=5,
        preallocated_rows=24,
        trim_unused_rows=True,
        keep_template_item_no_if_empty=True,
        column_mapping=DEFAULT_MAPPING,
        items=_make_items(28, "crop2"),
    )
    out_bytes = export_to_excel(tpl, req, image_resolver=lambda _: img_path)

    wb = load_workbook(io.BytesIO(out_bytes))
    ws = wb.active

    assert len(ws._images) == 28
    # Inserted rows 29..32 should have translated formulas & copied borders
    assert ws["G29"].value == "=E29*F29"
    assert ws["J29"].value == "=G29*I29"
    assert ws["G32"].value == "=E32*F32"
    assert ws["J32"].value == "=G32*I32"
    assert ws["H32"].value == "pcs"
    assert ws["B32"].border.bottom.style == "thin"

    # Footer shifted down to row 34 (5..32 data, 33 spacer, 34 footer)
    assert ws["B34"].value == "合计："
    assert ws["E34"].value == "=SUM(E5:E32)"
    assert ws["J34"].value == "=SUM(J5:J32)"


def test_preserve_template_row_height_and_high_res_embedded_image(tmp_path: Path):
    tpl = ensure_default_template(tmp_path)
    # Use a 900x675 high-res image
    high_res_path = tmp_path / "hires.jpg"
    PILImage_img = Image.new("RGB", (900, 675), (60, 140, 200))
    PILImage_img.save(high_res_path, format="JPEG", quality=95)

    req = ExportExcelRequest(
        session_id="0" * 32,
        template_id="default_order.xlsx",
        data_start_row=5,
        preallocated_rows=24,
        trim_unused_rows=True,
        preserve_template_row_height=True,
        min_row_height_pt=200.0,  # Ignored when preserve_template_row_height=True
        column_mapping=DEFAULT_MAPPING,
        items=_make_items(1, "hires"),
    )
    out_bytes = export_to_excel(tpl, req, image_resolver=lambda _: high_res_path)
    wb = load_workbook(io.BytesIO(out_bytes))
    ws = wb.active

    # Row height stays at template's 80pt, not overridden to 200pt
    assert ws.row_dimensions[5].height == 80
    assert len(ws._images) == 1
    embedded = ws._images[0]
    # Anchor display width fits inside Col C (~131px), while actual stored image stays 900x675
    assert embedded.anchor.ext.cx < 200 * 9525
    with Image.open(io.BytesIO(embedded._data())) as stored_img:
        assert stored_img.size == (900, 675)
