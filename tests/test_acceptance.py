"""Independent black-box acceptance tests against ORIGINAL_REQUEST.md, SPEC.md, and EE-L4 PDF."""

from __future__ import annotations

import io
import math
from pathlib import Path
import re

import numpy as np
import openpyxl
import plotly.graph_objects as go
import pytest

from contact_lab.exports import (
    MeasurementRecord,
    export_lab_report_excel,
    export_records_csv,
    record_from_operating_point,
    records_to_dataframe,
)
from contact_lab.i18n import (
    TRANSLATIONS,
    direction_label,
    export_headers,
    material_label,
    plot_labels,
    report_labels,
    schematic_labels,
    status_label,
    surface_label,
    t,
    ui_labels,
)
from contact_lab.lab_guide import get_lab_guide
from contact_lab.materials import (
    MATERIALS,
    R_PO_REF,
    SURFACE_CONDITIONS,
    get_effective_rpo,
    get_material,
)
from contact_lab.physics import (
    KELVIN_OFFSET,
    LORENZ_L,
    TAU_FAN_OFF_S,
    TAU_FAN_ON_S,
    XI_HARDNESS,
    compute_admissible_voltage_v,
    compute_contact_resistance,
    compute_contact_temperature_k,
    compute_contact_voltage,
    compute_dissipated_power,
    compute_electroerosion_operations,
    evaluate_operating_point,
    generate_rc_vs_force_curves,
    generate_temperature_transient,
    generate_uc_vs_current_curve,
)
from contact_lab.plots import (
    build_rc_vs_force_figure,
    build_temperature_transient_figure,
    build_uc_vs_current_figure,
)
from contact_lab.schematic import render_contact_schematic_html

# Exact Tab. 2.1 values from EE-L4-Rezistenta de contact-teorie+laborator.pdf (p. 3)
PDF_TAB_2_1 = {
    "silver": (0.842e-4, 2.250e-4),
    "copper_clean": (0.935e-4, 2.480e-4),
    "aluminum": (1.342e-4, 1.350e-4),
    "cu_w": (1.972e-4, 12.600e-4),
    "copper_tinned": (0.596e-4, 0.225e-4),
    "copper_silver_plated": (0.918e-4, 2.250e-4),
}


def _collect_leaf_paths(tree: dict, prefix: str = "") -> dict[str, str]:
    leaves: dict[str, str] = {}
    for key, val in tree.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(val, dict):
            leaves.update(_collect_leaf_paths(val, path))
        else:
            leaves[path] = val
    return leaves


# ---------------------------------------------------------------------------
# 1. Materials & PDF Tab. 2.1 Acceptance
# ---------------------------------------------------------------------------


def test_pdf_tab_2_1_exact_constants_and_brass():
    assert XI_HARDNESS == pytest.approx(0.45, rel=0.0, abs=0.0)
    assert R_PO_REF == pytest.approx(1e-12, rel=0.0, abs=0.0)

    # All 6 PDF Tab. 2.1 materials present in order, followed by brass
    keys = list(MATERIALS.keys())
    assert keys[:6] == list(PDF_TAB_2_1.keys())
    assert "brass" in MATERIALS

    for mat_id, (expected_c, expected_e) in PDF_TAB_2_1.items():
        mat = get_material(mat_id)
        assert mat.c == pytest.approx(expected_c, rel=1e-15, abs=0.0)
        assert mat.e == pytest.approx(expected_e, rel=1e-15, abs=0.0)
        assert mat.m == pytest.approx(0.6, rel=1e-15, abs=0.0)
        assert mat.source == "PDF Tab. 2.1"

    brass = get_material("brass")
    assert brass.source == "Holm / IEC reference"
    assert brass.m == pytest.approx(0.6, rel=1e-15, abs=0.0)
    assert brass.c > 0.0
    assert brass.e > 0.0
    assert brass.resistivity_ohm_m > 0.0
    assert brass.hardness_pa > 0.0
    assert brass.theta_ad_c > 0.0


