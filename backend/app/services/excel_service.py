import io
import re
from copy import copy
from pathlib import Path
from typing import Callable, Optional

from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.formula.translate import Translator
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from PIL import Image as PILImage

from app.models import ExportExcelRequest

EMU_PER_PX = 9525

_FIELD_KEYWORDS: dict[str, tuple[str, ...]] = {
    "item_no": ("货号", "item no", "item_no", "sku", "款号"),
    "image": ("产品图片", "图片", "picture", "photo", "image", "实物图"),
    "size": ("尺寸", "规格", "size"),
    # Match pcs_per_ctn before ctns because "PCS-CTN" contains "ctn"
    "pcs_per_ctn": ("装箱数", "pcs-ctn", "pcs/ctn", "装箱"),
    "ctns": ("箱数", "ctns", "ctn", "订购箱数"),
    "unit": ("单位", "unit"),
    "price": ("单价", "price", "价格"),
    "cbm": ("体积", "cbm"),
    "weight": ("重量", "毛重", "g.w", "gw", "weight"),
}

_FORMULA_COL_KEYWORDS = ("总数量", "qty", "总金额", "amount", "小计")


def _guess_mapping_for_header(header_text: str, cell_below_val: object) -> str:
    if isinstance(cell_below_val, str) and cell_below_val.strip().startswith("="):
        return "keep_formula"
    low = (header_text or "").strip().lower()
    if not low:
        return "ignore"
    for kw in _FORMULA_COL_KEYWORDS:
        if kw in low:
            return "keep_formula"
    for field, kws in _FIELD_KEYWORDS.items():
        if any(kw in low for kw in kws):
            return field
    return "ignore"


def _row_has_border(ws: Worksheet, row: int, max_col: int) -> bool:
    for col in range(1, max_col + 1):
        b = ws.cell(row=row, column=col).border
        if b and any((b.left.style, b.right.style, b.top.style, b.bottom.style)):
            return True
    return False


def inspect_template(xlsx_path: Path, sheet_name: Optional[str] = None) -> dict:
    """Inspect an .xlsx workbook and suggest headers, data_start_row, preallocated_rows, and mappings."""
    wb = load_workbook(xlsx_path, data_only=False)
    sheets = wb.sheetnames
    active_name = sheet_name if sheet_name and sheet_name in sheets else wb.active.title
    ws = wb[active_name]

    max_preview_rows = min(max(ws.max_row, 1), 15)
    max_preview_cols = min(max(ws.max_column, 1), 20)

    preview_rows: list[list[str]] = []
    header_row = 1
    best_score = -1

    for r in range(1, max_preview_rows + 1):
        row_vals: list[str] = []
        score = 0
        for c in range(1, max_preview_cols + 1):
            val = ws.cell(row=r, column=c).value
            text = "" if val is None else str(val)
            row_vals.append(text)
            low = text.lower()
            if any(kw in low for kws in _FIELD_KEYWORDS.values() for kw in kws) or any(
                kw in low for kw in _FORMULA_COL_KEYWORDS
            ):
                score += 1
        preview_rows.append(row_vals)
        if score > best_score and score > 0:
            best_score = score
            header_row = r

    data_start_row = min(header_row + 1, max(ws.max_row, header_row + 1))

    # Count contiguous pre-allocated data rows starting at data_start_row
    preallocated = 0
    for r in range(data_start_row, ws.max_row + 1):
        row_texts = [str(ws.cell(row=r, column=c).value or "").strip() for c in range(1, max_preview_cols + 1)]
        joined = " ".join(row_texts)
        if "合计" in joined or "total" in joined.lower():
            break
        has_content_or_formula = any(bool(t) for t in row_texts)
        if has_content_or_formula or _row_has_border(ws, r, max_preview_cols):
            preallocated += 1
        else:
            break

    columns: list[dict] = []
    suggested_mapping: dict[str, str] = {}
    for c in range(1, max_preview_cols + 1):
        col_letter = get_column_letter(c)
        h_val = ws.cell(row=header_row, column=c).value
        h_text = "" if h_val is None else str(h_val).strip()
        sample_val = ws.cell(row=data_start_row, column=c).value
        mapped = _guess_mapping_for_header(h_text, sample_val)
        if h_text or mapped != "ignore":
            columns.append(
                {
                    "col": col_letter,
                    "header": h_text or f"{col_letter}列",
                    "sample": "" if sample_val is None else str(sample_val),
                }
            )
            suggested_mapping[col_letter] = mapped

    return {
        "sheets": sheets,
        "active_sheet": active_name,
        "header_row": header_row,
        "data_start_row": data_start_row,
        "preallocated_rows": preallocated,
        "columns": columns,
        "suggested_mapping": suggested_mapping,
        "preview_rows": preview_rows,
    }


def _copy_cell_style(src, dst) -> None:
    if src.has_style:
        dst.font = copy(src.font)
        dst.border = copy(src.border)
        dst.fill = copy(src.fill)
        dst.number_format = src.number_format
        dst.protection = copy(src.protection)
        dst.alignment = copy(src.alignment)


