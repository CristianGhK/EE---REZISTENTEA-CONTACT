"""Tests for measurement records and bilingual CSV and Excel (.xlsx) exports."""

from __future__ import annotations

import io

import openpyxl
import pandas as pd
import pytest

import contact_lab.exports as exports_mod
from contact_lab.exports import (
    MeasurementRecord,
    export_lab_report_excel,
    export_records_csv,
    record_from_operating_point,
    records_to_dataframe,
)
from contact_lab.i18n import (
    Lang,
    direction_label,
    export_headers,
    material_label,
    material_source_label,
    report_labels,
    status_label,
    surface_label,
)
from contact_lab.lab_guide import get_lab_guide
from contact_lab.materials import get_material
from contact_lab.physics import ContactOperatingPoint, evaluate_operating_point


def _sample_records() -> tuple[list[MeasurementRecord], ContactOperatingPoint]:
    op_asc = evaluate_operating_point(
        "copper_clean",
        force_n=50.0,
        current_a=30.0,
        surface="oxidized",
        direction="increasing",
        peak_force_n=50.0,
        ambient_temp_c=22.0,
        fan_on=True,
    )
    op_desc = evaluate_operating_point(
        "copper_clean",
        force_n=50.0,
        current_a=30.0,
        surface="oxidized",
        direction="decreasing",
        peak_force_n=300.0,
        ambient_temp_c=22.0,
        fan_on=False,
    )
    rec1 = record_from_operating_point(1, op_asc, timestamp_iso="2026-12-07T10:00:00+00:00")
    rec2 = record_from_operating_point(2, op_desc, timestamp_iso="2026-12-07T10:05:00+00:00")
    return [rec1, rec2], op_desc


def _collect_workbook_strings(wb: openpyxl.Workbook) -> list[str]:
    texts: list[str] = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if val is not None:
                    texts.append(str(val))
    return texts


def test_only_csv_and_excel_exporters_are_exposed() -> None:
    assert not hasattr(exports_mod, "export_lab_report_markdown")
    assert not hasattr(exports_mod, "export_lab_report_html")
    assert hasattr(exports_mod, "export_records_csv")
    assert hasattr(exports_mod, "export_lab_report_excel")


