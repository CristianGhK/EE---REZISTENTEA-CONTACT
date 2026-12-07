"""Unit tests for interactive schematic actions and progressive Rc(Fc) state building."""

from __future__ import annotations

from typing import Any

import pytest

from contact_lab.materials import MATERIALS, SURFACE_CONDITIONS
from contact_lab.physics import (
    EXTENDED_CURRENT_MAX_A,
    STAND_CURRENT_MAX_A,
    STAND_FORCE_MAX_N,
    STAND_FORCE_MIN_N,
    evaluate_operating_point,
)
from contact_lab.ui import (
    SCHEMATIC_CURRENT_STEP_EXT_A,
    SCHEMATIC_CURRENT_STEP_LAB_A,
    SCHEMATIC_FORCE_STEP_N,
    apply_schematic_action,
    build_student_rc_curves,
    reconcile_reversal_on_unload,
    record_sampled_force_point,
)


def _fresh_state() -> dict[str, Any]:
    return {
        "lang": "ro",
        "stand_mode": "lab_stand",
        "material_id": "copper_clean",
        "surface": "clean",
        "direction": "increasing",
        "force_n": 50.0,
        "peak_force_n": 500.0,
        "current_a": 25.0,
        "ambient_temp_c": 20.0,
        "fan_on": True,
        "log_scale": False,
        "records": [],
        "rc_sampled_points": [],
        "student_notes": "",
    }


def test_force_inc_and_dec_actions_build_hysteresis_loop_and_clamp() -> None:
    state = _fresh_state()
    assert build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "clean")["force_asc"].size == 0

    # Increase force 3 times: 50 -> 75 -> 100 -> 125
    for expected in (75.0, 100.0, 125.0):
        assert apply_schematic_action(state, "force_inc") is True
        assert state["force_n"] == pytest.approx(expected)
        assert state["direction"] == "increasing"

    curves = build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "clean")
    assert list(curves["force_asc"]) == pytest.approx([75.0, 100.0, 125.0])
    assert len(curves["force_desc"]) == 0

    # Reverse via force_dec: peak locks to 125 N, anchors 125 N on descending branch, and steps down to 100 N
    assert apply_schematic_action(state, "force_dec") is True
    assert state["direction"] == "decreasing"
    assert state["peak_force_n"] == pytest.approx(125.0)
    assert state["force_n"] == pytest.approx(100.0)

    assert apply_schematic_action(state, "force_dec") is True
    assert state["force_n"] == pytest.approx(75.0)

    curves = build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "clean")
    assert list(curves["force_desc"]) == pytest.approx([75.0, 100.0, 125.0])
    # Exact continuity at reversal peak (125 N) and strict hysteresis below peak (75 N, 100 N)
    assert curves["rc_desc"][-1] == pytest.approx(curves["rc_asc"][-1], rel=1e-12)
    assert curves["rc_desc"][0] < curves["rc_asc"][0]
    assert curves["rc_desc"][1] < curves["rc_asc"][1]

    # Boundary clamping at max (500 N) and min (5 N)
    state["force_n"] = 490.0
    apply_schematic_action(state, "force_inc")
    assert state["force_n"] == pytest.approx(STAND_FORCE_MAX_N)
    apply_schematic_action(state, "force_inc")
    assert state["force_n"] == pytest.approx(STAND_FORCE_MAX_N)

    state["force_n"] = 10.0
    apply_schematic_action(state, "force_dec")
    assert state["force_n"] == pytest.approx(STAND_FORCE_MIN_N)
    apply_schematic_action(state, "force_dec")
    assert state["force_n"] == pytest.approx(STAND_FORCE_MIN_N)


def test_fan_current_material_and_surface_actions_do_not_pollute_rc_samples() -> None:
    state = _fresh_state()

    # Fan toggle ON -> OFF -> ON
    assert apply_schematic_action(state, "toggle_fan") is True
    assert state["fan_on"] is False
    assert apply_schematic_action(state, "toggle_fan") is True
    assert state["fan_on"] is True

    # Current step in lab_stand mode (0-50 A)
    assert apply_schematic_action(state, "current_inc") is True
    assert state["current_a"] == pytest.approx(25.0 + SCHEMATIC_CURRENT_STEP_LAB_A)
    state["current_a"] = 48.0
    apply_schematic_action(state, "current_inc")
    assert state["current_a"] == pytest.approx(STAND_CURRENT_MAX_A)
    state["current_a"] = 2.0
    apply_schematic_action(state, "current_dec")
    assert state["current_a"] == pytest.approx(0.0)

    # Current step in extended mode (0-500 A)
    state["stand_mode"] = "extended"
    state["current_a"] = 100.0
    apply_schematic_action(state, "current_inc")
    assert state["current_a"] == pytest.approx(100.0 + SCHEMATIC_CURRENT_STEP_EXT_A)
    state["current_a"] = 490.0
    apply_schematic_action(state, "current_inc")
    assert state["current_a"] == pytest.approx(EXTENDED_CURRENT_MAX_A)

    # Cycle all materials wraps cleanly back to initial
    start_mat = state["material_id"]
    seen_mats = []
    for _ in range(len(MATERIALS)):
        assert apply_schematic_action(state, "cycle_material") is True
        seen_mats.append(state["material_id"])
    assert len(set(seen_mats)) == len(MATERIALS)
    assert state["material_id"] == start_mat

    # Cycle all surfaces wraps cleanly back to initial
    start_surf = state["surface"]
    seen_surfs = []
    for _ in range(len(SURFACE_CONDITIONS)):
        assert apply_schematic_action(state, "cycle_surface") is True
        seen_surfs.append(state["surface"])
    assert len(set(seen_surfs)) == len(SURFACE_CONDITIONS)
    assert state["surface"] == start_surf

    # Non-force actions must not create spurious Rc(Fc) samples
    assert state["rc_sampled_points"] == []

    # Unknown action is safely ignored
    assert apply_schematic_action(state, "invalid_action") is False