def _copy_row_template(ws: Worksheet, src_row: int, dst_row: int, max_col: int) -> None:
    if ws.row_dimensions[src_row].height is not None:
        ws.row_dimensions[dst_row].height = ws.row_dimensions[src_row].height
    for c in range(1, max_col + 1):
        src = ws.cell(row=src_row, column=c)
        dst = ws.cell(row=dst_row, column=c)
        _copy_cell_style(src, dst)
        val = src.value
        if isinstance(val, str) and val.startswith("="):
            try:
                dst.value = Translator(val, origin=src.coordinate).translate_formula(dst.coordinate)
            except Exception:
                dst.value = val
        elif val is not None and not _is_sequential_item_no(val):
            # Preserve defaults like 'pcs', skip copying row-1 sequential item_no like 66259-1
            dst.value = val


def _is_sequential_item_no(val: object) -> bool:
    return isinstance(val, str) and bool(re.match(r"^[A-Za-z0-9_-]+-\d+$", val.strip()))


def _shift_merged_ranges(ws: Worksheet, threshold_row: int, delta: int) -> list[tuple[int, int, int, int]]:
    """Unmerge ranges at or below threshold_row and return shifted tuples (min_col, min_row, max_col, max_row)."""
    shifted: list[tuple[int, int, int, int]] = []
    to_unmerge = []
    for rng in list(ws.merged_cells.ranges):
        if rng.min_row >= threshold_row:
            to_unmerge.append(rng.coord)
            shifted.append((rng.min_col, rng.min_row + delta, rng.max_col, rng.max_row + delta))
    for coord in to_unmerge:
        ws.unmerge_cells(coord)
    return shifted


def _reapply_merged_ranges(ws: Worksheet, ranges: list[tuple[int, int, int, int]]) -> None:
    for min_col, min_row, max_col, max_row in ranges:
        if min_row >= 1 and max_row >= min_row:
            ws.merge_cells(start_row=min_row, start_column=min_col, end_row=max_row, end_column=max_col)


def _rewrite_footer_formulas(
    ws: Worksheet,
    footer_start_row: int,
    old_start: int,
    old_end: int,
    new_end: int,
    delta: int,
) -> None:
    """Update SUM(X5:X28) ranges and shift any single-cell footer refs after row insert/delete."""
    range_re = re.compile(rf"(\$?[A-Z]+\$?){old_start}:(\$?[A-Z]+\$?){old_end}\b", re.IGNORECASE)
    for r in range(footer_start_row, ws.max_row + 1):
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(row=r, column=c)
            if isinstance(cell.value, str) and cell.value.startswith("="):
                updated = range_re.sub(rf"\g<1>{old_start}:\g<2>{new_end}", cell.value)
                # Also handle single-row SUM(X5:X5) template patterns
                single_re = re.compile(rf"(\$?[A-Z]+\$?){old_start}:(\$?[A-Z]+\$?){old_start}\b", re.IGNORECASE)
                if new_end != old_start:
                    updated = single_re.sub(rf"\g<1>{old_start}:\g<2>{new_end}", updated)
                cell.value = updated


def _cell_pixel_box(ws: Worksheet, row: int, col_idx: int) -> tuple[int, int]:
    """Return (width_px, height_px) of the cell or merged range anchored at (row, col_idx)."""
    min_col = max_col = col_idx
    min_row = max_row = row
    for rng in ws.merged_cells.ranges:
        if rng.min_row <= row <= rng.max_row and rng.min_col <= col_idx <= rng.max_col:
            min_col, max_col, min_row, max_row = rng.min_col, rng.max_col, rng.min_row, rng.max_row
            break

    total_w_px = 0.0
    for c in range(min_col, max_col + 1):
        letter = get_column_letter(c)
        col_w = ws.column_dimensions[letter].width or 12.0
        total_w_px += col_w * 7.0 + 5.0

    total_h_px = 0.0
    for r in range(min_row, max_row + 1):
        row_h_pt = ws.row_dimensions[r].height or 18.0
        total_h_px += row_h_pt * 96.0 / 72.0

    return max(24, int(round(total_w_px))), max(24, int(round(total_h_px)))


