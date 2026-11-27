import io
from collections import defaultdict

from ..scheduling import class_sort_key

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet


def _cell_text(entry, scope):
    if scope == "teacher":
        return f"{entry['class_name']}\n{entry['subject_name']}"
    if scope == "room":
        return f"{entry['class_name']}\n{entry['subject_name']}\n({entry['teacher_name']})"
    # scope == 'class' (or a single class page within 'all')
    return f"{entry['subject_name']}\n{entry['teacher_name']}"


def _build_grid_table(entries, days, periods, scope):
    grid = defaultdict(dict)  # day_name -> period_id -> text
    for e in entries:
        grid[e["day_name"]][e["period_id"]] = _cell_text(e, scope)

    header = ["Day"] + [f"{p.period_label or p.period_id}\n{p.start_time.strftime('%H:%M')}" for p in periods]
    data = [header]
    for day in days:
        row = [day]
        for p in periods:
            row.append(grid.get(day, {}).get(p.period_id, "—"))
        data.append(row)

    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
    ]))
    return table


def build_routine_pdf(title, entries, days, periods, scope) -> io.BytesIO:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                             topMargin=1.2 * cm, bottomMargin=1.2 * cm,
                             leftMargin=1.2 * cm, rightMargin=1.2 * cm)
    styles = getSampleStyleSheet()
    story = []

    if scope == "all":
        by_class = defaultdict(list)
        for e in entries:
            by_class[e["class_name"]].append(e)
        for i, (class_name, class_entries) in enumerate(sorted(by_class.items(), key=lambda kv: class_sort_key(kv[0]))):
            story.append(Paragraph(f"{title} — {class_name}", styles["Heading2"]))
            story.append(Spacer(1, 8))
            story.append(_build_grid_table(class_entries, days, periods, "class"))
            if i != len(by_class) - 1:
                story.append(PageBreak())
    else:
        story.append(Paragraph(title, styles["Heading2"]))
        story.append(Spacer(1, 8))
        story.append(_build_grid_table(entries, days, periods, scope))

    doc.build(story)
    buf.seek(0)
    return buf