def test_student_rc_curves_deduplicate_sort_and_isolate_material_surface() -> None:
    state = _fresh_state()
    for f_n in (200.0, 50.0, 100.0, 50.0):
        op = evaluate_operating_point("copper_clean", force_n=f_n, current_a=25.0, surface="clean")
        record_sampled_force_point(state, op)

    # Add a point for another surface — must not mix into clean copper
    op_ox = evaluate_operating_point("copper_clean", force_n=75.0, current_a=25.0, surface="oxidized")
    record_sampled_force_point(state, op_ox)

    clean_curves = build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "clean")
    assert list(clean_curves["force_asc"]) == pytest.approx([50.0, 100.0, 200.0])
    assert len(clean_curves["rc_asc"]) == 3

    ox_curves = build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "oxidized")
    assert list(ox_curves["force_asc"]) == pytest.approx([75.0])

    # Unsampled material starts completely empty
    ag_curves = build_student_rc_curves(state["rc_sampled_points"], "silver", "clean")
    assert len(ag_curves["force_asc"]) == 0
    assert len(ag_curves["force_desc"]) == 0
    assert SCHEMATIC_FORCE_STEP_N == pytest.approx(25.0)


def test_multi_reversal_prunes_stale_peak_descending_samples_and_stays_monotonic() -> None:
    state = _fresh_state()

    # Ascend 50 -> 75 -> 100, then unload 100 -> 75 (peak=100)
    apply_schematic_action(state, "force_inc")
    apply_schematic_action(state, "force_inc")
    apply_schematic_action(state, "force_dec")
    assert state["peak_force_n"] == pytest.approx(100.0)
    assert state["force_n"] == pytest.approx(75.0)

    # Ascend further 75 -> 100 -> 125 -> 150, then unload 150 -> 125 (peak=150)
    apply_schematic_action(state, "force_inc")
    apply_schematic_action(state, "force_inc")
    apply_schematic_action(state, "force_inc")
    apply_schematic_action(state, "force_dec")
    assert state["peak_force_n"] == pytest.approx(150.0)
    assert state["force_n"] == pytest.approx(125.0)

    curves = build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "clean")
    assert list(curves["force_asc"]) == pytest.approx([75.0, 100.0, 125.0, 150.0])
    # Stale peak=100 descending points (75, 100) must be pruned — only peak=150 branch remains!
    assert list(curves["force_desc"]) == pytest.approx([125.0, 150.0])
    assert curves["rc_desc"][-1] == pytest.approx(curves["rc_asc"][-1], rel=1e-12)
    assert curves["rc_desc"][0] < curves["rc_asc"][2]  # Rc↓(125) < Rc↑(125)
    assert curves["rc_desc"][0] > curves["rc_desc"][1]  # strictly decreasing with Fc

    # Recording a peak=500 sweep point also prunes peak=150 descending points (no non-monotonic spike)
    op_50_p500 = evaluate_operating_point(
        "copper_clean", force_n=50.0, current_a=25.0, direction="decreasing", peak_force_n=500.0
    )
    op_100_p500 = evaluate_operating_point(
        "copper_clean", force_n=100.0, current_a=25.0, direction="decreasing", peak_force_n=500.0
    )
    record_sampled_force_point(state, op_50_p500)
    record_sampled_force_point(state, op_100_p500)
    curves_500 = build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "clean")
    assert list(curves_500["force_desc"]) == pytest.approx([50.0, 100.0])
    assert curves_500["rc_desc"][0] > curves_500["rc_desc"][1]


def test_sidebar_reversal_reconciles_peak_and_anchors_hysteresis_branch() -> None:
    state = _fresh_state()
    # Student ascends via sidebar to 100 N and 150 N while default peak_force_n was 500 N
    for f_n in (100.0, 150.0):
        state["force_n"] = f_n
        record_sampled_force_point(
            state,
            evaluate_operating_point("copper_clean", force_n=f_n, current_a=25.0, direction="increasing"),
        )

    # Student flips sidebar direction radio to decreasing at Fc = 150 N
    state["direction"] = "decreasing"
    reconcile_reversal_on_unload(state)
    assert state["peak_force_n"] == pytest.approx(150.0)

    # Student then lowers force via sidebar to 100 N
    state["force_n"] = 100.0
    record_sampled_force_point(
        state,
        evaluate_operating_point(
            "copper_clean", force_n=100.0, current_a=25.0, direction="decreasing", peak_force_n=state["peak_force_n"]
        ),
    )

    curves = build_student_rc_curves(state["rc_sampled_points"], "copper_clean", "clean")
    assert list(curves["force_asc"]) == pytest.approx([100.0, 150.0])
    assert list(curves["force_desc"]) == pytest.approx([100.0, 150.0])
    # Continuity at 150 N and physical ordering Rc↑(150) < Rc↓(100) < Rc↑(100)
    assert curves["rc_desc"][1] == pytest.approx(curves["rc_asc"][1], rel=1e-12)
    assert curves["rc_asc"][1] < curves["rc_desc"][0] < curves["rc_asc"][0]
