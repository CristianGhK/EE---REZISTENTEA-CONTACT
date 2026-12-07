"""Unit tests for contact_lab.materials (Tab. 2.1, Brass, and surface film factors)."""

from __future__ import annotations

import math

import pytest

from contact_lab.materials import (
    MATERIALS,
    R_PO_REF,
    SURFACE_CONDITIONS,
    ContactMaterial,
    get_effective_rpo,
    get_material,
)


def test_materials_order_and_count() -> None:
    expected_ids = [
        "silver",
        "copper_clean",
        "aluminum",
        "cu_w",
        "copper_tinned",
        "copper_silver_plated",
        "brass",
    ]
    assert list(MATERIALS.keys()) == expected_ids


@pytest.mark.parametrize(
    ("material_id", "expected_c_x1e4", "expected_e_x1e4", "expected_source"),
    [
        ("silver", 0.842, 2.250, "PDF Tab. 2.1"),
        ("copper_clean", 0.935, 2.480, "PDF Tab. 2.1"),
        ("aluminum", 1.342, 1.350, "PDF Tab. 2.1"),
        ("cu_w", 1.972, 12.600, "PDF Tab. 2.1"),
        ("copper_tinned", 0.596, 0.225, "PDF Tab. 2.1"),
        ("copper_silver_plated", 0.918, 2.250, "PDF Tab. 2.1"),
        ("brass", 1.480, 3.200, "Holm / IEC reference"),
    ],
)
def test_tab21_and_brass_constants(
    material_id: str,
    expected_c_x1e4: float,
    expected_e_x1e4: float,
    expected_source: str,
) -> None:
    mat = get_material(material_id)
    assert isinstance(mat, ContactMaterial)
    assert math.isclose(mat.c, expected_c_x1e4 * 1e-4, rel_tol=1e-14, abs_tol=0.0)
    assert math.isclose(mat.e, expected_e_x1e4 * 1e-4, rel_tol=1e-14, abs_tol=0.0)
    assert math.isclose(mat.m, 0.6, rel_tol=1e-14, abs_tol=0.0)
    assert mat.source == expected_source
    assert mat.name_ro and mat.name_en and mat.symbol
    assert mat.resistivity_ohm_m > 0.0
    assert mat.hardness_pa > 0.0
    assert mat.theta_ad_c > 0.0


def test_tab22_electroerosion_constants() -> None:
    silver = get_material("silver")
    copper = get_material("copper_clean")
    assert silver.q_a == pytest.approx(3.4, rel=1e-12)
    assert silver.q == pytest.approx(5e-5, rel=1e-12)
    assert copper.q_a == pytest.approx(3.0, rel=1e-12)
    assert copper.q == pytest.approx(2e-4, rel=1e-12)
    assert get_material("brass").q_a is None
    assert get_material("brass").q is None


def test_surface_factors_monotonic_and_clean_exact() -> None:
    assert SURFACE_CONDITIONS == (
        "clean",
        "lightly_tarnished",
        "oxidized",
        "severely_oxidized",
    )
    for mat in MATERIALS.values():
        assert set(mat.film_factors.keys()) == set(SURFACE_CONDITIONS)
        assert mat.film_factors["clean"] == 1.0
        assert get_effective_rpo(mat, "clean") == pytest.approx(R_PO_REF, rel=1e-15)
        factors = [mat.film_factors[s] for s in SURFACE_CONDITIONS]
        assert factors == sorted(factors)
        assert len(set(factors)) == len(factors)
        for s in SURFACE_CONDITIONS:
            assert get_effective_rpo(mat, s) == pytest.approx(
                R_PO_REF * mat.film_factors[s], rel=1e-15
            )


def test_silver_outperforms_copper_and_aluminum_under_oxidation() -> None:
    ag = get_material("silver")
    cu = get_material("copper_clean")
    al = get_material("aluminum")
    assert ag.film_factors["oxidized"] < cu.film_factors["oxidized"] < al.film_factors["oxidized"]
    assert (
        ag.film_factors["severely_oxidized"]
        < cu.film_factors["severely_oxidized"]
        < al.film_factors["severely_oxidized"]
    )


def test_unknown_material_and_surface_raise() -> None:
    with pytest.raises(KeyError):
        get_material("gold_unobtainium")

    cu = get_material("copper_clean")
    with pytest.raises(ValueError):
        get_effective_rpo(cu, "plasma")  # type: ignore[arg-type]