def test_surface_conditions_and_effective_rpo_ordering():
    assert SURFACE_CONDITIONS == (
        "clean",
        "lightly_tarnished",
        "oxidized",
        "severely_oxidized",
    )

    for mat in MATERIALS.values():
        rpo_clean = get_effective_rpo(mat, "clean")
        assert rpo_clean == pytest.approx(1e-12, rel=1e-15, abs=0.0)
        rpos = [get_effective_rpo(mat, surf) for surf in SURFACE_CONDITIONS]
        assert all(b > a for a, b in zip(rpos, rpos[1:]))

    # Silver and silver-plated copper resist oxidation better than bare copper & aluminum
    ag = get_material("silver")
    cu_ag = get_material("copper_silver_plated")
    cu = get_material("copper_clean")
    al = get_material("aluminum")
    assert get_effective_rpo(ag, "oxidized") < get_effective_rpo(cu, "oxidized")
    assert get_effective_rpo(cu_ag, "oxidized") < get_effective_rpo(cu, "oxidized")
    assert get_effective_rpo(cu, "oxidized") < get_effective_rpo(al, "oxidized")

    with pytest.raises(KeyError):
        get_material("unobtainium")
    with pytest.raises(ValueError):
        get_effective_rpo(ag, "plasma")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 2. Physics Equations (2.7), (2.10)-(2.14), Hysteresis Fig. 2.2 & T(t)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mat_id", list(MATERIALS.keys()))
@pytest.mark.parametrize("force_n", [5.0, 50.0, 250.0, 500.0])
def test_eq_2_10_clean_contact_resistance_exact(mat_id: str, force_n: float):
    mat = get_material(mat_id)
    r_s, r_p, r_c = compute_contact_resistance(mat, force_n, surface="clean", direction="increasing")
    expected_rs = mat.c * (force_n ** (-0.6))
    expected_rp = mat.e * (force_n ** (-1.0))
    assert r_s == pytest.approx(expected_rs, rel=1e-12, abs=0.0)
    assert r_p == pytest.approx(expected_rp, rel=1e-12, abs=0.0)
    assert r_c == pytest.approx(expected_rs + expected_rp, rel=1e-12, abs=0.0)


def test_eq_2_7_2_11_2_12_and_kohlrausch_limits():
    assert LORENZ_L == pytest.approx(2.4e-8, rel=0.0, abs=0.0)

    op = evaluate_operating_point(
        material="copper_clean",
        force_n=50.0,
        current_a=40.0,
        surface="oxidized",
        direction="increasing",
        ambient_temp_c=20.0,
        fan_on=True,
    )
    cu = get_material("copper_clean")
    expected_radius_um = math.sqrt(50.0 / (math.pi * cu.hardness_pa)) * 1e6
    assert op.spot_radius_um == pytest.approx(expected_radius_um, rel=1e-12, abs=0.0)

    expected_uc = op.r_c_ohm * 40.0
    expected_pc = op.r_c_ohm * (40.0**2)
    assert compute_contact_voltage(op.r_c_ohm, 40.0) == pytest.approx(expected_uc, rel=1e-12, abs=0.0)
    assert compute_dissipated_power(op.r_c_ohm, 40.0) == pytest.approx(expected_pc, rel=1e-12, abs=0.0)
    assert op.u_c_v == pytest.approx(expected_uc, rel=1e-12, abs=0.0)
    assert op.power_w == pytest.approx(expected_pc, rel=1e-12, abs=0.0)

    t_p_k = 20.0 + KELVIN_OFFSET
    expected_tc_k = math.sqrt((expected_uc**2) / (4.0 * 2.4e-8) + t_p_k**2)
    assert compute_contact_temperature_k(expected_uc, t_p_k) == pytest.approx(expected_tc_k, rel=1e-12, abs=0.0)
    assert op.t_c_k == pytest.approx(expected_tc_k, rel=1e-12, abs=0.0)
    assert op.theta_c_c == pytest.approx(expected_tc_k - KELVIN_OFFSET, rel=1e-12, abs=0.0)
    assert op.delta_t_k == pytest.approx(expected_tc_k - t_p_k, rel=1e-12, abs=0.0)

    # Zero current => zero voltage drop, zero power, zero temperature rise
    op_zero = evaluate_operating_point("copper_clean", force_n=50.0, current_a=0.0, ambient_temp_c=25.0)
    assert op_zero.u_c_v == 0.0
    assert op_zero.power_w == 0.0
    assert op_zero.delta_t_k == pytest.approx(0.0, abs=1e-12)
    assert op_zero.theta_c_c == pytest.approx(25.0, rel=1e-12)
    assert op_zero.thermal_status == "normal"

    # Admissible voltage U_limit inverted from Eq. (2.12) reproduces theta_ad_c exactly
    u_lim = compute_admissible_voltage_v(cu.theta_ad_c, t_p_k)
    assert op.u_limit_v == pytest.approx(u_lim, rel=1e-12, abs=0.0)
    t_at_lim_k = compute_contact_temperature_k(u_lim, t_p_k)
    assert (t_at_lim_k - KELVIN_OFFSET) == pytest.approx(cu.theta_ad_c, rel=1e-12, abs=1e-12)


