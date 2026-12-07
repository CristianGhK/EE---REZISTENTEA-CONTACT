"""Contact material constants and surface film models grounded in EE-L4."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ForceDirection = Literal["increasing", "decreasing"]
SurfaceCondition = Literal["clean", "lightly_tarnished", "oxidized", "severely_oxidized"]
StandMode = Literal["lab_stand", "extended"]

SURFACE_CONDITIONS: tuple[SurfaceCondition, ...] = (
    "clean",
    "lightly_tarnished",
    "oxidized",
    "severely_oxidized",
)

R_PO_REF: float = 1e-12  # Reference specific surface film resistance [Ohm*m^2] (PDF p. 3)


@dataclass(frozen=True)
class ContactMaterial:
    """Physical and empirical parameters for an electrical contact material."""

    id: str
    name_ro: str
    name_en: str
    symbol: str
    c: float
    e: float
    resistivity_ohm_m: float
    hardness_pa: float
    theta_ad_c: float
    film_factors: dict[SurfaceCondition, float]
    source: str
    m: float = 0.6
    q_a: float | None = None
    q: float | None = None


MATERIALS: dict[str, ContactMaterial] = {
    "silver": ContactMaterial(
        id="silver",
        name_ro="Argint (Ag)",
        name_en="Silver (Ag)",
        symbol="Ag",
        c=0.842e-4,
        e=2.250e-4,
        resistivity_ohm_m=1.59e-8,
        hardness_pa=250.0e6,
        theta_ad_c=115.0,
        film_factors={
            "clean": 1.0,
            "lightly_tarnished": 15.0,
            "oxidized": 40.0,
            "severely_oxidized": 120.0,
        },
        source="PDF Tab. 2.1",
        m=0.6,
        q_a=3.4,  # Midpoint of 1.8...5 kg/C (PDF Tab. 2.2)
        q=5.0e-5,  # kg/A^2 (PDF Tab. 2.2)
    ),
    "copper_clean": ContactMaterial(
        id="copper_clean",
        name_ro="Cupru neoxidat (Cu)",
        name_en="Unoxidized Copper (Cu)",
        symbol="Cu",
        c=0.935e-4,
        e=2.480e-4,
        resistivity_ohm_m=1.72e-8,
        hardness_pa=400.0e6,
        theta_ad_c=95.0,
        film_factors={
            "clean": 1.0,
            "lightly_tarnished": 45.0,
            "oxidized": 200.0,
            "severely_oxidized": 800.0,
        },
        source="PDF Tab. 2.1",
        m=0.6,
        q_a=3.0,  # kg/C (PDF Tab. 2.2)
        q=2.0e-4,  # kg/A^2 (PDF Tab. 2.2)
    ),
    "aluminum": ContactMaterial(
        id="aluminum",
        name_ro="Aluminiu (Al)",
        name_en="Aluminum (Al)",
        symbol="Al",
        c=1.342e-4,
        e=1.350e-4,
        resistivity_ohm_m=2.82e-8,
        hardness_pa=250.0e6,
        theta_ad_c=85.0,
        film_factors={
            "clean": 1.0,
            "lightly_tarnished": 60.0,
            "oxidized": 300.0,
            "severely_oxidized": 1200.0,
        },
        source="PDF Tab. 2.1",
        m=0.6,
    ),
    "cu_w": ContactMaterial(
        id="cu_w",
        name_ro="Sinterizat Cu–W",
        name_en="Sintered Cu–W",
        symbol="Cu–W",
        c=1.972e-4,
        e=12.600e-4,
        resistivity_ohm_m=3.80e-8,
        hardness_pa=1400.0e6,
        theta_ad_c=110.0,
        film_factors={
            "clean": 1.0,
            "lightly_tarnished": 35.0,
            "oxidized": 150.0,
            "severely_oxidized": 600.0,
        },
        source="PDF Tab. 2.1",
        m=0.6,
    ),
    "copper_tinned": ContactMaterial(
        id="copper_tinned",
        name_ro="Cupru cositorit (Cu–Sn)",
        name_en="Tinned Copper (Cu–Sn)",
        symbol="Cu–Sn",
        c=0.596e-4,
        e=0.225e-4,
        resistivity_ohm_m=1.72e-8,
        hardness_pa=120.0e6,
        theta_ad_c=90.0,
        film_factors={
            "clean": 1.0,
            "lightly_tarnished": 30.0,
            "oxidized": 120.0,
            "severely_oxidized": 450.0,
        },
        source="PDF Tab. 2.1",
        m=0.6,
    ),
    "copper_silver_plated": ContactMaterial(
        id="copper_silver_plated",
        name_ro="Cupru argintat (Cu–Ag)",
        name_en="Silver-plated Copper (Cu–Ag)",
        symbol="Cu–Ag",
        c=0.918e-4,
        e=2.250e-4,
        resistivity_ohm_m=1.72e-8,
        hardness_pa=260.0e6,
        theta_ad_c=115.0,
        film_factors={
            "clean": 1.0,
            "lightly_tarnished": 18.0,
            "oxidized": 50.0,
            "severely_oxidized": 150.0,
        },
        source="PDF Tab. 2.1",
        m=0.6,
    ),
    "brass": ContactMaterial(
        id="brass",
        name_ro="Alamă (CuZn37)",
        name_en="Brass (CuZn37)",
        symbol="CuZn37",
        c=1.480e-4,
        e=3.200e-4,
        resistivity_ohm_m=6.60e-8,
        hardness_pa=650.0e6,
        theta_ad_c=90.0,
        film_factors={
            "clean": 1.0,
            "lightly_tarnished": 50.0,
            "oxidized": 220.0,
            "severely_oxidized": 900.0,
        },
        source="Holm / IEC reference",
        m=0.6,
    ),
}


def get_material(material_id: str) -> ContactMaterial:
    """Return a ContactMaterial by ID or raise KeyError if unknown."""
    if material_id not in MATERIALS:
        raise KeyError(f"Unknown contact material id: {material_id!r}")
    return MATERIALS[material_id]


def get_effective_rpo(material: ContactMaterial, surface: SurfaceCondition) -> float:
    """Return effective specific surface film resistance R_po [Ohm*m^2]."""
    if surface not in material.film_factors:
        raise ValueError(f"Unsupported surface condition: {surface!r}")
    return R_PO_REF * material.film_factors[surface]
