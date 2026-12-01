from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side


def ensure_default_template(templates_dir: Path) -> Path:
    """Create built-in default_order.xlsx matching the user's 《订货单》 if missing."""
    templates_dir.mkdir(parents=True, exist_ok=True)
    target = templates_dir / "default_order.xlsx"
    if target.is_file():
        return target

    wb = Workbook()
    ws = wb.active
    ws.title = "订货单"

    thin = Side(style="thin", color="94A3B8")
    border_all = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    total_fill = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")

    font_title = Font(name="微软雅黑", size=16, bold=True)
    font_meta = Font(name="微软雅黑", size=10)
    font_header = Font(name="微软雅黑", size=10, bold=True)
    font_cell = Font(name="微软雅黑", size=10)
    font_total = Font(name="微软雅黑", size=10, bold=True)

    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    align_right = Alignment(horizontal="right", vertical="center", wrap_text=True)

    col_widths = {
        "A": 2.5,
        "B": 13,
        "C": 18,
        "D": 16,
        "E": 11,
        "F": 15,
        "G": 12,
        "H": 10,
        "I": 12,
        "J": 13,
        "K": 11,
        "L": 11,
    }
    for col, w in col_widths.items():
        ws.column_dimensions[col].width = w

    # Row 1: Title
    ws.merge_cells("B1:L1")
    ws["B1"] = "鑫 茂 家 居 工 艺 （订 货 单）"
    ws["B1"].font = font_title
    ws["B1"].alignment = align_center
    ws.row_dimensions[1].height = 32

    # Rows 2-3: Metadata
    ws["B2"] = "店面号："
    ws["C2"] = "66259-66261"
    ws["G2"] = "客户名称："
    ws["J2"] = "订货日期："
    ws["K2"] = "2026.11."

    ws["B3"] = "手  机："
    ws["C3"] = "13566702098"
    ws["G3"] = "联系电话："
    ws["J3"] = "付款方式："

    for r in (2, 3):
        ws.row_dimensions[r].height = 22
        for col in ("B", "C", "G", "H", "J", "K"):
            cell = ws[f"{col}{r}"]
            cell.font = font_meta
            cell.alignment = align_right if col in ("B", "G", "J") else align_left

    # Row 4: Bilingual Headers
    headers = {
        "B": "货号\nItem NO.",
        "C": "产品图片\nPicture",
        "D": "尺寸\nsize",
        "E": "箱数\nCTNS",
        "F": "装箱数PCS-CTN",
        "G": "总数量\nQTY",
        "H": "单位\nUNIT",
        "I": "单价\nPRICE",
        "J": "总金额\nAMOUNT",
        "K": "体积\nCBM",
        "L": "重量\nG.W",
    }
    ws.row_dimensions[4].height = 34
    for col, title in headers.items():
        cell = ws[f"{col}4"]
        cell.value = title
        cell.font = font_header
        cell.fill = header_fill
        cell.border = border_all
        cell.alignment = align_center

    # Rows 5..28: 24 pre-allocated data rows
    for row in range(5, 29):
        ws.row_dimensions[row].height = 80
        ws[f"B{row}"] = f"66259-{row - 4}"
        ws[f"G{row}"] = f"=E{row}*F{row}"
        ws[f"H{row}"] = "pcs"
        ws[f"J{row}"] = f"=G{row}*I{row}"

        for col in ("B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"):
            c = ws[f"{col}{row}"]
            c.font = font_cell
            c.border = border_all
            c.alignment = align_center

        ws[f"E{row}"].number_format = "0"
        ws[f"F{row}"].number_format = "0"
        ws[f"G{row}"].number_format = "0"
        ws[f"I{row}"].number_format = "0.00"
        ws[f"J{row}"].number_format = "0.00"
        ws[f"K{row}"].number_format = "0.000"
        ws[f"L{row}"].number_format = "0.00"

    # Row 29: Spacer
    ws.row_dimensions[29].height = 12

    # Row 30: Totals
    ws.row_dimensions[30].height = 26
    ws["B30"] = "合计："
    ws["E30"] = "=SUM(E5:E28)"
    ws["J30"] = "=SUM(J5:J28)"
    ws["K30"] = "=SUM(K5:K28)"
    for col in ("B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"):
        c = ws[f"{col}30"]
        c.font = font_total
        c.fill = total_fill
        c.border = border_all
        c.alignment = align_center
    ws["E30"].number_format = "0"
    ws["J30"].number_format = "0.00"
    ws["K30"].number_format = "0.000"

    try:
        wb.save(target)
    except OSError:
        # In case templates_dir is mounted read-only, avoid crashing startup
        pass
    return target