def test_thermal_status_transitions_normal_warning_critical():
    # Normal regime: clean copper at 50 N, 25 A, 20 C
    op_normal = evaluate_operating_point("copper_clean", force_n=50.0, current_a=25.0, surface="clean", ambient_temp_c=20.0)
    assert op_normal.thermal_status == "normal"
    assert op_normal.delta_t_k <= 10.0
    assert op_normal.theta_c_c <= op_normal.theta_ad_c

    # Warning regime: Delta T > 10 K while still below theta_ad_c
    # Pick current so U_c gives ~20 K rise (theta_c ~ 40 C < 95 C)
    cu = get_material("copper_clean")
    _, _, r_c = compute_contact_resistance(cu, 10.0, surface="severely_oxidized")
    target_t_c = 45.0 + KELVIN_OFFSET
    t_p = 20.0 + KELVIN_OFFSET
    target_u = 2.0 * math.sqrt(LORENZ_L * (target_t_c**2 - t_p**2))
    i_warn = target_u / r_c
    op_warn = evaluate_operating_point(cu, force_n=10.0, current_a=i_warn, surface="severely_oxidized", ambient_temp_c=20.0)
    assert op_warn.delta_t_k > 10.0
    assert op_warn.theta_c_c <= op_warn.theta_ad_c
    assert op_warn.thermal_status == "warning"

    # Critical regime: exceed U_limit so theta_c > theta_ad_c
    i_crit = (op_warn.u_limit_v * 1.25) / r_c
    op_crit = evaluate_operating_point(cu, force_n=10.0, current_a=i_crit, surface="severely_oxidized", ambient_temp_c=20.0)
    assert op_crit.theta_c_c > op_crit.theta_ad_c
    assert op_crit.thermal_status == "critical"


def test_fig_2_2_hysteresis_invariants():
    cu = get_material("copper_clean")
    f_peak = 300.0
    curves = generate_rc_vs_force_curves(cu, surface="oxidized", peak_force_n=f_peak, f_min_n=5.0, f_max_n=500.0, num_points=100)

    # Both ascending and descending branches strictly decrease with force
    assert np.all(np.diff(curves["rc_asc"]) < 0.0)
    assert np.all(np.diff(curves["rc_desc"]) < 0.0)

    # Exact match at reversal peak
    _, _, r_up_peak = compute_contact_resistance(cu, f_peak, surface="oxidized", direction="increasing")
    _, _, r_down_peak = compute_contact_resistance(cu, f_peak, surface="oxidized", direction="decreasing", peak_force_n=f_peak)
    assert r_down_peak == pytest.approx(r_up_peak, rel=1e-12, abs=0.0)

    # Strict hysteresis Rc_down < Rc_up for all forces strictly below peak
    for f_val in (5.0, 20.0, 50.0, 150.0, 299.0):
        op_up = evaluate_operating_point(cu, force_n=f_val, current_a=20.0, surface="oxidized", direction="increasing")
        op_dn = evaluate_operating_point(
            cu, force_n=f_val, current_a=20.0, surface="oxidized", direction="decreasing", peak_force_n=f_peak
        )
        assert op_dn.r_c_ohm < op_up.r_c_ohm
        assert op_up.spot_count_ratio == pytest.approx(1.0)
        assert op_dn.spot_count_ratio > 1.0


