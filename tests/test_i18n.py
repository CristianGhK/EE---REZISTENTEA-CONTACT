"""Tests for bilingual i18n dictionary, typed helpers, and L4 lab guide."""

from __future__ import annotations

from typing import Any

import pytest

from contact_lab.i18n import (
    TRANSLATIONS,
    Lang,
    direction_label,
    export_headers,
    material_label,
    material_source_label,
    plot_labels,
    report_labels,
    schematic_labels,
    status_label,
    surface_label,
    t,
    ui_labels,
)
from contact_lab.lab_guide import LabGuideContent, get_lab_guide
from contact_lab.materials import MATERIALS, SURFACE_CONDITIONS


def _collect_paths(tree: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    paths: dict[str, Any] = {}
    for key, val in tree.items():
        full = f"{prefix}.{key}" if prefix else key
        if isinstance(val, dict):
            paths.update(_collect_paths(val, full))
        else:
            paths[full] = val
    return paths


def test_translations_recursive_key_parity_and_non_empty() -> None:
    ro_paths = _collect_paths(TRANSLATIONS["ro"])
    en_paths = _collect_paths(TRANSLATIONS["en"])

    assert set(ro_paths.keys()) == set(en_paths.keys())
    assert len(ro_paths) > 100

    for key, val in ro_paths.items():
        assert isinstance(val, str), f"RO key {key} must be str"
        assert val.strip() != "", f"RO key {key} is empty"
    for key, val in en_paths.items():
        assert isinstance(val, str), f"EN key {key} must be str"
        assert val.strip() != "", f"EN key {key} is empty"


def test_romanian_diacritics_present() -> None:
    ro_text = " ".join(str(v) for v in _collect_paths(TRANSLATIONS["ro"]).values())
    for ch in ("ă", "â", "î", "ș", "ț"):
        assert ch in ro_text.lower(), f"Expected Romanian diacritic {ch!r} in RO translations"


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_spec_required_keys_in_all_typed_helpers(lang: Lang) -> None:
    required_plot_keys = {
        "rc_title",
        "rc_x_axis",
        "rc_y_axis",
        "rc_asc_trace",
        "rc_desc_trace",
        "rc_op_point",
        "rc_recorded_points",
        "rc_empty_hint",
        "uc_title",
        "uc_x_axis",
        "uc_y_axis",
        "uc_trace",
        "uc_limit_trace",
        "uc_op_point",
        "tt_title",
        "tt_x_axis",
        "tt_y_axis",
        "tt_trace",
        "tt_tp_ref",
        "tt_dt10_ref",
        "tt_steady_ref",
        "tt_admissible_ref",
    }
    required_export_keys = {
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
    }
    required_report_keys = {
        "title",
        "subtitle",
        "generated_at",
        "stand_params_heading",
        "current_op_heading",
        "measurements_heading",
        "no_measurements",
        "hysteresis_heading",
        "hysteresis_summary",
        "hysteresis_no_pairs",
        "notes_heading",
        "questions_heading",
        "yes",
        "no",
        "excel_sheet_measurements",
        "excel_sheet_summary",
        "excel_sheet_hysteresis",
        "excel_parameter_col",
        "excel_value_col",
        "excel_topic_col",
        "excel_question_col",
    }
    required_schematic_keys = {
        "fixed_contact",
        "moving_contact",
        "current_lines",
        "oxide_film",
        "clean_interface",
        "fan_on",
        "fan_off",
        "force_label",
        "current_label",
        "temp_label",
        "resistance_label",
        "voltage_label",
        "asc_badge",
        "desc_badge",
        "tip_force_inc",
        "tip_force_dec",
        "tip_toggle_fan",
        "tip_cycle_material",
        "tip_cycle_surface",
        "tip_current_inc",
        "tip_current_dec",
    }
    required_ui_keys = {
        "app_title",
        "app_subtitle",
        "course_badge",
        "lang_label",
        "stand_mode_label",
        "stand_mode_lab",
        "stand_mode_ext",
        "controls_header",
        "material_label",
        "surface_label",
        "force_label",
        "direction_label",
        "peak_force_label",
        "current_label",
        "ambient_temp_label",
        "fan_label",
        "reset_btn",
        "kpi_rc",
        "kpi_rs",
        "kpi_rp",
        "kpi_uc",
        "kpi_power",
        "kpi_temp",
        "kpi_delta_t",
        "kpi_status",
        "plots_header",
        "log_scale_label",
        "clear_rc_plot_btn",
        "rc_points_count_label",
        "tab_rc",
        "tab_uc",
        "tab_tt",
        "tab_recording",
        "tab_guide",
        "record_point_btn",
        "record_loop_btn",
        "delete_last_btn",
        "clear_table_btn",
        "export_csv_btn",
        "export_excel_btn",
        "notes_label",
        "empty_table_msg",
    }

    p_labels = plot_labels(lang)
    e_headers = export_headers(lang)
    r_labels = report_labels(lang)
    s_labels = schematic_labels(lang)
    u_labels = ui_labels(lang)

    assert required_plot_keys <= set(p_labels.keys())
    assert required_export_keys <= set(e_headers.keys())
    assert required_report_keys <= set(r_labels.keys())
    assert required_schematic_keys <= set(s_labels.keys())
    assert required_ui_keys <= set(u_labels.keys())
    assert "export_md_btn" not in u_labels
    assert "export_html_btn" not in u_labels

    for mapping in (p_labels, e_headers, r_labels, s_labels, u_labels):
        for k, v in mapping.items():
            assert isinstance(v, str) and v.strip(), f"Empty value for {k} in {lang}"


def test_t_dotted_and_flat_lookup_and_errors() -> None:
    assert t("ro", "plots.rc_title") == plot_labels("ro")["rc_title"]
    assert t("en", "plots.rc_title") == plot_labels("en")["rc_title"]
    assert t("ro", "rc_title") == plot_labels("ro")["rc_title"]
    assert t("en", "app_title") == ui_labels("en")["app_title"]
    assert t("ro", "schematic.fan_on") == schematic_labels("ro")["fan_on"]

    with pytest.raises(ValueError):
        t("fr", "app_title")  # type: ignore[arg-type]
    with pytest.raises(KeyError):
        t("en", "nonexistent.key")


def test_domain_label_helpers() -> None:
    for mat in MATERIALS.values():
        ro_lbl = material_label("ro", mat)
        en_lbl = material_label("en", mat)
        assert ro_lbl == mat.name_ro
        assert en_lbl == mat.name_en
        assert ro_lbl != en_lbl

    for surf in SURFACE_CONDITIONS:
        assert surface_label("ro", surf) != surface_label("en", surf)

    assert direction_label("ro", "increasing") != direction_label("en", "increasing")
    assert direction_label("ro", "decreasing") != direction_label("en", "decreasing")

    for status in ("normal", "warning", "critical"):
        assert status_label("ro", status) != status_label("en", status)


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_lab_guide_completeness(lang: Lang) -> None:
    guide = get_lab_guide(lang)
    assert isinstance(guide, LabGuideContent)
    assert guide.title.strip()
    assert guide.objective.strip()

    specs_blob = " ".join(guide.hardware_specs)
    for token in ("220", "6 V", "300 W", "50 A", "500 N", "PT100", "5 Hz"):
        assert token in specs_blob, f"Missing hardware spec token {token!r} in {lang} guide"

    assert len(guide.theory_highlights) >= 5
    assert 6 <= len(guide.steps) <= 7
    assert [s.number for s in guide.steps] == list(range(1, len(guide.steps) + 1))
    for step in guide.steps:
        assert step.title.strip()
        assert step.instruction.strip()
        assert step.stand_note.strip()

    assert len(guide.questions) == 6
    assert [q.number for q in guide.questions] == [1, 2, 3, 4, 5, 6]
    for q in guide.questions:
        assert q.topic.strip()
        assert q.question.strip()
        assert q.hint.strip()
        assert q.answer_key.strip()


def test_lab_guide_invalid_lang_raises() -> None:
    with pytest.raises(ValueError):
        get_lab_guide("de")  # type: ignore[arg-type]


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_no_pdf_section_references_or_raw_caret_in_user_text(lang: Lang) -> None:
    import re

    forbidden = re.compile(
        r"(?:\bPDF\b|§|\bTab\.\s*\d|\bFig\.\s*\d|\bEq\.\s*\(?2\.|\(2\.\d+\)|θad\^c)",
        flags=re.IGNORECASE,
    )

    leaves = _collect_paths(TRANSLATIONS[lang])
    for key, val in leaves.items():
        assert not forbidden.search(val), f"Forbidden PDF/notation token in TRANSLATIONS[{lang!r}].{key}: {val!r}"

    for mat in MATERIALS.values():
        src_lbl = material_source_label(lang, mat)
        assert src_lbl.strip()
        assert not forbidden.search(src_lbl), f"Forbidden token in material_source_label({lang!r}, {mat.id!r}): {src_lbl!r}"

    guide = get_lab_guide(lang)
    guide_strings = [
        guide.title,
        guide.objective,
        *guide.hardware_specs,
        *guide.theory_highlights,
        *(s.title for s in guide.steps),
        *(s.instruction for s in guide.steps),
        *(s.stand_note for s in guide.steps),
        *(q.topic for q in guide.questions),
        *(q.question for q in guide.questions),
        *(q.hint for q in guide.questions),
        *(q.answer_key for q in guide.questions),
    ]
    for text in guide_strings:
        assert not forbidden.search(text), f"Forbidden PDF/notation token in {lang} lab guide: {text!r}"

    assert "θad,c" in TRANSLATIONS[lang]["plots"]["tt_admissible_ref"]
    assert "θad,c" in TRANSLATIONS[lang]["ui"]["status_normal_desc"]