def _embed_centered_image(
    ws: Worksheet,
    row: int,
    col_idx: int,
    img_path: Path,
    buffers: list[io.BytesIO],
    embed_max_px: int = 1200,
) -> None:
    cell_w, cell_h = _cell_pixel_box(ws, row, col_idx)
    pad = 8
    max_w = max(16, cell_w - pad)
    max_h = max(16, cell_h - pad)

    with PILImage.open(img_path) as pil_img:
        rgb = pil_img.convert("RGB")
        iw, ih = rgb.size
        disp_scale = min(max_w / float(iw), max_h / float(ih))
        disp_w = max(1, int(round(iw * disp_scale)))
        disp_h = max(1, int(round(ih * disp_scale)))

        # Keep stored resolution high so clicking/zooming in Excel/WPS shows sharp detail
        if embed_max_px and max(iw, ih) > embed_max_px:
            store_scale = embed_max_px / float(max(iw, ih))
            stored = rgb.resize(
                (max(1, int(round(iw * store_scale))), max(1, int(round(ih * store_scale)))),
                PILImage.LANCZOS,
            )
        else:
            stored = rgb
        buf = io.BytesIO()
        stored.save(buf, format="JPEG", quality=90, subsampling=0, optimize=True)
        buf.seek(0)
        buffers.append(buf)

    xl_img = XLImage(buf)
    xl_img.width = disp_w
    xl_img.height = disp_h

    col_off_px = max(0, (cell_w - disp_w) // 2)
    row_off_px = max(0, (cell_h - disp_h) // 2)

    marker = AnchorMarker(
        col=col_idx - 1,
        colOff=col_off_px * EMU_PER_PX,
        row=row - 1,
        rowOff=row_off_px * EMU_PER_PX,
    )
    xl_img.anchor = OneCellAnchor(
        _from=marker,
        ext=XDRPositiveSize2D(cx=disp_w * EMU_PER_PX, cy=disp_h * EMU_PER_PX),
    )
    ws.add_image(xl_img)


def export_to_excel(
    template_path: Path,
    req: ExportExcelRequest,
    image_resolver: Callable[[str], Optional[Path]],
) -> bytes:
    """Populate an .xlsx template with product items and centered cropped images."""
    wb = load_workbook(template_path)
    ws = wb[req.sheet_name] if req.sheet_name and req.sheet_name in wb.sheetnames else wb.active

    # Apply header metadata overrides (e.g. customer name, date, payment)
    for cell_ref, val in req.header_overrides.items():
        if val is not None and str(val).strip() and re.match(r"^[A-Z]{1,3}\d{1,4}$", cell_ref.strip()):
            ws[cell_ref.strip()] = val

    start_row = max(1, req.data_start_row)
    cap = max(1, req.preallocated_rows)
    n = len(req.items)
    max_col = max(
        ws.max_column,
        max((column_index_from_string(c) for c in req.column_mapping), default=1),
    )

    old_last_row = start_row + cap - 1
    final_last_row = start_row + max(n, 1) - 1 if (n > cap or (n < cap and req.trim_unused_rows)) else old_last_row

    if n > cap:
        extra = n - cap
        insert_at = old_last_row + 1
        shifted_merges = _shift_merged_ranges(ws, insert_at, extra)
        ws.insert_rows(insert_at, amount=extra)
        _reapply_merged_ranges(ws, shifted_merges)

        # Copy style + formulas from last pre-allocated row (or start_row if cap==1)
        style_src_row = old_last_row
        for r in range(insert_at, insert_at + extra):
            _copy_row_template(ws, style_src_row, r, max_col)

        _rewrite_footer_formulas(ws, insert_at + extra, start_row, old_last_row, start_row + n - 1, extra)
    elif n < cap and req.trim_unused_rows and n > 0:
        keep_until = start_row + n - 1
        remove_count = old_last_row - keep_until
        if remove_count > 0:
            delete_at = keep_until + 1
            shifted_merges = _shift_merged_ranges(ws, old_last_row + 1, -remove_count)
            ws.delete_rows(delete_at, amount=remove_count)
            _reapply_merged_ranges(ws, shifted_merges)
            _rewrite_footer_formulas(ws, delete_at, start_row, old_last_row, keep_until, -remove_count)
    else:
        final_last_row = old_last_row

    # Keep image buffers alive until wb.save() completes
    image_buffers: list[io.BytesIO] = []

    for idx, item in enumerate(req.items):
        row = start_row + idx
        if not req.preserve_template_row_height and req.min_row_height_pt:
            cur_h = ws.row_dimensions[row].height or 0
            if cur_h < req.min_row_height_pt:
                ws.row_dimensions[row].height = req.min_row_height_pt

        for col_letter, field in req.column_mapping.items():
            if not field or field in ("ignore", "keep_formula"):
                continue
            col_idx = column_index_from_string(col_letter.upper())
            cell = ws.cell(row=row, column=col_idx)

            if field == "image":
                if item.crop_image_id:
                    img_path = image_resolver(item.crop_image_id)
                    if img_path and img_path.is_file():
                        _embed_centered_image(
                            ws,
                            row,
                            col_idx,
                            img_path,
                            image_buffers,
                            embed_max_px=req.embed_max_px,
                        )
                continue

            # Protect existing formulas unless user explicitly mapped a data field onto them
            if isinstance(cell.value, str) and cell.value.startswith("="):
                continue

            if field == "item_no":
                if item.item_no.strip():
                    cell.value = item.item_no.strip()
                elif not req.keep_template_item_no_if_empty:
                    cell.value = ""
            elif field == "size":
                if item.size.strip():
                    cell.value = item.size.strip()
            elif field == "unit":
                if item.unit.strip():
                    cell.value = item.unit.strip()
            elif field == "ctns":
                cell.value = item.ctns
            elif field == "pcs_per_ctn":
                cell.value = item.pcs_per_ctn
            elif field == "price":
                cell.value = item.price
            elif field == "cbm":
                cell.value = item.cbm
            elif field == "weight":
                cell.value = item.weight

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