def test_transient_thermal_convergence_and_fan_effect():
    t_p_k = 20.0 + KELVIN_OFFSET
    t_c_k = 80.0 + KELVIN_OFFSET

    tr_on = generate_temperature_transient(t_c_k, t_p_k, fan_on=True, t_max_s=180.0, num_points=120)
    tr_off = generate_temperature_transient(t_c_k, t_p_k, fan_on=False, t_max_s=180.0, num_points=120)

    assert float(tr_on["tau_th_s"]) == pytest.approx(TAU_FAN_ON_S)
    assert float(tr_off["tau_th_s"]) == pytest.approx(TAU_FAN_OFF_S)
    assert TAU_FAN_ON_S < TAU_FAN_OFF_S

    # Starts at ambient T_p
    assert tr_on["temp_k"][0] == pytest.approx(t_p_k, rel=1e-12)
    assert tr_off["temp_k"][0] == pytest.approx(t_p_k, rel=1e-12)

    # Monotonically approaches steady state T_c
    assert np.all(np.diff(tr_on["temp_k"]) > 0.0)
    assert np.all(np.diff(tr_off["temp_k"]) > 0.0)
    assert tr_on["temp_k"][-1] < t_c_k
    assert tr_on["temp_k"][-1] > t_c_k - 1e-4

    # Forced cooling approaches steady state faster at intermediate times
    assert np.all(tr_on["temp_k"][1:] > tr_off["temp_k"][1:])


def test_uc_curve_and_electroerosion_eq_2_14():
    curve = generate_uc_vs_current_curve(r_c_ohm=2.5e-3, i_max_a=50.0, num_points=51)
    assert curve["current_a"][0] == 0.0
    assert curve["current_a"][-1] == 50.0
    assert curve["u_c_v"][-1] == pytest.approx(2.5e-3 * 50.0, rel=1e-12)
    assert curve["power_w"][-1] == pytest.approx(2.5e-3 * 2500.0, rel=1e-12)

    cu = get_material("copper_clean")
    ag = get_material("silver")
    al = get_material("aluminum")

    # Eq. (2.14) low-current branch (I <= 5 A) and high-current branch (I > 5 A)
    n_cu_low = compute_electroerosion_operations(cu, current_a=4.0, mass_loss_kg=1e-3, arc_duration_s=0.01)
    assert n_cu_low == pytest.approx(1e9 * 1e-3 / (3.0 * 0.01 * 4.0), rel=1e-12)

    n_ag_high = compute_electroerosion_operations(ag, current_a=20.0, mass_loss_kg=1e-3, arc_duration_s=0.01)
    assert n_ag_high == pytest.approx(1e9 * 1e-3 / (5e-5 * (20.0**2)), rel=1e-12)

    assert compute_electroerosion_operations(al, current_a=10.0, mass_loss_kg=1e-3) is None

    with pytest.raises(ValueError):
        compute_contact_resistance(cu, force_n=0.0)
    with pytest.raises(ValueError):
        compute_electroerosion_operations(cu, current_a=0.0, mass_loss_kg=1e-3)


# ---------------------------------------------------------------------------
# 3. Bilingual Completeness & Lab Guide Acceptance
# ---------------------------------------------------------------------------


