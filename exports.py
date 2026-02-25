"""
MapLeads Pro v2.0 — Export Module
CSV, JSON, Excel (.xlsx), Google Sheets
"""

from __future__ import annotations

import csv
import json
import time
from typing import Optional

FIELDNAMES = [
    "lead_grade", "lead_score", "name", "address", "phone", "emails", "website", "rating", "reviews",
    "type", "hours", "facebook", "instagram", "twitter", "linkedin",
    "tiktok", "youtube", "latitude", "longitude", "place_id",
]


def export_csv(results: list[dict], filename: str) -> str:
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
        writer.writeheader()
        for r in results:
            writer.writerow({k: r.get(k, "") for k in FIELDNAMES})
    return filename


def export_json(results: list[dict], filename: str) -> str:
    clean = [{k: r.get(k, "") for k in FIELDNAMES} for r in results]
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2, ensure_ascii=False)
    return filename


def export_excel(results: list[dict], filename: str) -> str:
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        # Fallback to CSV
        return export_csv(results, filename.replace(".xlsx", ".csv"))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Leads"

    # Styles
    hdr_font = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
    hdr_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell_align = Alignment(vertical="top", wrap_text=True)
    border = Border(
        left=Side(style="thin", color="E5E7EB"),
        right=Side(style="thin", color="E5E7EB"),
        top=Side(style="thin", color="E5E7EB"),
        bottom=Side(style="thin", color="E5E7EB"),
    )
    alt_fill = PatternFill(start_color="F0F4F8", end_color="F0F4F8", fill_type="solid")

    # Column config: (header, width, color_key)
    columns = [
        ("#", 5, None),
        ("Grade", 7, "grade"),
        ("Score", 7, None),
        ("Business Name", 28, None),
        ("Address", 32, None),
        ("Phone", 18, "green"),
        ("Email(s)", 28, "orange"),
        ("Website", 25, "blue"),
        ("Rating", 8, None),
        ("Reviews", 9, None),
        ("Type", 18, None),
        ("Hours", 18, None),
        ("Facebook", 25, "blue"),
        ("Instagram", 25, "purple"),
        ("Twitter/X", 25, "blue"),
        ("LinkedIn", 25, "blue"),
        ("TikTok", 25, None),
        ("YouTube", 25, "red"),
        ("Latitude", 11, None),
        ("Longitude", 11, None),
    ]

    grade_colors = {
        "A+": Font(name="Calibri", color="059669", size=11, bold=True),
        "A": Font(name="Calibri", color="059669", size=10, bold=True),
        "B": Font(name="Calibri", color="2563EB", size=10, bold=True),
        "C": Font(name="Calibri", color="D97706", size=10),
        "D": Font(name="Calibri", color="DC2626", size=10),
    }

    color_fonts = {
        "green": Font(name="Calibri", color="059669", size=10),
        "orange": Font(name="Calibri", color="D97706", size=10, bold=True),
        "blue": Font(name="Calibri", color="2563EB", size=10, underline="single"),
        "purple": Font(name="Calibri", color="7C3AED", size=10, underline="single"),
        "red": Font(name="Calibri", color="DC2626", size=10, underline="single"),
        "grade": None,  # Handled separately
    }
    default_font = Font(name="Calibri", size=10)

    for col_idx, (header, width, _) in enumerate(columns, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = hdr_align
        cell.border = border
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}1"

    field_order = [
        None, "lead_grade", "lead_score", "name", "address", "phone", "emails", "website", "rating", "reviews",
        "type", "hours", "facebook", "instagram", "twitter", "linkedin",
        "tiktok", "youtube", "latitude", "longitude",
    ]

    for row_idx, r in enumerate(results, 2):
        for col_idx, (_, _, color_key) in enumerate(columns, 1):
            field = field_order[col_idx - 1]
            value = (row_idx - 1) if field is None else r.get(field, "")
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.alignment = cell_align
            cell.border = border

            # Grade column gets special colors
            if field == "lead_grade" and value:
                cell.font = grade_colors.get(value, default_font)
            elif color_key and color_key != "grade" and value:
                cell.font = color_fonts.get(color_key, default_font)
            else:
                cell.font = default_font

            if row_idx % 2 == 0:
                cell.fill = alt_fill

    # Summary sheet
    ws2 = wb.create_sheet("Summary")
    for col, (h, w) in enumerate([("Metric", 20), ("Count", 12), ("Percentage", 12)], 1):
        cell = ws2.cell(row=1, column=col, value=h)
        cell.font = hdr_font
        cell.fill = hdr_fill
        ws2.column_dimensions[get_column_letter(col)].width = w

    from engine import compute_stats
    stats = compute_stats(results)
    stat_rows = [
        ("Total Leads", stats["total"], ""),
        ("With Phone", stats.get("with_phone", 0), f"{stats.get('pct_phone', 0)}%"),
        ("With Website", stats.get("with_website", 0), f"{stats.get('pct_website', 0)}%"),
        ("With Email", stats.get("with_email", 0), f"{stats.get('pct_email', 0)}%"),
        ("With Socials", stats.get("with_socials", 0), f"{stats.get('pct_socials', 0)}%"),
        ("Avg Rating", stats.get("avg_rating", 0), ""),
    ]

    for i, (label, count, pct) in enumerate(stat_rows, 2):
        ws2.cell(row=i, column=1, value=label).font = Font(bold=True)
        ws2.cell(row=i, column=2, value=count)
        ws2.cell(row=i, column=3, value=pct)

    wb.save(filename)
    return filename


def export_google_sheets(results: list[dict], sheet_name: str, creds_file: str) -> str:
    """
    Export to Google Sheets. Requires a service account JSON credentials file.
    Returns the sheet URL.
    """
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError:
        raise ImportError("Install gspread and google-auth: pip install gspread google-auth")

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_file(creds_file, scopes=scopes)
    gc = gspread.authorize(creds)

    sh = gc.create(sheet_name)
    ws = sh.sheet1

    # Headers
    ws.append_row(FIELDNAMES)

    # Data
    rows = []
    for r in results:
        rows.append([str(r.get(f, "")) for f in FIELDNAMES])

    if rows:
        ws.append_rows(rows)

    # Format header row
    ws.format("1:1", {"textFormat": {"bold": True}, "backgroundColor": {"red": 0.12, "green": 0.23, "blue": 0.37}})

    return sh.url


def auto_filename(query: str, fmt: str) -> str:
    """Generate a filename from query."""
    import re
    safe = re.sub(r'[^\w\s-]', '', query.lower()).replace(" ", "_")[:30]
    ts = time.strftime("%Y%m%d_%H%M%S")
    return f"leads_{safe}_{ts}.{fmt}"