def test_record_from_operating_point_fields() -> None:
    op = evaluate_operating_point("silver", force_n=100.0, current_a=25.0, surface="clean")
    rec_auto = record_from_operating_point(1, op)
    assert isinstance(rec_auto, MeasurementRecord)
    assert rec_auto.index == 1
    assert "T" in rec_auto.timestamp_iso
    assert rec_auto.material_id == "silver"
    assert rec_auto.r_c_ohm == pytest.approx(op.r_c_ohm)
    assert rec_auto.u_c_v == pytest.approx(op.u_c_v)

    rec_fixed = record_from_operating_point(3, op, timestamp_iso="2026-12-07T12:00:00Z")
    assert rec_fixed.index == 3
    assert rec_fixed.timestamp_iso == "2026-12-07T12:00:00Z"


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_records_to_dataframe_empty_and_populated(lang: Lang) -> None:
    headers = export_headers(lang)
    r_labels = report_labels(lang)

    empty_df = records_to_dataframe([], lang)
    assert empty_df.empty
    assert list(empty_df.columns) == list(headers.values())

    records, _ = _sample_records()
    df = records_to_dataframe(records, lang)
    assert len(df) == 2
    assert list(df.columns) == list(headers.values())

    rec0 = records[0]
    mat = get_material(rec0.material_id)
    assert df[headers["index"]].iloc[0] == 1
    assert df[headers["material"]].iloc[0] == material_label(lang, mat)
    assert df[headers["surface"]].iloc[0] == surface_label(lang, rec0.surface)
    assert df[headers["direction"]].iloc[0] == direction_label(lang, rec0.direction)
    assert df[headers["fan_on"]].iloc[0] == r_labels["yes"]
    assert df[headers["fan_on"]].iloc[1] == r_labels["no"]
    assert df[headers["thermal_status"]].iloc[0] == status_label(lang, rec0.thermal_status)

    # Unit conversions: Ohm -> mOhm, V -> mV
    assert df[headers["r_s_mohm"]].iloc[0] == pytest.approx(rec0.r_s_ohm * 1000.0, rel=1e-12)
    assert df[headers["r_p_mohm"]].iloc[0] == pytest.approx(rec0.r_p_ohm * 1000.0, rel=1e-12)
    assert df[headers["r_c_mohm"]].iloc[0] == pytest.approx(rec0.r_c_ohm * 1000.0, rel=1e-12)
    assert df[headers["u_c_mv"]].iloc[0] == pytest.approx(rec0.u_c_v * 1000.0, rel=1e-12)


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_export_records_csv_utf8_sig_roundtrip(lang: Lang) -> None:
    records, _ = _sample_records()
    headers = export_headers(lang)

    csv_bytes = export_records_csv(records, lang)
    assert isinstance(csv_bytes, bytes)
    assert csv_bytes.startswith(b"\xef\xbb\xbf")

    decoded = csv_bytes.decode("utf-8-sig")
    assert headers["r_c_mohm"] in decoded
    assert headers["u_c_mv"] in decoded

    df_back = pd.read_csv(io.BytesIO(csv_bytes), encoding="utf-8-sig")
    assert len(df_back) == 2
    assert list(df_back.columns) == list(headers.values())
    assert df_back[headers["r_c_mohm"]].iloc[0] == pytest.approx(records[0].r_c_ohm * 1000.0, rel=1e-9)

    if lang == "ro":
        assert "ă" in decoded.lower() or "ș" in decoded.lower() or "ț" in decoded.lower()


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_export_lab_report_excel_sheets_roundtrip_and_hysteresis(lang: Lang) -> None:
    records, op_desc = _sample_records()
    r_labels = report_labels(lang)
    headers = export_headers(lang)
    guide = get_lab_guide(lang)

    # 1. Empty records: Measurements + Lab Report only (no hysteresis sheet)
    xlsx_empty = export_lab_report_excel([], op_desc, lang, student_notes="")
    assert isinstance(xlsx_empty, bytes)
    assert xlsx_empty.startswith(b"PK\x03\x04")
    wb_empty = openpyxl.load_workbook(io.BytesIO(xlsx_empty))
    assert wb_empty.sheetnames == [
        r_labels["excel_sheet_measurements"],
        r_labels["excel_sheet_summary"],
    ]
    empty_df = pd.read_excel(io.BytesIO(xlsx_empty), sheet_name=r_labels["excel_sheet_measurements"])
    assert empty_df.empty
    assert list(empty_df.columns) == list(headers.values())
    summary_blob_empty = "\n".join(_collect_workbook_strings(wb_empty))
    assert r_labels["no_measurements"] in summary_blob_empty
    for q in guide.questions:
        assert f"Q{q.number}" in summary_blob_empty

    # 2. Single-direction record: still no hysteresis sheet
    xlsx_asc = export_lab_report_excel([records[0]], op_desc, lang, student_notes="Single pass")
    wb_asc = openpyxl.load_workbook(io.BytesIO(xlsx_asc))
    assert wb_asc.sheetnames == [
        r_labels["excel_sheet_measurements"],
        r_labels["excel_sheet_summary"],
    ]
    assert "Single pass" in "\n".join(_collect_workbook_strings(wb_asc))

    # 3. Full hysteresis dataset: includes Measurements, Lab Report, and Hysteresis Analysis sheets
    notes = "Observații test: Rc↓ < Rc↑ la 50 N."
    xlsx_full = export_lab_report_excel(records, op_desc, lang, student_notes=notes)
    wb_full = openpyxl.load_workbook(io.BytesIO(xlsx_full))
    assert wb_full.sheetnames == [
        r_labels["excel_sheet_measurements"],
        r_labels["excel_sheet_summary"],
        r_labels["excel_sheet_hysteresis"],
    ]

    df_back = pd.read_excel(io.BytesIO(xlsx_full), sheet_name=r_labels["excel_sheet_measurements"])
    assert len(df_back) == 2
    assert list(df_back.columns) == list(headers.values())
    assert df_back[headers["r_c_mohm"]].iloc[0] == pytest.approx(records[0].r_c_ohm * 1000.0, rel=1e-9)
    assert df_back[headers["r_c_mohm"]].iloc[1] == pytest.approx(records[1].r_c_ohm * 1000.0, rel=1e-9)

    ws_hyst = wb_full[r_labels["excel_sheet_hysteresis"]]
    assert ws_hyst["A1"].value == r_labels["hysteresis_heading"]
    assert ws_hyst["A2"].value == r_labels["hysteresis_summary"]
    assert ws_hyst["D4"].value == "Rc↑ [mΩ]"
    assert ws_hyst["E4"].value == "Rc↓ [mΩ]"
    assert float(ws_hyst["C5"].value) == pytest.approx(50.0)
    assert float(ws_hyst["D5"].value) > float(ws_hyst["E5"].value)
    assert float(ws_hyst["F5"].value) > 0.0

    full_blob = "\n".join(_collect_workbook_strings(wb_full))
    assert r_labels["title"] in full_blob
    assert notes in full_blob


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_export_lab_report_excel_formula_injection_safe_and_clean_notation(lang: Lang) -> None:
    records, op_desc = _sample_records()
    mat = get_material(op_desc.material_id)
    expected_src = material_source_label(lang, mat)

    formula_like_note = "=SUM(A1:A10)\nRc = f(Fc) & <test>"
    xlsx_bytes = export_lab_report_excel(records, op_desc, lang, student_notes=formula_like_note)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)

    ws_rep = wb[report_labels(lang)["excel_sheet_summary"]]
    note_cells = [
        cell
        for row in ws_rep.iter_rows()
        for cell in row
        if cell.value == formula_like_note
    ]
    assert len(note_cells) == 1
    assert note_cells[0].data_type == "s"

    all_text = "\n".join(_collect_workbook_strings(wb))
    assert expected_src in all_text
    for forbidden in ("PDF", "Tab. 2.1", "Tab. 2.2", "Fig. 2.2", "Eq. 2.", "§", "θad^c"):
        assert forbidden not in all_text


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_export_lab_report_excel_control_chars_unmatched_hysteresis_and_row_heights(lang: Lang) -> None:
    r_labels = report_labels(lang)
    op_asc = evaluate_operating_point("copper_clean", force_n=100.0, current_a=25.0, direction="increasing")
    op_desc = evaluate_operating_point(
        "copper_clean", force_n=75.0, current_a=25.0, direction="decreasing", peak_force_n=200.0
    )
    unmatched_records = [
        record_from_operating_point(1, op_asc, timestamp_iso="2026-12-07T10:00:00+00:00"),
        record_from_operating_point(2, op_desc, timestamp_iso="2026-12-07T10:01:00+00:00"),
    ]

    # Notes containing XML-illegal control chars (e.g., copied from PDF) and long single paragraph
    tricky_note = "Observatie\x0bcu\x0ccaractere\x00ascunse " + ("rezistenta de contact scade cu forta " * 12)
    xlsx_bytes = export_lab_report_excel(unmatched_records, op_desc, lang, student_notes=tricky_note)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))

    # Sheet 2: dynamic heights prevent clipping for long single-paragraph notes and 3-line questions,
    # and all cells across merged notes box A:C receive full borders.
    ws_rep = wb[r_labels["excel_sheet_summary"]]
    notes_row_idx = next(
        cell.row
        for row in ws_rep.iter_rows()
        for cell in row
        if isinstance(cell.value, str) and cell.value.startswith("Observatiecucaractereascunse")
    )
    assert ws_rep.row_dimensions[notes_row_idx].height >= 50.0
    for col_idx in (1, 2, 3):
        assert ws_rep.cell(row=notes_row_idx, column=col_idx).border.bottom.style == "thin"

    q1_row_idx = next(
        cell.row
        for row in ws_rep.iter_rows()
        for cell in row
        if cell.value == "Q1"
    )
    assert ws_rep.row_dimensions[q1_row_idx].height >= 45.0

    # Sheet 3: unmatched ↑/↓ directions show localized notice instead of blank frozen table
    ws_hyst = wb[r_labels["excel_sheet_hysteresis"]]
    assert ws_hyst["A4"].value == r_labels["hysteresis_no_pairs"]
    assert ws_hyst.freeze_panes is None