def test_bilingual_translation_parity_diacritics_and_no_english_leaks():
    ro_leaves = _collect_leaf_paths(TRANSLATIONS["ro"])
    en_leaves = _collect_leaf_paths(TRANSLATIONS["en"])

    assert set(ro_leaves.keys()) == set(en_leaves.keys())
    for key in ro_leaves:
        assert isinstance(ro_leaves[key], str) and ro_leaves[key].strip() != "", f"Empty RO key: {key}"
        assert isinstance(en_leaves[key], str) and en_leaves[key].strip() != "", f"Empty EN key: {key}"
        assert t("ro", key) == ro_leaves[key]
        assert t("en", key) == en_leaves[key]

    # Check Romanian diacritics (modern comma-below ș/ț, plus ă/â/î) and forbid cedilla ş/ţ
    all_ro_text = " ".join(ro_leaves.values())
    for ch in ("ă", "â", "î", "ș", "ț"):
        assert ch in all_ro_text
    assert "ş" not in all_ro_text and "ţ" not in all_ro_text

    # Typed section helpers must all have matching keys and non-empty values
    for helper in (plot_labels, export_headers, report_labels, schematic_labels, ui_labels):
        ro_sec = helper("ro")
        en_sec = helper("en")
        assert set(ro_sec.keys()) == set(en_sec.keys())
        assert all(v.strip() for v in ro_sec.values())
        assert all(v.strip() for v in en_sec.values())

    # Descriptive prose keys in RO must differ from EN (no untranslated English leaks),
    # except intentionally identical short abbreviations like "Temp. θc".
    allowed_shared_abbrev = {("schematic", "temp_label")}
    prose_sections = ("surfaces", "directions", "statuses", "plots", "report", "schematic")
    for sec in prose_sections:
        for key in TRANSLATIONS["ro"][sec]:
            if (sec, key) in allowed_shared_abbrev:
                continue
            assert TRANSLATIONS["ro"][sec][key] != TRANSLATIONS["en"][sec][key], f"Identical RO/EN string at {sec}.{key}"

    # Material, surface, direction, and status label helpers
    for mat in MATERIALS.values():
        assert material_label("ro", mat) != material_label("en", mat)
    for surf in SURFACE_CONDITIONS:
        assert surface_label("ro", surf) != surface_label("en", surf)
    for direction in ("increasing", "decreasing"):
        assert direction_label("ro", direction) != direction_label("en", direction)  # type: ignore[arg-type]
    for status in ("normal", "warning", "critical"):
        assert status_label("ro", status) != status_label("en", status)  # type: ignore[arg-type]


def test_lab_guide_bilingual_coverage_and_pdf_alignment():
    ro_guide = get_lab_guide("ro")
    en_guide = get_lab_guide("en")

    assert len(ro_guide.steps) == len(en_guide.steps) >= 6
    assert len(ro_guide.questions) == len(en_guide.questions) >= 6
    assert len(ro_guide.hardware_specs) == len(en_guide.hardware_specs) >= 5
    assert len(ro_guide.theory_highlights) == len(en_guide.theory_highlights) >= 4

    # Ensure key PDF §4 stand hardware specs appear in both languages
    ro_hw = " ".join(ro_guide.hardware_specs)
    en_hw = " ".join(en_guide.hardware_specs)
    for token in ("220", "300 W", "50 A", "500 N", "PT100", "5 Hz"):
        assert token in ro_hw
        assert token in en_hw

    # Ensure proper modern Romanian diacritics in Romanian guide
    ro_full = " ".join(
        [ro_guide.title, ro_guide.objective, *ro_guide.hardware_specs, *ro_guide.theory_highlights]
        + [f"{s.title} {s.instruction} {s.stand_note}" for s in ro_guide.steps]
        + [f"{q.topic} {q.question} {q.hint} {q.answer_key}" for q in ro_guide.questions]
    )
    assert "ş" not in ro_full and "ţ" not in ro_full
    assert all(ch in ro_full for ch in ("ă", "â", "î", "ș", "ț"))

    # Ensure distinct RO vs EN text in steps and questions
    for r_step, e_step in zip(ro_guide.steps, en_guide.steps):
        assert r_step.number == e_step.number
        assert r_step.title != e_step.title
        assert r_step.instruction != e_step.instruction

    for r_q, e_q in zip(ro_guide.questions, en_guide.questions):
        assert r_q.number == e_q.number
        assert r_q.question != e_q.question
        assert r_q.answer_key != e_q.answer_key


