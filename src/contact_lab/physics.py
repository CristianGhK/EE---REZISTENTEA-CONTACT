"""Electrical contact physics: Holm constriction, hysteresis, Kohlrausch thermal balance, and electroerosion."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

from contact_lab.materials import (
    ContactMaterial,
    ForceDirection,
    R_PO_REF,
    SurfaceCondition,
    get_material,
)

LORENZ_L: float = 2.4e-8  # (V/K)^2 (PDF §3 Eq. 2.12)
XI_HARDNESS: float = 0.45  # Hardness correction factor (PDF §2 p. 3)
KELVIN_OFFSET: float = 273.15
STAND_FORCE_MIN_N: float = 5.0
STAND_FORCE_MAX_N: float = 500.0
STAND_CURRENT_MAX_A: float = 50.0
EXTENDED_CURRENT_MAX_A: float = 500.0
TAU_FAN_ON_S: float = 12.0
TAU_FAN_OFF_S: float = 35.0

M_UNLOAD: float = 0.36
P_UNLOAD: float = 0.65

ThermalStatus = Literal["normal", "warning", "critical"]


@dataclass(frozen=True)
class ContactOperatingPoint:
    """Complete electrical, mechanical, and thermal snapshot of an operating point."""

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
    t_p_k: float
    t_c_k: float
    theta_c_c: float
    delta_t_k: float
    theta_ad_c: float
    u_limit_v: float
    spot_radius_um: float
    spot_count_ratio: float
    thermal_status: ThermalStatus
    tau_th_s: float


def _validate_positive(value: float, name: str) -> float:
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be finite and > 0, got {value!r}")
    return float(value)


def _validate_non_negative(value: float, name: str) -> float:
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
    return float(value)


def compute_contact_resistance(
    material: ContactMaterial,
    force_n: float,
    surface: SurfaceCondition = "clean",
    direction: ForceDirection = "increasing",
    peak_force_n: float | None = None,
) -> tuple[float, float, float]:
    """Compute (R_s, R_p, R_c) in Ohms using Eq. (2.10) and Fig. 2.2 hysteresis law."""
    f_n = _validate_positive(force_n, "force_n")
    if peak_force_n is None:
        resolved_peak = f_n
    else:
        resolved_peak = _validate_positive(peak_force_n, "peak_force_n")

    if surface not in material.film_factors:
        raise ValueError(f"Unsupported surface condition: {surface!r}")
    if direction not in ("increasing", "decreasing"):
        raise ValueError(f"Unsupported force direction: {direction!r}")

    effective_peak = max(resolved_peak, f_n)
    e_eff = material.e * material.film_factors[surface]

    if direction == "increasing" or f_n >= effective_peak:
        r_s = material.c * (f_n ** (-material.m))
        r_p = e_eff * (f_n ** (-1.0))
    else:
        ratio = effective_peak / f_n
        r_s = material.c * (effective_peak ** (-material.m)) * (ratio**M_UNLOAD)
        r_p = e_eff * (effective_peak ** (-1.0)) * (ratio**P_UNLOAD)

    r_c = r_s + r_p
    return (float(r_s), float(r_p), float(r_c))


def compute_contact_voltage(r_c_ohm: float, current_a: float) -> float:
    """Compute contact voltage drop U_c = R_c * I [V] (Eq. 2.11)."""
    r_c = _validate_non_negative(r_c_ohm, "r_c_ohm")
    i_a = _validate_non_negative(current_a, "current_a")
    return float(r_c * i_a)


def compute_dissipated_power(r_c_ohm: float, current_a: float) -> float:
    """Compute Joule power dissipated at the contact P_c = R_c * I^2 [W]."""
    r_c = _validate_non_negative(r_c_ohm, "r_c_ohm")
    i_a = _validate_non_negative(current_a, "current_a")
    return float(r_c * (i_a**2))


def compute_contact_temperature_k(
    u_c_v: float,
    t_p_k: float,
    lorenz: float = LORENZ_L,
) -> float:
    """Compute steady-state contact temperature T_c [K] via Kohlrausch Eq. (2.12)."""
    if not math.isfinite(u_c_v):
        raise ValueError(f"u_c_v must be finite, got {u_c_v!r}")
    t_p = _validate_positive(t_p_k, "t_p_k")
    l_const = _validate_positive(lorenz, "lorenz")
    return float(math.sqrt((u_c_v**2) / (4.0 * l_const) + t_p**2))


def compute_admissible_voltage_v(
    theta_ad_c: float,
    t_p_k: float,
    lorenz: float = LORENZ_L,
) -> float:
    """Invert Eq. (2.12) to return threshold voltage U_limit [V] at theta_ad_c."""
    if not math.isfinite(theta_ad_c):
        raise ValueError(f"theta_ad_c must be finite, got {theta_ad_c!r}")
    t_p = _validate_positive(t_p_k, "t_p_k")
    l_const = _validate_positive(lorenz, "lorenz")
    t_ad_k = _validate_positive(theta_ad_c + KELVIN_OFFSET, "theta_ad_c + KELVIN_OFFSET")
    diff_sq = max(0.0, t_ad_k**2 - t_p**2)
    return float(2.0 * math.sqrt(l_const * diff_sq))


def evaluate_operating_point(
    material: ContactMaterial | str,
    force_n: float,
    current_a: float,
    surface: SurfaceCondition = "clean",
    direction: ForceDirection = "increasing",
    peak_force_n: float | None = None,
    ambient_temp_c: float = 20.0,
    fan_on: bool = True,
) -> ContactOperatingPoint:
    """Evaluate all mechanical, electrical, and thermal quantities at an operating point."""
    mat = get_material(material) if isinstance(material, str) else material
    f_n = _validate_positive(force_n, "force_n")
    i_a = _validate_non_negative(current_a, "current_a")
    if not math.isfinite(ambient_temp_c):
        raise ValueError(f"ambient_temp_c must be finite, got {ambient_temp_c!r}")
    t_p_k = _validate_positive(ambient_temp_c + KELVIN_OFFSET, "ambient_temp_c + KELVIN_OFFSET")

    r_s_ohm, r_p_ohm, r_c_ohm = compute_contact_resistance(
        material=mat,
        force_n=f_n,
        surface=surface,
        direction=direction,
        peak_force_n=peak_force_n,
    )
    resolved_peak = f_n if peak_force_n is None else float(peak_force_n)
    effective_peak = max(resolved_peak, f_n)

    u_c_v = compute_contact_voltage(r_c_ohm, i_a)
    power_w = compute_dissipated_power(r_c_ohm, i_a)
    t_c_k = compute_contact_temperature_k(u_c_v, t_p_k)
    theta_c_c = t_c_k - KELVIN_OFFSET
    delta_t_k = t_c_k - t_p_k
    u_limit_v = compute_admissible_voltage_v(mat.theta_ad_c, t_p_k)

    # Eq. (2.2) & (2.7): a = sqrt(F_c / (pi * H))
    spot_radius_um = math.sqrt(f_n / (math.pi * mat.hardness_pa)) * 1.0e6

    # Effective spot ratio from Eq. (2.9): R_s proportional to n^(-1/2)
    if direction == "decreasing" and f_n < effective_peak:
        spot_count_ratio = (effective_peak / f_n) ** (2.0 * (mat.m - M_UNLOAD))
    else:
        spot_count_ratio = 1.0

    if theta_c_c > mat.theta_ad_c:
        thermal_status: ThermalStatus = "critical"
    elif delta_t_k > 10.0 or theta_c_c > 0.85 * mat.theta_ad_c:
        thermal_status = "warning"
    else:
        thermal_status = "normal"

    tau_th_s = TAU_FAN_ON_S if fan_on else TAU_FAN_OFF_S

    return ContactOperatingPoint(
        material_id=mat.id,
        surface=surface,
        direction=direction,
        force_n=f_n,
        peak_force_n=effective_peak,
        current_a=i_a,
        ambient_temp_c=float(ambient_temp_c),
        fan_on=bool(fan_on),
        r_s_ohm=r_s_ohm,
        r_p_ohm=r_p_ohm,
        r_c_ohm=r_c_ohm,
        u_c_v=u_c_v,
        power_w=power_w,
        t_p_k=t_p_k,
        t_c_k=t_c_k,
        theta_c_c=theta_c_c,
        delta_t_k=delta_t_k,
        theta_ad_c=mat.theta_ad_c,
        u_limit_v=u_limit_v,
        spot_radius_um=spot_radius_um,
        spot_count_ratio=spot_count_ratio,
        thermal_status=thermal_status,
        tau_th_s=tau_th_s,
    )


def generate_rc_vs_force_curves(
    material: ContactMaterial,
    surface: SurfaceCondition,
    peak_force_n: float,
    f_min_n: float = STAND_FORCE_MIN_N,
    f_max_n: float = STAND_FORCE_MAX_N,
    num_points: int = 120,
) -> dict[str, np.ndarray]:
    """Generate ascending and descending hysteresis R_c(F) curves."""
    f_min = _validate_positive(f_min_n, "f_min_n")
    f_max = _validate_positive(f_max_n, "f_max_n")
    if f_max < f_min:
        raise ValueError(f"f_max_n ({f_max}) must be >= f_min_n ({f_min})")
    f_peak = _validate_positive(peak_force_n, "peak_force_n")
    if num_points < 2:
        raise ValueError(f"num_points must be >= 2, got {num_points!r}")
    if surface not in material.film_factors:
        raise ValueError(f"Unsupported surface condition: {surface!r}")

    e_eff = material.e * material.film_factors[surface]

    force_asc = np.linspace(f_min, f_max, num_points, dtype=float)
    rs_asc = material.c * (force_asc ** (-material.m))
    rp_asc = e_eff * (force_asc ** (-1.0))
    rc_asc = rs_asc + rp_asc

    if f_peak <= f_min:
        force_desc = np.array([f_peak], dtype=float)
        rs_s, rp_s, rc_s = compute_contact_resistance(
            material=material,
            force_n=f_peak,
            surface=surface,
            direction="decreasing",
            peak_force_n=f_peak,
        )
        rs_desc = np.array([rs_s], dtype=float)
        rp_desc = np.array([rp_s], dtype=float)
        rc_desc = np.array([rc_s], dtype=float)
    else:
        upper = min(f_peak, f_max)
        force_desc = np.linspace(f_min, upper, num_points, dtype=float)
        ratio = f_peak / force_desc
        rs_desc = material.c * (f_peak ** (-material.m)) * (ratio**M_UNLOAD)
        rp_desc = e_eff * (f_peak ** (-1.0)) * (ratio**P_UNLOAD)
        rc_desc = rs_desc + rp_desc

    return {
        "force_asc": force_asc,
        "rc_asc": rc_asc,
        "rs_asc": rs_asc,
        "rp_asc": rp_asc,
        "force_desc": force_desc,
        "rc_desc": rc_desc,
        "rs_desc": rs_desc,
        "rp_desc": rp_desc,
    }


def generate_uc_vs_current_curve(
    r_c_ohm: float,
    i_max_a: float = STAND_CURRENT_MAX_A,
    num_points: int = 80,
) -> dict[str, np.ndarray]:
    """Generate U_c(I) and P_c(I) curves at fixed contact resistance R_c."""
    r_c = _validate_non_negative(r_c_ohm, "r_c_ohm")
    i_max = _validate_positive(i_max_a, "i_max_a")
    if num_points < 2:
        raise ValueError(f"num_points must be >= 2, got {num_points!r}")

    current_a = np.linspace(0.0, i_max, num_points, dtype=float)
    u_c_v = r_c * current_a
    power_w = r_c * (current_a**2)

    return {
        "current_a": current_a,
        "u_c_v": u_c_v,
        "power_w": power_w,
    }


def generate_temperature_transient(
    t_c_k: float,
    t_p_k: float,
    fan_on: bool = True,
    t_max_s: float = 180.0,
    num_points: int = 120,
) -> dict[str, np.ndarray]:
    """Generate lumped thermal transient T(t) approaching steady-state T_c."""
    t_c = _validate_positive(t_c_k, "t_c_k")
    t_p = _validate_positive(t_p_k, "t_p_k")
    t_max = _validate_positive(t_max_s, "t_max_s")
    if num_points < 2:
        raise ValueError(f"num_points must be >= 2, got {num_points!r}")

    tau = TAU_FAN_ON_S if fan_on else TAU_FAN_OFF_S
    time_s = np.linspace(0.0, t_max, num_points, dtype=float)
    temp_k = t_p + (t_c - t_p) * (1.0 - np.exp(-time_s / tau))
    temp_c = temp_k - KELVIN_OFFSET

    return {
        "time_s": time_s,
        "temp_k": temp_k,
        "temp_c": temp_c,
        "tau_th_s": np.array(tau, dtype=float),
    }


def compute_electroerosion_operations(
    material: ContactMaterial,
    current_a: float,
    mass_loss_kg: float,
    arc_duration_s: float = 0.01,
) -> float | None:
    """Compute switching life N under load via Eq. (2.14) and Tab. 2.2."""
    i_a = _validate_positive(current_a, "current_a")
    q_loss = _validate_positive(mass_loss_kg, "mass_loss_kg")
    t_a = _validate_positive(arc_duration_s, "arc_duration_s")

    if material.q_a is None or material.q is None:
        return None

    if i_a <= 5.0:
        return float(1.0e9 * q_loss / (material.q_a * t_a * i_a))
    return float(1.0e9 * q_loss / (material.q * (i_a**2)))


__all__ = [
    "ContactOperatingPoint",
    "EXTENDED_CURRENT_MAX_A",
    "KELVIN_OFFSET",
    "LORENZ_L",
    "M_UNLOAD",
    "P_UNLOAD",
    "R_PO_REF",
    "STAND_CURRENT_MAX_A",
    "STAND_FORCE_MAX_N",
    "STAND_FORCE_MIN_N",
    "TAU_FAN_OFF_S",
    "TAU_FAN_ON_S",
    "ThermalStatus",
    "XI_HARDNESS",
    "compute_admissible_voltage_v",
    "compute_contact_resistance",
    "compute_contact_temperature_k",
    "compute_contact_voltage",
    "compute_dissipated_power",
    "compute_electroerosion_operations",
    "evaluate_operating_point",
    "generate_rc_vs_force_curves",
    "generate_temperature_transient",
    "generate_uc_vs_current_curve",
]
