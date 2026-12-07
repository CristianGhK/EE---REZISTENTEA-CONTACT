"""Tests for measurement records and bilingual CSV, Markdown, and HTML exports."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from contact_lab.exports import (
    MeasurementRecord,
    export_lab_report_html,
    export_lab_report_markdown,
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
from contact_lab.physics import evaluate_operating_point


def _sample_records() -> tuple[list[MeasurementRecord], object]:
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
        # Preserve Romanian diacritics across UTF-8-sig CSV roundtrip
        assert "ă" in decoded.lower() or "ș" in decoded.lower() or "ț" in decoded.lower()


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_export_lab_report_markdown(lang: Lang) -> None:
    records, op_desc = _sample_records()
    r_labels = report_labels(lang)
    guide = get_lab_guide(lang)

    # Without measurements or hysteresis
    md_empty = export_lab_report_markdown([], op_desc, lang, student_notes="")
    assert f"# {r_labels['title']}" in md_empty
    assert r_labels["no_measurements"] in md_empty
    assert r_labels["hysteresis_heading"] not in md_empty
    for q in guide.questions:
        assert f"Q{q.number}" in md_empty

    # With ascending-only record -> still no hysteresis section
    md_asc_only = export_lab_report_markdown([records[0]], op_desc, lang, student_notes="Single pass")
    assert r_labels["no_measurements"] not in md_asc_only
    assert r_labels["hysteresis_heading"] not in md_asc_only
    assert "Single pass" in md_asc_only

    # With both ascending and descending records -> hysteresis comparison included
    notes = "Observații test: Rc↓ < Rc↑ la 50 N."
    md_full = export_lab_report_markdown(records, op_desc, lang, student_notes=notes)
    assert r_labels["hysteresis_heading"] in md_full
    assert r_labels["hysteresis_summary"] in md_full
    assert "Rc↑ [mΩ]" in md_full
    assert "Rc↓ [mΩ]" in md_full
    assert notes in md_full


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_export_lab_report_html_structure_and_escaping(lang: Lang) -> None:
    records, op_desc = _sample_records()
    r_labels = report_labels(lang)

    malicious_notes = '<script>alert("xss")</script>\nLine 2 & <test>'
    html_doc = export_lab_report_html(records, op_desc, lang, student_notes=malicious_notes)

    assert html_doc.startswith("<!DOCTYPE html>")
    assert f'<html lang="{lang}">' in html_doc
    assert '<meta charset="utf-8">' in html_doc
    assert r_labels["title"] in html_doc
    assert r_labels["hysteresis_heading"] in html_doc
    assert r_labels["questions_heading"] in html_doc

    # Escaping verification
    assert "<script>alert" not in html_doc
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_doc
    assert "&amp; &lt;test&gt;" in html_doc
    assert "<br>" in html_doc

    # Empty records HTML variant
    html_empty = export_lab_report_html([], op_desc, lang)
    assert r_labels["no_measurements"] in html_empty
    assert r_labels["hysteresis_heading"] not in html_empty


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_exported_reports_omit_pdf_references_and_raw_caret(lang: Lang) -> None:
    records, op_desc = _sample_records()
    mat = get_material(op_desc.material_id)
    expected_src = material_source_label(lang, mat)

    md_doc = export_lab_report_markdown(records, op_desc, lang, student_notes="Test note")
    html_doc = export_lab_report_html(records, op_desc, lang, student_notes="Test note")

    for doc in (md_doc, html_doc):
        assert expected_src in doc
        for forbidden in ("PDF", "Tab. 2.1", "Tab. 2.2", "Fig. 2.2", "Eq. 2.", "§", "θad^c"):
            assert forbidden not in doc