# ---------------------------------------------------------------------------
# 4. Animated Contact Schematic Dynamic Acceptance
# ---------------------------------------------------------------------------


def test_schematic_html_structure_and_dynamic_responses():
    op_base = evaluate_operating_point("copper_clean", force_n=50.0, current_a=25.0, surface="clean", fan_on=True)
    html_ro = render_contact_schematic_html(op_base, lang="ro", height_px=360)
    html_en = render_contact_schematic_html(op_base, lang="en", height_px=360)

    # Self-contained layout contract: zero scrollbars, viewBox, max-height
    for doc in (html_ro, html_en):
        assert "<!DOCTYPE html>" in doc
        assert "overflow: hidden" in doc
        assert "viewBox=" in doc
        assert "max-height: 360px" in doc
        assert "<svg" in doc and "</svg>" in doc

    # Bilingual labels switch cleanly
    assert "Contact fix" in html_ro and "Fixed contact" not in html_ro
    assert "Fixed contact" in html_en and "Contact fix" not in html_en
    assert "Ventilator PORNIT" in html_ro
    assert "Cooling fan ON" in html_en

    # Force change updates schematic geometry & telemetry
    op_low_f = evaluate_operating_point("copper_clean", force_n=5.0, current_a=25.0, surface="clean")
    op_high_f = evaluate_operating_point("copper_clean", force_n=500.0, current_a=25.0, surface="clean")
    s_low_f = render_contact_schematic_html(op_low_f, "en")
    s_high_f = render_contact_schematic_html(op_high_f, "en")
    assert "Fc = 5.0 N" in s_low_f
    assert "Fc = 500.0 N" in s_high_f
    assert s_low_f != s_high_f

    # Current I=0 vs I=40 A updates animation state (idle vs active & speed)
    op_idle = evaluate_operating_point("copper_clean", force_n=50.0, current_a=0.0)
    op_active = evaluate_operating_point("copper_clean", force_n=50.0, current_a=40.0)
    s_idle = render_contact_schematic_html(op_idle, "en")
    s_active = render_contact_schematic_html(op_active, "en")
    assert "current-stream idle" in s_idle
    assert "current-stream active" in s_active
    assert re.search(r"animation:\s*currentFlow\s+[0-9.]+s", s_active)

    # Surface condition clean vs oxidized updates interface representation
    op_ox = evaluate_operating_point("copper_clean", force_n=50.0, current_a=25.0, surface="oxidized")
    s_ox = render_contact_schematic_html(op_ox, "ro")
    assert 'data-surface="clean"' in html_ro
    assert 'data-surface="oxidized"' in s_ox
    assert "Interfață metalică curată" in html_ro
    assert "Peliculă oxid / perturbatoare" in s_ox

    # Fan toggle updates rotor class & data-fan
    op_fan_off = evaluate_operating_point("copper_clean", force_n=50.0, current_a=25.0, fan_on=False)
    s_fan_off = render_contact_schematic_html(op_fan_off, "ro")
    assert 'data-fan="true"' in html_ro and "fan-rotor spinning" in html_ro
    assert 'data-fan="false"' in s_fan_off and "fan-rotor stopped" in s_fan_off
    assert "Ventilator OPRIT" in s_fan_off

    # Thermal status normal vs critical updates data-status & pulse class
    op_crit = evaluate_operating_point("copper_clean", force_n=5.0, current_a=150.0, surface="severely_oxidized")
    assert op_crit.thermal_status == "critical"
    s_crit = render_contact_schematic_html(op_crit, "en")
    assert 'data-status="normal"' in html_en
    assert 'data-status="critical"' in s_crit
    assert "critical-pulse" in s_crit

    # Material change updates data-material & localized material name
    op_brass = evaluate_operating_point("brass", force_n=50.0, current_a=25.0)
    s_brass_ro = render_contact_schematic_html(op_brass, "ro")
    assert 'data-material="brass"' in s_brass_ro
    assert "Alamă (CuZn37)" in s_brass_ro


