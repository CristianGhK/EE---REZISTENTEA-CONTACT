"""Measurement record schema and bilingual CSV and Excel (.xlsx) report exporters."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import datetime, timezone

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

from contact_lab.i18n import (
    Lang,
    direction_label,
    export_headers,
    material_label,
    material_source_label,
    report_labels,
    status_label,
    surface_label,
    ui_labels,
)
from contact_lab.lab_guide import get_lab_guide
from contact_lab.materials import ForceDirection, SurfaceCondition, get_material
from contact_lab.physics import ContactOperatingPoint, ThermalStatus

_EXPORT_FIELD_ORDER: tuple[str, ...] = (
    "index",
    "timestamp",
    "material",
    "surface",
    "direction",
    "force_n",
    "peak_force_n",
    "current_a",
    "ambient_temp_c",
    "fan_on",
    "r_s_mohm",
    "r_p_mohm",
    "r_c_mohm",
    "u_c_mv",
    "power_w",
    "theta_c_c",
    "delta_t_k",
    "thermal_status",
)

_EXCEL_NUM_FORMATS: dict[str, str] = {
    "index": "0",
    "force_n": "0.00",
    "peak_force_n": "0.00",
    "current_a": "0.00",
    "ambient_temp_c": "0.00",
    "r_s_mohm": "0.0000",
    "r_p_mohm": "0.0000",
    "r_c_mohm": "0.0000",
    "u_c_mv": "0.000",
    "power_w": "0.0000",
    "theta_c_c": "0.00",
    "delta_t_k": "0.00",
}


@dataclass(frozen=True)
class MeasurementRecord:
    """Immutable snapshot of stand configuration and computed metrics at capture time."""

    index: int
    timestamp_iso: str
    material_id: str
    surface: SurfaceCondition
    direction: ForceDirection
    force_n: float
    peak_force_n: float
    current_a: float
    ambient_temp_c: float
    fan_on: bool
    r_s_ohm: float
    r_p_ohm: float
    r_c_ohm: float
    u_c_v: float
    power_w: float
    theta_c_c: float
    delta_t_k: float
    thermal_status: ThermalStatus


def record_from_operating_point(
    index: int,
    op: ContactOperatingPoint,
    timestamp_iso: str | None = None,
) -> MeasurementRecord:
    """Create a MeasurementRecord from a live ContactOperatingPoint."""
    ts = (
        timestamp_iso
        if timestamp_iso is not None
        else datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    )
    return MeasurementRecord(
        index=int(index),
        timestamp_iso=str(ts),
        material_id=op.material_id,
        surface=op.surface,
        direction=op.direction,
        force_n=float(op.force_n),
        peak_force_n=float(op.peak_force_n),
        current_a=float(op.current_a),
        ambient_temp_c=float(op.ambient_temp_c),
        fan_on=bool(op.fan_on),
        r_s_ohm=float(op.r_s_ohm),
        r_p_ohm=float(op.r_p_ohm),
        r_c_ohm=float(op.r_c_ohm),
        u_c_v=float(op.u_c_v),
        power_w=float(op.power_w),
        theta_c_c=float(op.theta_c_c),
        delta_t_k=float(op.delta_t_k),
        thermal_status=op.thermal_status,
    )


def records_to_dataframe(records: list[MeasurementRecord], lang: Lang) -> pd.DataFrame:
    """Convert recorded measurements into a localized pandas DataFrame (mΩ and mV)."""
    headers = export_headers(lang)
    r_labels = report_labels(lang)
    columns = [headers[key] for key in _EXPORT_FIELD_ORDER]

    if not records:
        return pd.DataFrame(columns=columns)

    rows: list[dict[str, object]] = []
    for rec in records:
        mat = get_material(rec.material_id)
        rows.append(
            {
                headers["index"]: rec.index,
                headers["timestamp"]: rec.timestamp_iso,
                headers["material"]: material_label(lang, mat),
                headers["surface"]: surface_label(lang, rec.surface),
                headers["direction"]: direction_label(lang, rec.direction),
                headers["force_n"]: rec.force_n,
                headers["peak_force_n"]: rec.peak_force_n,
                headers["current_a"]: rec.current_a,
                headers["ambient_temp_c"]: rec.ambient_temp_c,
                headers["fan_on"]: r_labels["yes"] if rec.fan_on else r_labels["no"],
                headers["r_s_mohm"]: rec.r_s_ohm * 1000.0,
                headers["r_p_mohm"]: rec.r_p_ohm * 1000.0,
                headers["r_c_mohm"]: rec.r_c_ohm * 1000.0,
                headers["u_c_mv"]: rec.u_c_v * 1000.0,
                headers["power_w"]: rec.power_w,
                headers["theta_c_c"]: rec.theta_c_c,
                headers["delta_t_k"]: rec.delta_t_k,
                headers["thermal_status"]: status_label(lang, rec.thermal_status),
            }
        )

    return pd.DataFrame(rows, columns=columns)


def export_records_csv(records: list[MeasurementRecord], lang: Lang) -> bytes:
    """Export measurement records to UTF-8 BOM CSV bytes with localized headers."""
    df = records_to_dataframe(records, lang)
    return df.to_csv(index=False).encode("utf-8-sig")


def _compute_hysteresis_pairs(
    records: list[MeasurementRecord],
    lang: Lang,
) -> list[dict[str, str | float]]:
    """Find matching (material, surface, force) pairs with both ↑ and ↓ recordings."""
    inc_by_key: dict[tuple[str, SurfaceCondition, float], MeasurementRecord] = {}
    dec_by_key: dict[tuple[str, SurfaceCondition, float], MeasurementRecord] = {}

    for rec in records:
        key = (rec.material_id, rec.surface, round(rec.force_n, 4))
        if rec.direction == "increasing":
            inc_by_key[key] = rec
        elif rec.direction == "decreasing":
            dec_by_key[key] = rec

    common_keys = sorted(set(inc_by_key) & set(dec_by_key), key=lambda k: (k[0], k[1], k[2]))
    pairs: list[dict[str, str | float]] = []
    for key in common_keys:
        inc = inc_by_key[key]
        dec = dec_by_key[key]
        mat = get_material(inc.material_id)
        rc_inc_mohm = inc.r_c_ohm * 1000.0
        rc_dec_mohm = dec.r_c_ohm * 1000.0
        diff_mohm = rc_inc_mohm - rc_dec_mohm
        pct = (diff_mohm / rc_inc_mohm * 100.0) if rc_inc_mohm > 0 else 0.0
        pairs.append(
            {
                "material": material_label(lang, mat),
                "surface": surface_label(lang, inc.surface),
                "force_n": inc.force_n,
                "rc_inc_mohm": rc_inc_mohm,
                "rc_dec_mohm": rc_dec_mohm,
                "diff_mohm": diff_mohm,
                "diff_pct": pct,
            }
        )
    return pairs


def _has_hysteresis_directions(records: list[MeasurementRecord]) -> bool:
    directions = {rec.direction for rec in records}
    return "increasing" in directions and "decreasing" in directions


def _write_safe_text_cell(cell: openpyxl.cell.cell.Cell, text: str) -> None:
    """Write a text value safely without illegal XML control chars or Excel formula interpretation."""
    clean_text = ILLEGAL_CHARACTERS_RE.sub("", str(text))
    cell.value = clean_text
    cell.data_type = "s"


def _apply_border_to_row_range(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    row: int,
    start_col: int,
    end_col: int,
    border: Border,
) -> None:
    for col_idx in range(start_col, end_col + 1):
        ws.cell(row=row, column=col_idx).border = border


def _estimate_wrapped_row_height(
    text: str,
    col_width: float,
    *,
    line_height: float = 15.5,
    padding: float = 8.0,
    min_height: float = 22.0,
    max_height: float = 180.0,
) -> float:
    usable_chars = max(10.0, col_width - 3.0)
    raw_lines = str(text).splitlines() or [""]
    wrapped_lines = sum(max(1, math.ceil(len(line) / usable_chars)) for line in raw_lines)
    return min(max_height, max(min_height, wrapped_lines * line_height + padding))


def _autofit_columns(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    *,
    min_width: int = 12,
    max_width: int = 56,
) -> None:
    multi_col_merged_coords: set[tuple[int, int]] = set()
    for rng in ws.merged_cells.ranges:
        if rng.max_col > rng.min_col:
            for r in range(rng.min_row, rng.max_row + 1):
                for c in range(rng.min_col, rng.max_col + 1):
                    multi_col_merged_coords.add((r, c))

    for col_cells in ws.columns:
        col_idx = col_cells[0].column
        if col_idx is None:
            continue
        max_len = 0
        for cell in col_cells:
            if cell.value is None or (cell.row, cell.column) in multi_col_merged_coords:
                continue
            lines = str(cell.value).splitlines() or [""]
            longest_line = max(len(line) for line in lines)
            if longest_line > max_len:
                max_len = longest_line
        ws.column_dimensions[get_column_letter(col_idx)].width = min(
            max_width,
            max(min_width, max_len + 3),
        )


def export_lab_report_excel(
    records: list[MeasurementRecord],
    current_op: ContactOperatingPoint,
    lang: Lang,
    student_notes: str = "",
) -> bytes:
    """Generate a bilingual, student-ready multi-sheet Excel (.xlsx) laboratory report."""
    r_labels = report_labels(lang)
    u_labels = ui_labels(lang)
    headers = export_headers(lang)
    guide = get_lab_guide(lang)
    mat = get_material(current_op.material_id)
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S UTC")

    wb = openpyxl.Workbook()

    # Shared styles
    navy_fill = PatternFill(start_color="1B4F72", end_color="1B4F72", fill_type="solid")
    sub_fill = PatternFill(start_color="EBF3FA", end_color="EBF3FA", fill_type="solid")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    thin_side = Side(border_style="thin", color="CBD5E1")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    section_font = Font(name="Calibri", size=12, bold=True, color="1B4F72")
    title_font = Font(name="Calibri", size=14, bold=True, color="0F172A")
    subtitle_font = Font(name="Calibri", size=10, italic=True, color="475569")
    bold_font = Font(name="Calibri", size=10.5, bold=True, color="0F172A")
    body_font = Font(name="Calibri", size=10.5, color="0F172A")

    # ------------------------------------------------------------------
    # Sheet 1: Measurements table (clean tabular format for Excel plots)
    # ------------------------------------------------------------------
    ws_data = wb.active
    assert ws_data is not None
    ws_data.title = r_labels["excel_sheet_measurements"]

    df = records_to_dataframe(records, lang)
    col_names = list(df.columns)
    ws_data.append(col_names)
    ws_data.row_dimensions[1].height = 26
    for col_idx in range(1, len(col_names) + 1):
        cell = ws_data.cell(row=1, column=col_idx)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = cell_border

    for row_offset, (_, row) in enumerate(df.iterrows(), start=2):
        for col_idx, field_key in enumerate(_EXPORT_FIELD_ORDER, start=1):
            col_name = headers[field_key]
            val = row[col_name]
            cell = ws_data.cell(row=row_offset, column=col_idx)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cell.value = val
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if field_key in _EXCEL_NUM_FORMATS:
                    cell.number_format = _EXCEL_NUM_FORMATS[field_key]
            else:
                _write_safe_text_cell(cell, str(val))
                cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.font = body_font
            cell.border = cell_border
            if row_offset % 2 == 1:
                cell.fill = zebra_fill

    ws_data.freeze_panes = "A2"
    _autofit_columns(ws_data, min_width=11, max_width=32)

    # ------------------------------------------------------------------
    # Sheet 2: Lab Report Summary, Operating Point, Notes & Questions
    # ------------------------------------------------------------------
    ws_rep = wb.create_sheet(title=r_labels["excel_sheet_summary"])

    row_cursor = 1
    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=1), r_labels["title"])
    ws_rep.cell(row=row_cursor, column=1).font = title_font
    ws_rep.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=3)
    row_cursor += 1

    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=1), r_labels["subtitle"])
    ws_rep.cell(row=row_cursor, column=1).font = subtitle_font
    ws_rep.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=3)
    row_cursor += 1

    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=1), r_labels["generated_at"])
    ws_rep.cell(row=row_cursor, column=1).font = bold_font
    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=2), now_iso)
    ws_rep.cell(row=row_cursor, column=2).font = body_font
    row_cursor += 2

    # Stand configuration section
    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=1), r_labels["stand_params_heading"])
    ws_rep.cell(row=row_cursor, column=1).font = section_font
    ws_rep.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=3)
    row_cursor += 1

    c_h1 = ws_rep.cell(row=row_cursor, column=1)
    c_h2 = ws_rep.cell(row=row_cursor, column=2)
    _write_safe_text_cell(c_h1, r_labels["excel_parameter_col"])
    _write_safe_text_cell(c_h2, r_labels["excel_value_col"])
    for c_idx in range(1, 4):
        cell = ws_rep.cell(row=row_cursor, column=c_idx)
        cell.fill = navy_fill
        cell.font = header_font
    _apply_border_to_row_range(ws_rep, row_cursor, 1, 3, cell_border)
    ws_rep.merge_cells(start_row=row_cursor, start_column=2, end_row=row_cursor, end_column=3)
    row_cursor += 1

    stand_rows = [
        (u_labels["material_label"], f"{material_label(lang, mat)} ({material_source_label(lang, mat)})"),
        (u_labels["surface_label"], surface_label(lang, current_op.surface)),
        (u_labels["force_label"], f"{current_op.force_n:.2f} N"),
        (u_labels["peak_force_label"], f"{current_op.peak_force_n:.2f} N"),
        (u_labels["direction_label"], direction_label(lang, current_op.direction)),
        (u_labels["current_label"], f"{current_op.current_a:.2f} A"),
        (u_labels["ambient_temp_label"], f"{current_op.ambient_temp_c:.2f} °C"),
        (
            u_labels["fan_label"],
            f"{r_labels['yes'] if current_op.fan_on else r_labels['no']} "
            f"({u_labels['kpi_tau_th']}: {current_op.tau_th_s:.1f} s)",
        ),
    ]
    for param_lbl, param_val in stand_rows:
        c1 = ws_rep.cell(row=row_cursor, column=1)
        c2 = ws_rep.cell(row=row_cursor, column=2)
        _write_safe_text_cell(c1, param_lbl)
        _write_safe_text_cell(c2, param_val)
        c1.font = bold_font
        c2.font = body_font
        c1.fill = sub_fill
        c1.alignment = Alignment(vertical="center", wrap_text=True)
        c2.alignment = Alignment(vertical="center", wrap_text=True)
        ws_rep.merge_cells(start_row=row_cursor, start_column=2, end_row=row_cursor, end_column=3)
        _apply_border_to_row_range(ws_rep, row_cursor, 1, 3, cell_border)
        ws_rep.row_dimensions[row_cursor].height = max(
            _estimate_wrapped_row_height(param_lbl, 36.0, min_height=21.0),
            _estimate_wrapped_row_height(param_val, 108.0, min_height=21.0),
        )
        row_cursor += 1

    row_cursor += 1

    # Current operating point section
    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=1), r_labels["current_op_heading"])
    ws_rep.cell(row=row_cursor, column=1).font = section_font
    ws_rep.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=3)
    row_cursor += 1

    c_h1 = ws_rep.cell(row=row_cursor, column=1)
    c_h2 = ws_rep.cell(row=row_cursor, column=2)
    _write_safe_text_cell(c_h1, r_labels["excel_parameter_col"])
    _write_safe_text_cell(c_h2, r_labels["excel_value_col"])
    for c_idx in range(1, 4):
        cell = ws_rep.cell(row=row_cursor, column=c_idx)
        cell.fill = navy_fill
        cell.font = header_font
    _apply_border_to_row_range(ws_rep, row_cursor, 1, 3, cell_border)
    ws_rep.merge_cells(start_row=row_cursor, start_column=2, end_row=row_cursor, end_column=3)
    row_cursor += 1

    op_rows = [
        (u_labels["kpi_rc"], f"{current_op.r_c_ohm * 1000.0:.4f} mΩ"),
        (u_labels["kpi_rs"], f"{current_op.r_s_ohm * 1000.0:.4f} mΩ"),
        (u_labels["kpi_rp"], f"{current_op.r_p_ohm * 1000.0:.4f} mΩ"),
        (u_labels["kpi_uc"], f"{current_op.u_c_v * 1000.0:.3f} mV"),
        (u_labels["kpi_power"], f"{current_op.power_w:.4f} W"),
        (u_labels["kpi_temp"], f"{current_op.theta_c_c:.2f} °C"),
        (u_labels["kpi_delta_t"], f"{current_op.delta_t_k:.2f} K"),
        (u_labels["kpi_u_limit"], f"{current_op.u_limit_v * 1000.0:.2f} mV"),
        (u_labels["kpi_spot_radius"], f"{current_op.spot_radius_um:.2f} µm"),
        (u_labels["kpi_status"], status_label(lang, current_op.thermal_status)),
        (
            r_labels["measurements_heading"],
            str(len(records)) if records else r_labels["no_measurements"],
        ),
    ]
    for metric_lbl, metric_val in op_rows:
        c1 = ws_rep.cell(row=row_cursor, column=1)
        c2 = ws_rep.cell(row=row_cursor, column=2)
        _write_safe_text_cell(c1, metric_lbl)
        _write_safe_text_cell(c2, metric_val)
        c1.font = bold_font
        c2.font = body_font
        c1.fill = sub_fill
        c1.alignment = Alignment(vertical="center", wrap_text=True)
        c2.alignment = Alignment(vertical="center", wrap_text=True)
        ws_rep.merge_cells(start_row=row_cursor, start_column=2, end_row=row_cursor, end_column=3)
        _apply_border_to_row_range(ws_rep, row_cursor, 1, 3, cell_border)
        ws_rep.row_dimensions[row_cursor].height = max(
            _estimate_wrapped_row_height(metric_lbl, 36.0, min_height=21.0),
            _estimate_wrapped_row_height(metric_val, 108.0, min_height=21.0),
        )
        row_cursor += 1

    row_cursor += 1

    # Student notes section
    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=1), r_labels["notes_heading"])
    ws_rep.cell(row=row_cursor, column=1).font = section_font
    ws_rep.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=3)
    row_cursor += 1

    notes_text = student_notes.strip() if student_notes.strip() else "—"
    notes_cell = ws_rep.cell(row=row_cursor, column=1)
    _write_safe_text_cell(notes_cell, notes_text)
    notes_cell.font = body_font
    notes_cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws_rep.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=3)
    _apply_border_to_row_range(ws_rep, row_cursor, 1, 3, cell_border)
    ws_rep.row_dimensions[row_cursor].height = _estimate_wrapped_row_height(
        notes_text,
        col_width=142.0,
        min_height=28.0,
        max_height=180.0,
    )
    row_cursor += 2

    # Verification questions section
    _write_safe_text_cell(ws_rep.cell(row=row_cursor, column=1), r_labels["questions_heading"])
    ws_rep.cell(row=row_cursor, column=1).font = section_font
    ws_rep.merge_cells(start_row=row_cursor, start_column=1, end_row=row_cursor, end_column=3)
    row_cursor += 1

    q_headings = (headers["index"], r_labels["excel_topic_col"], r_labels["excel_question_col"])
    for c_idx, heading in enumerate(q_headings, start=1):
        c = ws_rep.cell(row=row_cursor, column=c_idx)
        _write_safe_text_cell(c, heading)
        c.fill = navy_fill
        c.font = header_font
        c.border = cell_border
    row_cursor += 1

    for q in guide.questions:
        c1 = ws_rep.cell(row=row_cursor, column=1)
        c2 = ws_rep.cell(row=row_cursor, column=2)
        c3 = ws_rep.cell(row=row_cursor, column=3)
        _write_safe_text_cell(c1, f"Q{q.number}")
        _write_safe_text_cell(c2, q.topic)
        _write_safe_text_cell(c3, q.question)
        c1.font = bold_font
        c2.font = body_font
        c3.font = body_font
        c1.alignment = Alignment(horizontal="center", vertical="top")
        c2.alignment = Alignment(vertical="top", wrap_text=True)
        c3.alignment = Alignment(vertical="top", wrap_text=True)
        for c in (c1, c2, c3):
            c.border = cell_border
        ws_rep.row_dimensions[row_cursor].height = max(
            _estimate_wrapped_row_height(q.topic, 34.0, min_height=34.0),
            _estimate_wrapped_row_height(q.question, 76.0, min_height=34.0),
        )
        row_cursor += 1

    ws_rep.column_dimensions["A"].width = 36
    ws_rep.column_dimensions["B"].width = 34
    ws_rep.column_dimensions["C"].width = 76

    # ------------------------------------------------------------------
    # Sheet 3: Hysteresis Analysis (included when both ↑ and ↓ exist)
    # ------------------------------------------------------------------
    if _has_hysteresis_directions(records):
        ws_hyst = wb.create_sheet(title=r_labels["excel_sheet_hysteresis"])
        _write_safe_text_cell(ws_hyst.cell(row=1, column=1), r_labels["hysteresis_heading"])
        ws_hyst.cell(row=1, column=1).font = title_font
        ws_hyst.merge_cells("A1:G1")

        _write_safe_text_cell(ws_hyst.cell(row=2, column=1), r_labels["hysteresis_summary"])
        ws_hyst.cell(row=2, column=1).font = subtitle_font
        ws_hyst.cell(row=2, column=1).alignment = Alignment(vertical="top", wrap_text=True)
        ws_hyst.merge_cells("A2:G2")
        ws_hyst.row_dimensions[2].height = _estimate_wrapped_row_height(
            r_labels["hysteresis_summary"],
            col_width=116.0,
            min_height=36.0,
        )

        pairs = _compute_hysteresis_pairs(records, lang)
        if pairs:
            hyst_headers = [
                headers["material"],
                headers["surface"],
                headers["force_n"],
                "Rc↑ [mΩ]",
                "Rc↓ [mΩ]",
                "ΔRc = Rc↑ − Rc↓ [mΩ]",
                "ΔRc / Rc↑ [%]",
            ]
            for c_idx, h_text in enumerate(hyst_headers, start=1):
                c = ws_hyst.cell(row=4, column=c_idx)
                _write_safe_text_cell(c, h_text)
                c.fill = navy_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                c.border = cell_border
            ws_hyst.row_dimensions[4].height = 24

            for r_idx, pair in enumerate(pairs, start=5):
                vals = (
                    (pair["material"], None),
                    (pair["surface"], None),
                    (pair["force_n"], "0.00"),
                    (pair["rc_inc_mohm"], "0.0000"),
                    (pair["rc_dec_mohm"], "0.0000"),
                    (pair["diff_mohm"], "0.0000"),
                    (pair["diff_pct"], "0.00"),
                )
                for c_idx, (val, num_fmt) in enumerate(vals, start=1):
                    c = ws_hyst.cell(row=r_idx, column=c_idx)
                    if isinstance(val, (int, float)):
                        c.value = float(val)
                        c.alignment = Alignment(horizontal="right", vertical="center")
                        if num_fmt:
                            c.number_format = num_fmt
                    else:
                        _write_safe_text_cell(c, str(val))
                        c.alignment = Alignment(horizontal="left", vertical="center")
                    c.font = body_font
                    c.border = cell_border
                    if r_idx % 2 == 0:
                        c.fill = zebra_fill

            ws_hyst.freeze_panes = "A5"
            _autofit_columns(ws_hyst, min_width=14, max_width=32)
        else:
            note_cell = ws_hyst.cell(row=4, column=1)
            _write_safe_text_cell(note_cell, r_labels["hysteresis_no_pairs"])
            note_cell.font = body_font
            note_cell.fill = sub_fill
            note_cell.alignment = Alignment(vertical="center", wrap_text=True)
            ws_hyst.merge_cells("A4:G4")
            _apply_border_to_row_range(ws_hyst, 4, 1, 7, cell_border)
            ws_hyst.row_dimensions[4].height = _estimate_wrapped_row_height(
                r_labels["hysteresis_no_pairs"],
                col_width=116.0,
                min_height=34.0,
            )
            for col_letter in ("A", "B", "C", "D", "E", "F", "G"):
                ws_hyst.column_dimensions[col_letter].width = 18

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


__all__ = [
    "MeasurementRecord",
    "export_lab_report_excel",
    "export_records_csv",
    "record_from_operating_point",
    "records_to_dataframe",
]
