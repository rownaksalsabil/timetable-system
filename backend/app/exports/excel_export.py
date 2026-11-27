import io
from collections import defaultdict

from ..scheduling import class_sort_key

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

HEADER_FILL = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True)
THIN_BORDER = Border(*(Side(style="thin", color="D1D5DB") for _ in range(4)))
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _cell_text(entry, scope):
    if scope == "teacher":
        return f"{entry['class_name']} / {entry['subject_name']}"
    if scope == "room":
        return f"{entry['class_name']} / {entry['subject_name']} ({entry['teacher_name']})"
    return f"{entry['subject_name']} / {entry['teacher_name']}"


def _write_grid_sheet(ws, title, entries, days, periods, scope):
    grid = defaultdict(dict)
    for e in entries:
        grid[e["day_name"]][e["period_id"]] = _cell_text(e, scope)

    ws.append([title])
    ws.append(["Day"] + [f"{p.period_label or p.period_id} ({p.start_time.strftime('%H:%M')})" for p in periods])
    for cell in ws[2]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = CENTER
        cell.border = THIN_BORDER

    for day in days:
        row = [day]
        for p in periods:
            row.append(grid.get(day, {}).get(p.period_id, "—"))
        ws.append(row)

    for row in ws.iter_rows(min_row=3, max_row=ws.max_row):
        for cell in row:
            cell.alignment = CENTER
            cell.border = THIN_BORDER

    ws.column_dimensions["A"].width = 14
    for col_idx in range(2, len(periods) + 2):
        ws.column_dimensions[ws.cell(row=2, column=col_idx).column_letter].width = 18


def build_routine_excel(title, entries, days, periods, scope) -> io.BytesIO:
    wb = Workbook()
    wb.remove(wb.active)

    if scope == "all":
        by_class = defaultdict(list)
        for e in entries:
            by_class[e["class_name"]].append(e)
        for class_name, class_entries in sorted(by_class.items(), key=lambda kv: class_sort_key(kv[0])):
            ws = wb.create_sheet(title=class_name[:31])
            _write_grid_sheet(ws, f"{title} — {class_name}", class_entries, days, periods, "class")
    else:
        ws = wb.create_sheet(title="Routine")
        _write_grid_sheet(ws, title, entries, days, periods, scope)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