# ---------------------------------------------------------------------------
# 5. Interactive Plots & Bilingual Lab Exports Acceptance (M3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_plotly_figures_traces_axes_and_localization(lang: str):
    mat = get_material("copper_clean")
    op = evaluate_operating_point(
        mat,
        force_n=80.0,
        current_a=30.0,
        surface="oxidized",
        direction="decreasing",
        peak_force_n=350.0,
    )
    p_lbl = plot_labels(lang)  # type: ignore[arg-type]

    rc_curves = generate_rc_vs_force_curves(mat, surface="oxidized", peak_force_n=350.0)
    rec = record_from_operating_point(1, op, timestamp_iso="2026-12-07T12:00:00+00:00")

    fig_rc_lin = build_rc_vs_force_figure(rc_curves, op, lang, recorded_points=[rec], log_scale=False)  # type: ignore[arg-type]
    fig_rc_log = build_rc_vs_force_figure(rc_curves, op, lang, recorded_points=None, log_scale=True)  # type: ignore[arg-type]
    assert isinstance(fig_rc_lin, go.Figure)
    assert fig_rc_lin.layout.title.text == p_lbl["rc_title"]
    assert fig_rc_lin.layout.xaxis.title.text == p_lbl["rc_x_axis"]
    assert fig_rc_lin.layout.yaxis.title.text == p_lbl["rc_y_axis"]
    assert fig_rc_lin.layout.yaxis.type == "linear"
    assert fig_rc_log.layout.yaxis.type == "log"
    rc_names = [tr.name for tr in fig_rc_lin.data]
    assert p_lbl["rc_asc_trace"] in rc_names
    assert p_lbl["rc_desc_trace"] in rc_names
    assert p_lbl["rc_recorded_points"] in rc_names
    assert p_lbl["rc_op_point"] in rc_names

    uc_curve = generate_uc_vs_current_curve(op.r_c_ohm, i_max_a=50.0)
    fig_uc = build_uc_vs_current_figure(uc_curve, op, lang)  # type: ignore[arg-type]
    assert isinstance(fig_uc, go.Figure)
    assert fig_uc.layout.title.text == p_lbl["uc_title"]
    assert fig_uc.layout.xaxis.title.text == p_lbl["uc_x_axis"]
    assert fig_uc.layout.yaxis.title.text == p_lbl["uc_y_axis"]
    uc_names = [tr.name for tr in fig_uc.data]
    assert p_lbl["uc_trace"] in uc_names
    assert p_lbl["uc_limit_trace"] in uc_names
    assert p_lbl["uc_op_point"] in uc_names

    tt_curve = generate_temperature_transient(op.t_c_k, op.t_p_k, fan_on=op.fan_on)
    fig_tt = build_temperature_transient_figure(tt_curve, op, lang)  # type: ignore[arg-type]
    assert isinstance(fig_tt, go.Figure)
    assert fig_tt.layout.title.text == p_lbl["tt_title"]
    assert fig_tt.layout.xaxis.title.text == p_lbl["tt_x_axis"]
    assert fig_tt.layout.yaxis.title.text == p_lbl["tt_y_axis"]
    tt_names = [tr.name for tr in fig_tt.data]
    for key in ("tt_trace", "tt_tp_ref", "tt_dt10_ref", "tt_steady_ref", "tt_admissible_ref"):
        assert p_lbl[key] in tt_names


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_csv_and_excel_exports_bilingual(lang: str):
    op_inc = evaluate_operating_point(
        "copper_clean", force_n=50.0, current_a=25.0, surface="oxidized", direction="increasing", peak_force_n=300.0
    )
    op_dec = evaluate_operating_point(
        "copper_clean", force_n=50.0, current_a=25.0, surface="oxidized", direction="decreasing", peak_force_n=300.0
    )
    records = [
        record_from_operating_point(1, op_inc, timestamp_iso="2026-12-07T12:00:00+00:00"),
        record_from_operating_point(2, op_dec, timestamp_iso="2026-12-07T12:00:05+00:00"),
    ]
    assert all(isinstance(r, MeasurementRecord) for r in records)

    df = records_to_dataframe(records, lang)  # type: ignore[arg-type]
    headers = export_headers(lang)  # type: ignore[arg-type]
    assert len(df) == 2
    assert list(df.columns) == [
        headers[k]
        for k in (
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
    ]

    csv_bytes = export_records_csv(records, lang)  # type: ignore[arg-type]
    assert csv_bytes.startswith(b"\xef\xbb\xbf")
    csv_text = csv_bytes.decode("utf-8-sig")
    assert headers["r_c_mohm"] in csv_text
    assert material_label(lang, get_material("copper_clean")) in csv_text  # type: ignore[arg-type]
    if lang == "ro":
        assert "Cupru neoxidat (Cu)" in csv_text
        assert "Oxidată" in csv_text

    note = "Observație test: Rc↓ < Rc↑ confirmă histerezisul."
    xlsx_bytes = export_lab_report_excel(records, op_dec, lang, student_notes=note)  # type: ignore[arg-type]
    r_lbl = report_labels(lang)  # type: ignore[arg-type]

    assert xlsx_bytes.startswith(b"PK\x03\x04")
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert wb.sheetnames == [
        r_lbl["excel_sheet_measurements"],
        r_lbl["excel_sheet_summary"],
        r_lbl["excel_sheet_hysteresis"],
    ]
    all_cells = "\n".join(
        str(val)
        for ws in wb.worksheets
        for row in ws.iter_rows(values_only=True)
        for val in row
        if val is not None
    )
    assert r_lbl["title"] in all_cells
    assert r_lbl["hysteresis_heading"] in all_cells
    assert note in all_cells
    assert "Q1" in all_cells and "Q6" in all_cells


# ---------------------------------------------------------------------------
# 6. Deployment & GitHub Readiness Acceptance (M4)
# ---------------------------------------------------------------------------


def test_github_and_streamlit_cloud_deployment_readiness():
    root = Path(__file__).resolve().parent.parent

    # Included reference PDF is preserved and non-empty; local-only .mp4 files
    # are excluded from Git via .gitignore, so verify them only when present locally.
    pdf = root / "EE-L4-Rezistenta de contact-teorie+laborator.pdf"
    assert pdf.is_file() and pdf.stat().st_size > 0
    for mp4_name in ("20200924_182352.mp4", "20200924_183011.mp4"):
        mp4_path = root / mp4_name
        if mp4_path.exists():
            assert mp4_path.is_file() and mp4_path.stat().st_size > 0

    # .gitignore excludes large video assets and virtualenvs
    gitignore = (root / ".gitignore").read_text(encoding="utf-8")
    assert "*.mp4" in gitignore
    assert ".venv/" in gitignore

    # .python-version pins Python 3.12
    py_ver = (root / ".python-version").read_text(encoding="utf-8").strip()
    assert py_ver.startswith("3.12")

    # .streamlit/config.toml configured for headless deployment
    st_cfg = (root / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert "headless = true" in st_cfg

    # requirements.txt includes only runtime deps and excludes dev-only packages
    reqs = (root / "requirements.txt").read_text(encoding="utf-8").lower()
    for pkg in ("streamlit", "plotly", "numpy", "pandas", "openpyxl"):
        assert pkg in reqs
    for dev_pkg in ("pytest", "playwright"):
        assert dev_pkg not in reqs

    # app.py resolves src/ directly for Streamlit Cloud without editable install
    app_src = (root / "app.py").read_text(encoding="utf-8")
    assert "src" in app_src and "sys.path" in app_src
    assert "contact_lab.ui" in app_src and "run_app" in app_src

    # README documents setup, tests, and Streamlit Community Cloud deployment
    readme = (root / "README.md").read_text(encoding="utf-8")
    for token in ("app.py", "requirements.txt", "streamlit", "pytest", "3.12"):
        assert token in readme

