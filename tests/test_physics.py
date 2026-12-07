"""Unit tests for contact_lab.physics (Holm, hysteresis, Kohlrausch, transient, Eq. 2.14)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from contact_lab.materials import MATERIALS, SURFACE_CONDITIONS, get_material
from contact_lab.physics import (
    EXTENDED_CURRENT_MAX_A,
    KELVIN_OFFSET,
    LORENZ_L,
    R_PO_REF,
    STAND_CURRENT_MAX_A,
    STAND_FORCE_MAX_N,
    STAND_FORCE_MIN_N,
    TAU_FAN_OFF_S,
    TAU_FAN_ON_S,
    XI_HARDNESS,
    ContactOperatingPoint,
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


def test_constants_match_spec() -> None:
    assert LORENZ_L == pytest.approx(2.4e-8, rel=1e-15)
    assert XI_HARDNESS == pytest.approx(0.45, rel=1e-15)
    assert R_PO_REF == pytest.approx(1e-12, rel=1e-15)
    assert KELVIN_OFFSET == pytest.approx(273.15, rel=1e-15)
    assert STAND_FORCE_MIN_N == 5.0
    assert STAND_FORCE_MAX_N == 500.0
    assert STAND_CURRENT_MAX_A == 50.0
    assert EXTENDED_CURRENT_MAX_A == 500.0
    assert TAU_FAN_ON_S == 12.0
    assert TAU_FAN_OFF_S == 35.0


@pytest.mark.parametrize("material_id", list(MATERIALS.keys()))
@pytest.mark.parametrize("force_n", [5.0, 25.0, 50.0, 150.0, 500.0])
def test_eq_210_clean_increasing_exact(material_id: str, force_n: float) -> None:
    mat = get_material(material_id)
    r_s, r_p, r_c = compute_contact_resistance(
        mat, force_n=force_n, surface="clean", direction="increasing"
    )
    expected_rs = mat.c * (force_n ** (-0.6))
    expected_rp = mat.e * (force_n ** (-1.0))
    expected_rc = expected_rs + expected_rp

    assert math.isclose(r_s, expected_rs, rel_tol=1e-12, abs_tol=0.0)
    assert math.isclose(r_p, expected_rp, rel_tol=1e-12, abs_tol=0.0)
    assert math.isclose(r_c, expected_rc, rel_tol=1e-12, abs_tol=0.0)


@pytest.mark.parametrize("material_id", ["silver", "copper_clean", "aluminum", "brass"])
@pytest.mark.parametrize("surface", SURFACE_CONDITIONS)
def test_hysteresis_invariants(material_id: str, surface: str) -> None:
    mat = get_material(material_id)
    peak_force = 300.0

    # 1. Exact boundary match at peak force
    _, _, rc_asc_peak = compute_contact_resistance(
        mat, force_n=peak_force, surface=surface, direction="increasing"  # type: ignore[arg-type]
    )
    _, _, rc_desc_peak = compute_contact_resistance(
        mat,
        force_n=peak_force,
        surface=surface,  # type: ignore[arg-type]
        direction="decreasing",
        peak_force_n=peak_force,
    )
    assert math.isclose(rc_desc_peak, rc_asc_peak, rel_tol=1e-14, abs_tol=0.0)

    # 2. Strict hysteresis R_c_desc(F) < R_c_asc(F) for F < F_peak and monotonic decrease
    forces = [5.0, 15.0, 50.0, 120.0, 250.0, 299.0]
    prev_asc = float("inf")
    prev_desc = float("inf")
    for f in forces:
        _, _, rc_asc = compute_contact_resistance(
            mat, force_n=f, surface=surface, direction="increasing"  # type: ignore[arg-type]
        )
        _, _, rc_desc = compute_contact_resistance(
            mat,
            force_n=f,
            surface=surface,  # type: ignore[arg-type]
            direction="decreasing",
            peak_force_n=peak_force,
        )
        assert rc_desc < rc_asc
        assert rc_asc < prev_asc
        assert rc_desc < prev_desc
        prev_asc = rc_asc
        prev_desc = rc_desc

    # 3. Force >= peak_force clamps effective peak to force_n and equals ascending
    _, _, rc_above = compute_contact_resistance(
        mat,
        force_n=400.0,
        surface=surface,  # type: ignore[arg-type]
        direction="decreasing",
        peak_force_n=peak_force,
    )
    _, _, rc_above_asc = compute_contact_resistance(
        mat, force_n=400.0, surface=surface, direction="increasing"  # type: ignore[arg-type]
    )
    assert math.isclose(rc_above, rc_above_asc, rel_tol=1e-14, abs_tol=0.0)


def test_kohlrausch_eq_212_and_admissible_voltage_roundtrip() -> None:
    t_p_k = 20.0 + KELVIN_OFFSET
    u_c = 0.085
    t_c_k = compute_contact_temperature_k(u_c, t_p_k)
    expected_t_c_k = math.sqrt((u_c**2) / (4.0 * LORENZ_L) + t_p_k**2)
    assert math.isclose(t_c_k, expected_t_c_k, rel_tol=1e-14)

    # Zero current -> zero voltage -> T_c == T_p
    assert compute_contact_temperature_k(0.0, t_p_k) == pytest.approx(t_p_k, rel=1e-15)

    # U_limit inverted at theta_ad_c recovers theta_ad_c exactly
    cu = get_material("copper_clean")
    u_lim = compute_admissible_voltage_v(cu.theta_ad_c, t_p_k)
    t_at_lim = compute_contact_temperature_k(u_lim, t_p_k)
    assert t_at_lim - KELVIN_OFFSET == pytest.approx(cu.theta_ad_c, rel=1e-12)

    # When ambient >= theta_ad_c, u_limit clamps to 0.0
    assert compute_admissible_voltage_v(80.0, 90.0 + KELVIN_OFFSET) == 0.0


def test_evaluate_operating_point_and_thermal_status_boundaries() -> None:
    cu = get_material("copper_clean")

    # Zero current -> normal status, delta_t == 0
    op_zero = evaluate_operating_point(
        cu, force_n=50.0, current_a=0.0, surface="clean", ambient_temp_c=20.0, fan_on=True
    )
    assert isinstance(op_zero, ContactOperatingPoint)
    assert op_zero.u_c_v == 0.0
    assert op_zero.power_w == 0.0
    assert op_zero.delta_t_k == pytest.approx(0.0, abs=1e-14)
    assert op_zero.theta_c_c == pytest.approx(20.0, rel=1e-12)
    assert op_zero.thermal_status == "normal"
    assert op_zero.spot_count_ratio == 1.0
    assert op_zero.spot_radius_um == pytest.approx(
        math.sqrt(50.0 / (math.pi * cu.hardness_pa)) * 1e6, rel=1e-12
    )
    assert op_zero.tau_th_s == TAU_FAN_ON_S

    # Standard 50 N, 25 A clean copper -> very low Uc -> normal
    op_nom = evaluate_operating_point(
        "copper_clean", force_n=50.0, current_a=25.0, surface="clean", fan_on=False
    )
    assert op_nom.u_c_v == pytest.approx(op_nom.r_c_ohm * 25.0, rel=1e-14)
    assert op_nom.power_w == pytest.approx(op_nom.r_c_ohm * (25.0**2), rel=1e-14)
    assert op_nom.thermal_status == "normal"
    assert op_nom.tau_th_s == TAU_FAN_OFF_S

    # Trigger warning via delta_t > 10 K while theta_c <= theta_ad_c (theta_ad_c = 95 C)
    # Use aluminum at ambient 20 C, oxidized, moderate-high current so 10 K < delta_t <= 65 K
    al = get_material("aluminum")
    # Find current giving Uc corresponding to delta_t ~ 20 K (theta_c = 40 C <= 85 C)
    _, _, rc_al = compute_contact_resistance(al, force_n=10.0, surface="oxidized")
    target_t_c = 40.0 + KELVIN_OFFSET
    t_p_k = 20.0 + KELVIN_OFFSET
    target_u = 2.0 * math.sqrt(LORENZ_L * (target_t_c**2 - t_p_k**2))
    current_warn = target_u / rc_al
    op_warn = evaluate_operating_point(
        al, force_n=10.0, current_a=current_warn, surface="oxidized", ambient_temp_c=20.0
    )
    assert op_warn.delta_t_k == pytest.approx(20.0, rel=1e-9)
    assert op_warn.theta_c_c <= al.theta_ad_c
    assert op_warn.thermal_status == "warning"

    # Trigger warning via theta_c > 0.85 * theta_ad_c even with small delta_t (high ambient)
    # 0.85 * 95 = 80.75 C; set ambient = 82 C, current = 1 A -> delta_t << 10, theta_c > 80.75, <= 95
    op_warn_amb = evaluate_operating_point(
        cu, force_n=100.0, current_a=1.0, surface="clean", ambient_temp_c=82.0
    )
    assert op_warn_amb.delta_t_k < 10.0
    assert 0.85 * cu.theta_ad_c < op_warn_amb.theta_c_c <= cu.theta_ad_c
    assert op_warn_amb.thermal_status == "warning"

    # Trigger critical via severely_oxidized + high current
    op_crit = evaluate_operating_point(
        al, force_n=5.0, current_a=50.0, surface="severely_oxidized", ambient_temp_c=20.0
    )
    assert op_crit.theta_c_c > al.theta_ad_c
    assert op_crit.thermal_status == "critical"

    # Decreasing direction with peak_force > force -> spot_count_ratio > 1
    op_desc = evaluate_operating_point(
        cu,
        force_n=50.0,
        current_a=20.0,
        surface="clean",
        direction="decreasing",
        peak_force_n=250.0,
    )
    assert op_desc.spot_count_ratio > 1.0
    expected_ratio = (250.0 / 50.0) ** (2.0 * (0.6 - 0.36))
    assert op_desc.spot_count_ratio == pytest.approx(expected_ratio, rel=1e-12)


def test_rc_vs_force_curve_generator() -> None:
    cu = get_material("copper_clean")
    curves = generate_rc_vs_force_curves(
        cu, surface="oxidized", peak_force_n=300.0, f_min_n=5.0, f_max_n=500.0, num_points=100
    )
    assert set(curves.keys()) == {
        "force_asc",
        "rc_asc",
        "rs_asc",
        "rp_asc",
        "force_desc",
        "rc_desc",
        "rs_desc",
        "rp_desc",
    }
    assert len(curves["force_asc"]) == 100
    assert len(curves["force_desc"]) == 100
    assert curves["force_desc"][-1] == pytest.approx(300.0)
    # At reversal point 300 N, descending matches ascending
    _, _, rc_asc_300 = compute_contact_resistance(
        cu, force_n=300.0, surface="oxidized", direction="increasing"
    )
    assert curves["rc_desc"][-1] == pytest.approx(rc_asc_300, rel=1e-12)
    # Everywhere below peak, rc_desc < rc_asc at matching force
    for f, rc_d in zip(curves["force_desc"][:-1], curves["rc_desc"][:-1]):
        _, _, rc_a = compute_contact_resistance(
            cu, force_n=float(f), surface="oxidized", direction="increasing"
        )
        assert rc_d < rc_a

    # Edge case: peak_force_n <= f_min_n -> 1-point descending branch
    curves_one = generate_rc_vs_force_curves(
        cu, surface="clean", peak_force_n=5.0, f_min_n=5.0, f_max_n=500.0, num_points=50
    )
    assert len(curves_one["force_desc"]) == 1
    assert curves_one["force_desc"][0] == pytest.approx(5.0)
    assert len(curves_one["rc_desc"]) == 1


def test_uc_vs_current_and_temperature_transient_generators() -> None:
    uc_curve = generate_uc_vs_current_curve(r_c_ohm=0.002, i_max_a=50.0, num_points=51)
    assert set(uc_curve.keys()) == {"current_a", "u_c_v", "power_w"}
    assert uc_curve["current_a"][0] == 0.0
    assert uc_curve["current_a"][-1] == pytest.approx(50.0)
    assert uc_curve["u_c_v"][-1] == pytest.approx(0.1)
    assert uc_curve["power_w"][-1] == pytest.approx(5.0)

    t_p_k = 20.0 + KELVIN_OFFSET
    t_c_k = 80.0 + KELVIN_OFFSET
    tr_on = generate_temperature_transient(t_c_k, t_p_k, fan_on=True, t_max_s=180.0, num_points=120)
    tr_off = generate_temperature_transient(t_c_k, t_p_k, fan_on=False, t_max_s=180.0, num_points=120)

    assert set(tr_on.keys()) == {"time_s", "temp_k", "temp_c", "tau_th_s"}
    assert float(tr_on["tau_th_s"]) == TAU_FAN_ON_S
    assert float(tr_off["tau_th_s"]) == TAU_FAN_OFF_S
    assert tr_on["temp_k"][0] == pytest.approx(t_p_k, rel=1e-14)
    assert tr_on["temp_c"][0] == pytest.approx(20.0, rel=1e-14)
    # Fan-on converges faster than fan-off at intermediate times
    assert tr_on["temp_k"][20] > tr_off["temp_k"][20]
    # Approaches T_c asymptotically from below
    assert np.all(np.diff(tr_on["temp_k"]) > 0.0)
    assert tr_on["temp_k"][-1] < t_c_k
    assert tr_on["temp_k"][-1] > t_p_k + 0.99 * (t_c_k - t_p_k)


def test_electroerosion_eq_214() -> None:
    cu = get_material("copper_clean")
    ag = get_material("silver")
    al = get_material("aluminum")

    # I <= 5 A branch: 10^9 * Q / (q_a * t_a * I)
    n_low = compute_electroerosion_operations(cu, current_a=4.0, mass_loss_kg=1.2e-4, arc_duration_s=0.01)
    expected_low = 1e9 * 1.2e-4 / (3.0 * 0.01 * 4.0)
    assert n_low == pytest.approx(expected_low, rel=1e-12)

    # I = 5.0 A exact boundary uses I <= 5 branch
    n_5 = compute_electroerosion_operations(cu, current_a=5.0, mass_loss_kg=1.5e-4, arc_duration_s=0.01)
    assert n_5 == pytest.approx(1e9 * 1.5e-4 / (3.0 * 0.01 * 5.0), rel=1e-12)

    # I > 5 A branch: 10^9 * Q / (q * I^2)
    n_high = compute_electroerosion_operations(ag, current_a=20.0, mass_loss_kg=1e-3, arc_duration_s=0.01)
    expected_high = 1e9 * 1e-3 / (5e-5 * (20.0**2))
    assert n_high == pytest.approx(expected_high, rel=1e-12)

    # Material without Tab. 2.2 constants returns None
    assert compute_electroerosion_operations(al, current_a=10.0, mass_loss_kg=1e-3) is None


def test_validation_errors() -> None:
    cu = get_material("copper_clean")

    # Resistance validation
    for bad_force in (0.0, -5.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            compute_contact_resistance(cu, force_n=bad_force)

    for bad_peak in (0.0, -10.0, float("nan")):
        with pytest.raises(ValueError):
            compute_contact_resistance(cu, force_n=10.0, direction="decreasing", peak_force_n=bad_peak)

    with pytest.raises(ValueError):
        compute_contact_resistance(cu, force_n=10.0, surface="invalid")  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        compute_contact_resistance(cu, force_n=10.0, direction="sideways")  # type: ignore[arg-type]

    # Voltage & power validation
    with pytest.raises(ValueError):
        compute_contact_voltage(-0.1, 10.0)
    with pytest.raises(ValueError):
        compute_contact_voltage(0.1, -1.0)
    with pytest.raises(ValueError):
        compute_dissipated_power(0.1, -1.0)

    # Curve generator validation
    with pytest.raises(ValueError):
        generate_rc_vs_force_curves(cu, "clean", peak_force_n=100.0, f_min_n=0.0)
    with pytest.raises(ValueError):
        generate_rc_vs_force_curves(cu, "clean", peak_force_n=100.0, f_min_n=100.0, f_max_n=50.0)
    with pytest.raises(ValueError):
        generate_rc_vs_force_curves(cu, "clean", peak_force_n=0.0)
    with pytest.raises(ValueError):
        generate_rc_vs_force_curves(cu, "clean", peak_force_n=-5.0)
    with pytest.raises(ValueError):
        generate_rc_vs_force_curves(cu, "clean", peak_force_n=100.0, num_points=1)

    with pytest.raises(ValueError):
        generate_uc_vs_current_curve(-1.0, i_max_a=50.0)
    with pytest.raises(ValueError):
        generate_uc_vs_current_curve(0.01, i_max_a=0.0)
    with pytest.raises(ValueError):
        generate_uc_vs_current_curve(0.01, i_max_a=50.0, num_points=1)

    with pytest.raises(ValueError):
        generate_temperature_transient(0.0, 293.15)
    with pytest.raises(ValueError):
        generate_temperature_transient(300.0, 0.0)
    with pytest.raises(ValueError):
        generate_temperature_transient(300.0, 293.15, t_max_s=0.0)

    # Electroerosion validation
    with pytest.raises(ValueError):
        compute_electroerosion_operations(cu, current_a=0.0, mass_loss_kg=1e-4)
    with pytest.raises(ValueError):
        compute_electroerosion_operations(cu, current_a=-2.0, mass_loss_kg=1e-4)
    with pytest.raises(ValueError):
        compute_electroerosion_operations(cu, current_a=5.0, mass_loss_kg=0.0)
    with pytest.raises(ValueError):
        compute_electroerosion_operations(cu, current_a=5.0, mass_loss_kg=-1e-4)
    with pytest.raises(ValueError):
        compute_electroerosion_operations(cu, current_a=5.0, mass_loss_kg=1e-4, arc_duration_s=0.0)
    with pytest.raises(ValueError):
        compute_electroerosion_operations(cu, current_a=5.0, mass_loss_kg=1e-4, arc_duration_s=-0.01)
