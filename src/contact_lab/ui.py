"""Streamlit UI, session state management, callbacks, and bilingual lab workflow."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
import html
import inspect
import re
from typing import Any

import numpy as np
import streamlit as st
import streamlit.components.v1 as components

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
    material_label,
    material_source_label,
    status_label,
    surface_label,
    ui_labels,
)
from contact_lab.lab_guide import get_lab_guide
from contact_lab.materials import (
    MATERIALS,
    SURFACE_CONDITIONS,
    ContactMaterial,
    ForceDirection,
    StandMode,
    SurfaceCondition,
    get_material,
)
from contact_lab.physics import (
    EXTENDED_CURRENT_MAX_A,
    STAND_CURRENT_MAX_A,
    STAND_FORCE_MAX_N,
    STAND_FORCE_MIN_N,
    ContactOperatingPoint,
    compute_electroerosion_operations,
    evaluate_operating_point,
    generate_temperature_transient,
    generate_uc_vs_current_curve,
)
from contact_lab.plots import (
    build_rc_vs_force_figure,
    build_temperature_transient_figure,
    build_uc_vs_current_figure,
)
from contact_lab.schematic import (
    render_contact_schematic_css,
    render_contact_schematic_html,
    render_contact_schematic_svg,
)

SCHEMATIC_FORCE_STEP_N: float = 25.0
SCHEMATIC_CURRENT_STEP_LAB_A: float = 5.0
SCHEMATIC_CURRENT_STEP_EXT_A: float = 25.0

_DEFAULTS: dict[str, Any] = {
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

_SCHEMATIC_COMPONENT_JS: str = """
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  let mount = parentElement.querySelector('.schematic-mount');
  if (!mount) {
    mount = document.createElement('div');
    mount.className = 'schematic-mount';
    parentElement.appendChild(mount);
  }
  mount._setTriggerValue = setTriggerValue;
  if (!mount._seq) {
    mount._seq = 0;
  }

  if (!mount._bound) {
    mount._bound = true;
    const fireAction = (action) => {
      if (!action || typeof mount._setTriggerValue !== 'function') return;
      mount._seq += 1;
      mount._setTriggerValue('action', {
        action,
        nonce: `${Date.now()}-${mount._seq}-${Math.random().toString(36).slice(2)}`,
      });
    };

    mount.addEventListener('click', (evt) => {
      const target = evt.target && evt.target.closest ? evt.target.closest('[data-action]') : null;
      if (!target || !mount.contains(target)) return;
      evt.preventDefault();
      evt.stopPropagation();
      fireAction(target.getAttribute('data-action'));
    });

    mount.addEventListener('keydown', (evt) => {
      if (evt.key !== 'Enter' && evt.key !== ' ') return;
      const target = evt.target && evt.target.closest ? evt.target.closest('[data-action]') : null;
      if (!target || !mount.contains(target)) return;
      evt.preventDefault();
      evt.stopPropagation();
      fireAction(target.getAttribute('data-action'));
    });
  }

  if (!data || typeof data.svgHtml !== 'string') {
    return;
  }
  if (mount._lastHtml === data.svgHtml) {
    return;
  }

  const root = parentElement.getRootNode ? parentElement.getRootNode() : document;
  const activeEl = root && root.activeElement ? root.activeElement : null;
  const focusedId = activeEl && mount.contains(activeEl) && activeEl.id ? activeEl.id : null;

  mount.innerHTML = data.svgHtml;
  mount._lastHtml = data.svgHtml;

  if (focusedId) {
    const escapedId = typeof CSS !== 'undefined' && CSS.escape ? CSS.escape(focusedId) : focusedId;
    const nextFocus = mount.querySelector(`#${escapedId}`);
    if (nextFocus && typeof nextFocus.focus === 'function') {
      nextFocus.focus({ preventScroll: true });
    }
  }
}
"""

_SCHEMATIC_COMPONENT: Any = None


def _get_schematic_component() -> Any:
    global _SCHEMATIC_COMPONENT
    if _SCHEMATIC_COMPONENT is None and hasattr(st, "components") and hasattr(st.components, "v2"):
        _SCHEMATIC_COMPONENT = st.components.v2.component(
            "contact_lab_interactive_schematic",
            html='<div class="schematic-mount"></div>',
            css=render_contact_schematic_css(height_px=360),
            js=_SCHEMATIC_COMPONENT_JS,
            isolate_styles=True,
        )
    return _SCHEMATIC_COMPONENT

_SWEEP_FORCE_STEPS_N: tuple[float, ...] = (10.0, 25.0, 50.0, 100.0, 200.0, 350.0, 500.0)

_SUPPLEMENTAL_I18N: dict[Lang, dict[str, str]] = {
    "ro": {
        "erosion_caption": (
            "Durată de comutație orientativă (electroeroziune, ΔQ = 1 g, ta = 10 ms): "
            "{ops} manevre la I = {current:.1f} A"
        ),
        "peak_force_hint": "Folosită ca vârf de inversare pe ramura descendentă (Fc ≤ Fc,max).",
        "peak_force_inactive_hint": "Comutați sensul pe «Scădere forță (↓)» pentru a explora histerezisul de la Fc,max.",
        "lang_ro_btn": "RO · Română",
        "lang_en_btn": "EN · English",
    },
    "en": {
        "erosion_caption": (
            "Estimated switching endurance (electroerosion, ΔQ = 1 g, ta = 10 ms): "
            "{ops} operations at I = {current:.1f} A"
        ),
        "peak_force_hint": "Acts as reversal peak on the unloading branch (Fc ≤ Fc,max).",
        "peak_force_inactive_hint": "Switch direction to 'Decreasing force (↓)' to explore hysteresis from Fc,max.",
        "lang_ro_btn": "RO · Română",
        "lang_en_btn": "EN · English",
    },
}


def _supports_width_arg(fn: Any) -> bool:
    try:
        return "width" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


_PLOTLY_USES_WIDTH = _supports_width_arg(st.plotly_chart)
_DF_USES_WIDTH = _supports_width_arg(st.dataframe)
_BTN_USES_WIDTH = _supports_width_arg(st.button)
_DL_USES_WIDTH = _supports_width_arg(st.download_button)


def _stretch_kwargs(uses_width: bool) -> dict[str, Any]:
    return {"width": "stretch"} if uses_width else {"use_container_width": True}


def _active_current_max(stand_mode: StandMode) -> float:
    return STAND_CURRENT_MAX_A if stand_mode == "lab_stand" else EXTENDED_CURRENT_MAX_A


def _init_and_clamp_session_state() -> None:
    """Initialize canonical session state and enforce pre-widget domain clamping."""
    for key, default_val in _DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = list(default_val) if isinstance(default_val, list) else default_val

    lang: Lang = "en" if st.session_state["lang"] == "en" else "ro"
    stand_mode: StandMode = "extended" if st.session_state["stand_mode"] == "extended" else "lab_stand"
    material_id = str(st.session_state["material_id"])
    if material_id not in MATERIALS:
        material_id = "copper_clean"
    surface_raw = str(st.session_state["surface"])
    surface: SurfaceCondition = (
        surface_raw  # type: ignore[assignment]
        if surface_raw in SURFACE_CONDITIONS
        else "clean"
    )
    direction: ForceDirection = "decreasing" if st.session_state["direction"] == "decreasing" else "increasing"

    active_i_max = _active_current_max(stand_mode)
    force_n = min(STAND_FORCE_MAX_N, max(STAND_FORCE_MIN_N, float(st.session_state["force_n"])))
    peak_force_n = min(STAND_FORCE_MAX_N, max(force_n, float(st.session_state["peak_force_n"])))
    current_a = min(active_i_max, max(0.0, float(st.session_state["current_a"])))
    ambient_temp_c = min(60.0, max(15.0, float(st.session_state["ambient_temp_c"])))
    fan_on = bool(st.session_state["fan_on"])
    log_scale = bool(st.session_state["log_scale"])
    student_notes = str(st.session_state["student_notes"])

    st.session_state["lang"] = lang
    st.session_state["stand_mode"] = stand_mode
    st.session_state["material_id"] = material_id
    st.session_state["surface"] = surface
    st.session_state["direction"] = direction
    st.session_state["force_n"] = force_n
    st.session_state["peak_force_n"] = peak_force_n
    st.session_state["current_a"] = current_a
    st.session_state["ambient_temp_c"] = ambient_temp_c
    st.session_state["fan_on"] = fan_on
    st.session_state["log_scale"] = log_scale
    st.session_state["student_notes"] = student_notes

    # Synchronize widget mirror keys before widget instantiation
    st.session_state["lang_radio"] = lang
    st.session_state["stand_mode_radio"] = stand_mode
    st.session_state["material_select"] = material_id
    st.session_state["surface_select"] = surface
    st.session_state["direction_radio"] = direction
    st.session_state["force_slider"] = force_n
    st.session_state["force_num"] = force_n
    st.session_state["peak_force_slider"] = peak_force_n
    st.session_state["current_slider"] = current_a
    st.session_state["current_num"] = current_a
    st.session_state["ambient_temp_slider"] = ambient_temp_c
    st.session_state["fan_toggle"] = fan_on
    st.session_state["log_scale_cb"] = log_scale
    st.session_state["notes_area"] = student_notes


def _evaluate_state(state: Mapping[str, Any]) -> ContactOperatingPoint:
    return evaluate_operating_point(
        material=str(state["material_id"]),
        force_n=float(state["force_n"]),
        current_a=float(state["current_a"]),
        surface=state["surface"],
        direction=state["direction"],
        peak_force_n=float(state["peak_force_n"]),
        ambient_temp_c=float(state["ambient_temp_c"]),
        fan_on=bool(state["fan_on"]),
    )


def _evaluate_current_state() -> ContactOperatingPoint:
    return _evaluate_state(st.session_state)


def _prune_descending_samples_for_peak(
    state: MutableMapping[str, Any],
    material_id: str,
    surface: SurfaceCondition,
    peak_force_n: float,
) -> None:
    """Drop stale descending samples for (material, surface) computed at a different Fc,max."""
    target_peak = float(peak_force_n)
    samples: list[dict[str, Any]] = list(state.get("rc_sampled_points", []))
    filtered = [
        pt
        for pt in samples
        if not (
            pt["material_id"] == material_id
            and pt["surface"] == surface
            and pt["direction"] == "decreasing"
            and (
                abs(float(pt.get("peak_force_n", target_peak)) - target_peak) > 1e-6
                or float(pt["force_n"]) > target_peak + 1e-6
            )
        )
    ]
    if len(filtered) != len(samples):
        state["rc_sampled_points"] = filtered


def record_sampled_force_point(
    state: MutableMapping[str, Any],
    op: ContactOperatingPoint,
) -> None:
    """Append or update a student-set (Fc, Rc) sample for progressive Rc(Fc) plotting."""
    if op.direction == "decreasing":
        _prune_descending_samples_for_peak(state, op.material_id, op.surface, float(op.peak_force_n))

    samples: list[dict[str, Any]] = list(state.get("rc_sampled_points", []))
    entry = {
        "material_id": op.material_id,
        "surface": op.surface,
        "direction": op.direction,
        "force_n": float(op.force_n),
        "peak_force_n": float(op.peak_force_n),
        "r_c_ohm": float(op.r_c_ohm),
    }
    key = (op.material_id, op.surface, op.direction, round(float(op.force_n), 4))
    for idx, existing in enumerate(samples):
        existing_key = (
            existing["material_id"],
            existing["surface"],
            existing["direction"],
            round(float(existing["force_n"]), 4),
        )
        if existing_key == key:
            samples[idx] = entry
            state["rc_sampled_points"] = samples
            return
    samples.append(entry)
    state["rc_sampled_points"] = samples


def reconcile_reversal_on_unload(state: MutableMapping[str, Any]) -> None:
    """Align reversal peak Fc,max with reached ascending peak and anchor hysteresis turn."""
    cur_force = float(state["force_n"])
    mat_id = str(state["material_id"])
    surface = state["surface"]
    existing_asc = [
        pt
        for pt in state.get("rc_sampled_points", [])
        if pt["material_id"] == mat_id
        and pt["surface"] == surface
        and pt["direction"] == "increasing"
    ]
    if existing_asc:
        peak = min(
            STAND_FORCE_MAX_N,
            max(cur_force, max(float(pt["force_n"]) for pt in existing_asc)),
        )
        state["peak_force_n"] = peak
        _prune_descending_samples_for_peak(state, mat_id, surface, peak)
        if abs(cur_force - peak) < 1e-6:
            state["force_n"] = cur_force
            record_sampled_force_point(state, _evaluate_state(state))
    else:
        peak = min(
            STAND_FORCE_MAX_N,
            max(float(state["peak_force_n"]), cur_force),
        )
        state["peak_force_n"] = peak
        _prune_descending_samples_for_peak(state, mat_id, surface, peak)


def build_student_rc_curves(
    sampled_points: list[dict[str, Any]],
    material_id: str,
    surface: SurfaceCondition,
) -> dict[str, np.ndarray]:
    """Assemble sorted ascending and descending Rc(Fc) arrays strictly from student-set Fc values."""
    asc = sorted(
        (
            pt
            for pt in sampled_points
            if pt["material_id"] == material_id
            and pt["surface"] == surface
            and pt["direction"] == "increasing"
        ),
        key=lambda pt: float(pt["force_n"]),
    )
    desc = sorted(
        (
            pt
            for pt in sampled_points
            if pt["material_id"] == material_id
            and pt["surface"] == surface
            and pt["direction"] == "decreasing"
        ),
        key=lambda pt: float(pt["force_n"]),
    )
    return {
        "force_asc": np.array([float(pt["force_n"]) for pt in asc], dtype=float),
        "rc_asc": np.array([float(pt["r_c_ohm"]) for pt in asc], dtype=float),
        "force_desc": np.array([float(pt["force_n"]) for pt in desc], dtype=float),
        "rc_desc": np.array([float(pt["r_c_ohm"]) for pt in desc], dtype=float),
    }


def apply_schematic_action(state: MutableMapping[str, Any], action: str) -> bool:
    """Apply an interactive schematic button action directly onto canonical stand state."""
    if action == "force_inc":
        new_force = min(
            STAND_FORCE_MAX_N,
            max(STAND_FORCE_MIN_N, float(state["force_n"]) + SCHEMATIC_FORCE_STEP_N),
        )
        state["direction"] = "increasing"
        state["force_n"] = new_force
        state["peak_force_n"] = min(
            STAND_FORCE_MAX_N,
            max(float(state["peak_force_n"]), new_force),
        )
        record_sampled_force_point(state, _evaluate_state(state))
        return True

    if action == "force_dec":
        cur_force = float(state["force_n"])
        was_increasing = state["direction"] == "increasing"
        state["direction"] = "decreasing"
        if was_increasing:
            reconcile_reversal_on_unload(state)
        new_force = max(STAND_FORCE_MIN_N, cur_force - SCHEMATIC_FORCE_STEP_N)
        state["force_n"] = new_force
        record_sampled_force_point(state, _evaluate_state(state))
        return True

    if action == "toggle_fan":
        state["fan_on"] = not bool(state["fan_on"])
        return True

    if action == "current_inc":
        stand_mode: StandMode = "extended" if state["stand_mode"] == "extended" else "lab_stand"
        max_i = _active_current_max(stand_mode)
        step_i = SCHEMATIC_CURRENT_STEP_LAB_A if stand_mode == "lab_stand" else SCHEMATIC_CURRENT_STEP_EXT_A
        state["current_a"] = min(max_i, max(0.0, float(state["current_a"]) + step_i))
        return True

    if action == "current_dec":
        stand_mode = "extended" if state["stand_mode"] == "extended" else "lab_stand"
        step_i = SCHEMATIC_CURRENT_STEP_LAB_A if stand_mode == "lab_stand" else SCHEMATIC_CURRENT_STEP_EXT_A
        state["current_a"] = max(0.0, float(state["current_a"]) - step_i)
        return True

    if action == "cycle_material":
        mat_ids = list(MATERIALS.keys())
        cur_mat = str(state["material_id"])
        idx = mat_ids.index(cur_mat) if cur_mat in mat_ids else 0
        state["material_id"] = mat_ids[(idx + 1) % len(mat_ids)]
        return True

    if action == "cycle_surface":
        surfs = list(SURFACE_CONDITIONS)
        cur_surf = str(state["surface"])
        idx = surfs.index(cur_surf) if cur_surf in surfs else 0
        state["surface"] = surfs[(idx + 1) % len(surfs)]
        return True

    return False


def _on_schematic_action() -> None:
    comp_state = st.session_state.get("contact_schematic")
    payload: Any = None
    if isinstance(comp_state, Mapping):
        payload = comp_state.get("action")
    elif comp_state is not None:
        payload = getattr(comp_state, "action", None)
    if not isinstance(payload, Mapping):
        return
    action = payload.get("action")
    nonce = payload.get("nonce")
    if not isinstance(action, str):
        return
    if nonce is not None and st.session_state.get("_last_schematic_nonce") == nonce:
        return
    st.session_state["_last_schematic_nonce"] = nonce
    apply_schematic_action(st.session_state, action)


def _on_lang_change() -> None:
    st.session_state["lang"] = st.session_state["lang_radio"]


def _on_stand_mode_change() -> None:
    new_mode: StandMode = st.session_state["stand_mode_radio"]
    st.session_state["stand_mode"] = new_mode
    max_i = _active_current_max(new_mode)
    st.session_state["current_a"] = min(max_i, max(0.0, float(st.session_state["current_a"])))


def _on_material_change() -> None:
    st.session_state["material_id"] = st.session_state["material_select"]


def _on_surface_change() -> None:
    st.session_state["surface"] = st.session_state["surface_select"]


def _on_direction_change() -> None:
    prev_dir = st.session_state.get("direction", "increasing")
    new_dir = st.session_state["direction_radio"]
    st.session_state["direction"] = new_dir
    if prev_dir == "increasing" and new_dir == "decreasing":
        reconcile_reversal_on_unload(st.session_state)


def _on_force_slider_change() -> None:
    val = min(STAND_FORCE_MAX_N, max(STAND_FORCE_MIN_N, float(st.session_state["force_slider"])))
    st.session_state["force_n"] = val
    st.session_state["peak_force_n"] = max(float(st.session_state["peak_force_n"]), val)
    record_sampled_force_point(st.session_state, _evaluate_current_state())


def _on_force_num_change() -> None:
    val = min(STAND_FORCE_MAX_N, max(STAND_FORCE_MIN_N, float(st.session_state["force_num"])))
    st.session_state["force_n"] = val
    st.session_state["peak_force_n"] = max(float(st.session_state["peak_force_n"]), val)
    record_sampled_force_point(st.session_state, _evaluate_current_state())


def _on_peak_force_change() -> None:
    force_n = float(st.session_state["force_n"])
    val = min(STAND_FORCE_MAX_N, max(force_n, float(st.session_state["peak_force_slider"])))
    st.session_state["peak_force_n"] = val
    _prune_descending_samples_for_peak(
        st.session_state,
        str(st.session_state["material_id"]),
        st.session_state["surface"],
        val,
    )


def _on_current_slider_change() -> None:
    max_i = _active_current_max(st.session_state["stand_mode"])
    st.session_state["current_a"] = min(max_i, max(0.0, float(st.session_state["current_slider"])))


def _on_current_num_change() -> None:
    max_i = _active_current_max(st.session_state["stand_mode"])
    st.session_state["current_a"] = min(max_i, max(0.0, float(st.session_state["current_num"])))


def _on_ambient_temp_change() -> None:
    st.session_state["ambient_temp_c"] = min(60.0, max(15.0, float(st.session_state["ambient_temp_slider"])))


def _on_fan_change() -> None:
    st.session_state["fan_on"] = bool(st.session_state["fan_toggle"])


def _on_log_scale_change() -> None:
    st.session_state["log_scale"] = bool(st.session_state["log_scale_cb"])


def _on_notes_change() -> None:
    st.session_state["student_notes"] = str(st.session_state["notes_area"])


def _on_reset_stand() -> None:
    for key in (
        "stand_mode",
        "material_id",
        "surface",
        "direction",
        "force_n",
        "peak_force_n",
        "current_a",
        "ambient_temp_c",
        "fan_on",
        "log_scale",
    ):
        st.session_state[key] = _DEFAULTS[key]
    st.session_state["rc_sampled_points"] = []


def _on_clear_rc_plot() -> None:
    mat_id = str(st.session_state["material_id"])
    surface = st.session_state["surface"]
    st.session_state["rc_sampled_points"] = [
        pt
        for pt in st.session_state.get("rc_sampled_points", [])
        if not (pt["material_id"] == mat_id and pt["surface"] == surface)
    ]


def _append_hysteresis_loop_records() -> None:
    """Capture a complete ascending + descending hysteresis sweep at current stand settings."""
    peak = min(STAND_FORCE_MAX_N, max(STAND_FORCE_MIN_N, float(st.session_state["peak_force_n"])))
    asc_forces = [f for f in _SWEEP_FORCE_STEPS_N if f <= peak]
    if not asc_forces or abs(asc_forces[-1] - peak) > 1e-6:
        asc_forces.append(peak)
    desc_forces = [f for f in reversed(asc_forces) if f < peak]

    records: list[MeasurementRecord] = list(st.session_state["records"])
    next_idx = (records[-1].index + 1) if records else 1

    mat_id = st.session_state["material_id"]
    surface = st.session_state["surface"]
    current_a = float(st.session_state["current_a"])
    ambient_temp_c = float(st.session_state["ambient_temp_c"])
    fan_on = bool(st.session_state["fan_on"])

    for f_n in asc_forces:
        op_pt = evaluate_operating_point(
            material=mat_id,
            force_n=f_n,
            current_a=current_a,
            surface=surface,
            direction="increasing",
            peak_force_n=peak,
            ambient_temp_c=ambient_temp_c,
            fan_on=fan_on,
        )
        records.append(record_from_operating_point(next_idx, op_pt))
        record_sampled_force_point(st.session_state, op_pt)
        next_idx += 1

    # Anchor reversal peak on descending branch so hysteresis loop closes cleanly
    if desc_forces:
        op_peak_desc = evaluate_operating_point(
            material=mat_id,
            force_n=peak,
            current_a=current_a,
            surface=surface,
            direction="decreasing",
            peak_force_n=peak,
            ambient_temp_c=ambient_temp_c,
            fan_on=fan_on,
        )
        record_sampled_force_point(st.session_state, op_peak_desc)

    for f_n in desc_forces:
        op_pt = evaluate_operating_point(
            material=mat_id,
            force_n=f_n,
            current_a=current_a,
            surface=surface,
            direction="decreasing",
            peak_force_n=peak,
            ambient_temp_c=ambient_temp_c,
            fan_on=fan_on,
        )
        records.append(record_from_operating_point(next_idx, op_pt))
        record_sampled_force_point(st.session_state, op_pt)
        next_idx += 1

    st.session_state["records"] = records


def _on_quick_sweep() -> None:
    st.session_state["peak_force_n"] = 500.0
    st.session_state["direction"] = "decreasing"
    st.session_state["force_n"] = 50.0
    _append_hysteresis_loop_records()


def _on_record_point() -> None:
    op = _evaluate_current_state()
    records: list[MeasurementRecord] = list(st.session_state["records"])
    next_idx = (records[-1].index + 1) if records else 1
    records.append(record_from_operating_point(next_idx, op))
    st.session_state["records"] = records
    record_sampled_force_point(st.session_state, op)


def _on_record_loop() -> None:
    _append_hysteresis_loop_records()


def _on_delete_last() -> None:
    records: list[MeasurementRecord] = list(st.session_state["records"])
    if records:
        records.pop()
        st.session_state["records"] = records


def _on_clear_table() -> None:
    st.session_state["records"] = []


def _inject_styles() -> None:
    st.markdown(
        """
<style>
  :root {
    --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  }
  .block-container,
  [data-testid="stMainBlockContainer"] {
    padding-top: 3.75rem;
    padding-bottom: 2.25rem;
  }
  @media (max-width: 1180px) {
    .block-container,
    [data-testid="stMainBlockContainer"] {
      padding-left: 1.25rem;
      padding-right: 1.25rem;
    }
  }
  @media (max-width: 896px) {
    .block-container,
    [data-testid="stMainBlockContainer"] {
      padding-left: 1rem;
      padding-right: 1rem;
    }
  }
  .lab-hero {
    background: linear-gradient(135deg, #f8fafc 0%, #eef3f8 100%);
    border: 1px solid #cbd5e1;
    border-radius: 14px;
    padding: 1.05rem 1.3rem;
    margin-bottom: 0.5rem;
  }
  .lab-badge {
    display: inline-block;
    background: #1B4F72;
    color: #ffffff;
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.03em;
    padding: 0.22rem 0.65rem;
    border-radius: 999px;
    margin-bottom: 0.55rem;
  }
  [data-testid="stMarkdownContainer"] h1.lab-title,
  .lab-hero h1.lab-title {
    margin: 0;
    padding: 0;
    font-size: clamp(1.38rem, 2.05vw, 1.78rem);
    font-weight: 750;
    color: #0f172a;
    line-height: 1.22;
  }
  [data-testid="stMarkdownContainer"] p.lab-subtitle,
  .lab-hero p.lab-subtitle {
    margin: 0.35rem 0 0 0;
    padding: 0;
    font-size: 0.94rem;
    color: #475569;
  }
  .status-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    padding: 0.42rem 0.85rem;
    border-radius: 999px;
    font-size: 0.84rem;
    font-weight: 700;
    border: 1px solid transparent;
    transition: background-color 180ms var(--ease-out), border-color 180ms var(--ease-out), color 180ms ease;
    margin-top: 0.2rem;
  }
  .status-dot {
    width: 9px;
    height: 9px;
    border-radius: 999px;
    display: inline-block;
  }
  .status-pill-normal {
    background: #ecfdf5;
    border-color: #10b981;
    color: #065f46;
  }
  .status-pill-normal .status-dot { background: #10b981; }
  .status-pill-warning {
    background: #fffbeb;
    border-color: #f59e0b;
    color: #92400e;
  }
  .status-pill-warning .status-dot { background: #f59e0b; }
  .status-pill-critical {
    background: #fef2f2;
    border-color: #ef4444;
    color: #991b1b;
  }
  .status-pill-critical .status-dot { background: #ef4444; }
  .kpi-card {
    background: #ffffff;
    border: 1px solid #dbe3ec;
    border-left: 4px solid #1B4F72;
    border-radius: 12px;
    padding: 0.85rem 1.0rem;
    font-variant-numeric: tabular-nums;
    transition: border-color 160ms var(--ease-out), box-shadow 160ms var(--ease-out);
  }
  .kpi-card.kpi-normal { border-left-color: #10b981; }
  .kpi-card.kpi-warning { border-left-color: #f59e0b; }
  .kpi-card.kpi-critical { border-left-color: #ef4444; background: #fffafa; }
  @media (hover: hover) and (pointer: fine) {
    .kpi-card:hover {
      border-color: #94a3b8;
      box-shadow: 0 4px 12px rgba(15, 23, 42, 0.05);
    }
  }
  .kpi-label {
    font-size: 0.78rem;
    font-weight: 600;
    color: #475569;
    margin-bottom: 0.25rem;
  }
  .kpi-value {
    font-size: 1.48rem;
    font-weight: 750;
    color: #0f172a;
    line-height: 1.2;
  }
  .kpi-sub {
    font-size: 0.77rem;
    color: #64748b;
    margin-top: 0.3rem;
    line-height: 1.35;
  }
  .guide-step {
    background: #f8fafc;
    border: 1px solid #dbe3ec;
    border-radius: 10px;
    padding: 0.8rem 1rem;
    margin-bottom: 0.6rem;
  }
  .guide-step-title {
    font-weight: 700;
    color: #1B4F72;
    margin-bottom: 0.25rem;
  }
  .guide-step-note {
    font-size: 0.82rem;
    color: #475569;
    margin-top: 0.35rem;
  }
  div.stButton > button,
  div.stDownloadButton > button {
    height: auto;
    min-height: 2.5rem;
    padding: 0.45rem 0.72rem;
    transition: transform 150ms var(--ease-out), border-color 150ms ease, background-color 150ms ease;
  }
  div.stButton > button [data-testid="stMarkdownContainer"],
  div.stDownloadButton > button [data-testid="stMarkdownContainer"] {
    white-space: normal;
    overflow: visible;
    text-overflow: clip;
    line-height: 1.28;
    text-align: center;
  }
  div.stButton > button [data-testid="stMarkdownContainer"] p,
  div.stDownloadButton > button [data-testid="stMarkdownContainer"] p {
    white-space: normal;
    overflow-wrap: break-word;
    word-break: normal;
  }
  [data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] {
    gap: 0.35rem 0.75rem;
  }
  [data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] label,
  [data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] label p {
    white-space: nowrap;
    word-break: normal;
  }
  [data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] label {
    flex-shrink: 0;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.lab-hero) > [data-testid="stColumn"] {
    min-width: min(100%, 300px);
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has([data-testid="stRadio"]):not(:has(.lab-hero)) > [data-testid="stColumn"] {
    min-width: min(100%, 165px);
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) {
    align-items: stretch;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] {
    min-width: min(100%, 185px);
    display: flex;
    flex-direction: column;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] [data-testid="stVerticalBlock"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] [data-testid="stElementContainer"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] [data-testid="stMarkdown"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] [data-testid="stMarkdown"] > div,
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] [data-testid="stMarkdownContainer"] {
    height: 100%;
    margin-bottom: 0;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.kpi-card) .kpi-card {
    height: 100%;
    box-sizing: border-box;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stButton),
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stDownloadButton) {
    align-items: stretch;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stButton) > [data-testid="stColumn"] {
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stDownloadButton) > [data-testid="stColumn"] {
    min-width: min(100%, 175px);
    display: flex;
    flex-direction: column;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stButton) > [data-testid="stColumn"] [data-testid="stVerticalBlock"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stButton) > [data-testid="stColumn"] [data-testid="stElementContainer"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stButton) > [data-testid="stColumn"] div.stButton,
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stButton) > [data-testid="stColumn"] div.stButton > button,
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stDownloadButton) > [data-testid="stColumn"] [data-testid="stVerticalBlock"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stDownloadButton) > [data-testid="stColumn"] [data-testid="stElementContainer"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stDownloadButton) > [data-testid="stColumn"] div.stDownloadButton,
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stDownloadButton) > [data-testid="stColumn"] div.stDownloadButton > button {
    height: 100%;
  }
  @media (max-width: 1260px) {
    [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(div.stButton) > [data-testid="stColumn"] {
      min-width: min(100%, 220px);
    }
  }
  @media (max-width: 560px) {
    [data-testid="stPlotlyChart"] svg text.gtitle {
      font-size: 10.8px !important;
    }
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(.guide-col-heading) > [data-testid="stColumn"] {
    min-width: min(100%, 280px);
  }
  .guide-col-heading {
    margin: 0.35rem 0 0.55rem 0;
    font-size: 1.05rem;
    font-weight: 700;
    color: #0f172a;
  }
  div.stButton > button:active,
  div.stDownloadButton > button:active {
    transform: scale(0.97);
  }
  @media (prefers-reduced-motion: reduce) {
    .kpi-card,
    .status-pill,
    div.stButton > button,
    div.stDownloadButton > button {
      transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease;
    }
    div.stButton > button:active,
    div.stDownloadButton > button:active {
      transform: none;
    }
  }
</style>
""",
        unsafe_allow_html=True,
    )


def _format_sup_html(text: str) -> str:
    """Escape text for HTML and convert ASCII caret exponents `^(...)` to `<sup>` tags."""
    escaped = html.escape(text)
    return re.sub(
        r"\^\(([^)]+)\)",
        lambda m: f"<sup>{m.group(1).replace('-', '−')}</sup>",
        escaped,
    )


def _format_mohm(r_ohm: float) -> str:
    r_mohm = r_ohm * 1000.0
    if r_mohm >= 100.0:
        return f"{r_mohm:.2f} mΩ"
    if r_mohm >= 1.0:
        return f"{r_mohm:.3f} mΩ"
    return f"{r_mohm:.4f} mΩ"


def _format_voltage(u_v: float) -> str:
    if u_v >= 1.0:
        return f"{u_v:.3f} V"
    return f"{u_v * 1000.0:.2f} mV"


def _render_header(lang: Lang, op: ContactOperatingPoint, u_labels: dict[str, str]) -> None:
    esc = html.escape
    top_left, top_right = st.columns([3.2, 2.0], vertical_alignment="center")

    with top_left:
        st.markdown(
            f"""
<div class="lab-hero">
  <div class="lab-badge">{esc(u_labels['course_badge'])}</div>
  <h1 class="lab-title">{esc(u_labels['app_title'])}</h1>
  <p class="lab-subtitle">{esc(u_labels['app_subtitle'])}</p>
</div>
""",
            unsafe_allow_html=True,
        )

    with top_right:
        lang_col, mode_col = st.columns([1.0, 1.35])
        with lang_col:
            st.radio(
                u_labels["lang_label"],
                options=["ro", "en"],
                format_func=lambda code: _SUPPLEMENTAL_I18N[lang][
                    "lang_ro_btn" if code == "ro" else "lang_en_btn"
                ],
                horizontal=True,
                key="lang_radio",
                on_change=_on_lang_change,
            )
        with mode_col:
            st.radio(
                u_labels["stand_mode_label"],
                options=["lab_stand", "extended"],
                format_func=lambda m: (
                    u_labels["stand_mode_lab"] if m == "lab_stand" else u_labels["stand_mode_ext"]
                ),
                key="stand_mode_radio",
                on_change=_on_stand_mode_change,
                help=(
                    u_labels["stand_mode_lab_desc"]
                    if st.session_state["stand_mode"] == "lab_stand"
                    else u_labels["stand_mode_ext_desc"]
                ),
            )

        status_text = status_label(lang, op.thermal_status)
        status_desc = u_labels[f"status_{op.thermal_status}_desc"]
        st.markdown(
            f"""
<div class="status-pill status-pill-{esc(op.thermal_status)}" title="{esc(status_desc)}">
  <span class="status-dot"></span>
  <span>{esc(u_labels['kpi_status'])}: {esc(status_text)}</span>
</div>
""",
            unsafe_allow_html=True,
        )
        st.caption(status_desc)


def _render_sidebar(lang: Lang, u_labels: dict[str, str]) -> None:
    stand_mode: StandMode = st.session_state["stand_mode"]
    active_i_max = _active_current_max(stand_mode)
    current_step = 0.5 if stand_mode == "lab_stand" else 1.0
    direction: ForceDirection = st.session_state["direction"]
    force_n = float(st.session_state["force_n"])
    mat = get_material(st.session_state["material_id"])

    with st.sidebar:
        st.header(u_labels["controls_header"])

        material_ids = list(MATERIALS.keys())
        st.selectbox(
            u_labels["material_label"],
            options=material_ids,
            format_func=lambda mid: material_label(lang, MATERIALS[mid]),
            key="material_select",
            on_change=_on_material_change,
        )
        source_badge = material_source_label(lang, mat)
        st.caption(
            f"{u_labels['material_source_label']}: {source_badge} · "
            f"c = {mat.c * 1e4:.3f}·10⁻⁴, e = {mat.e * 1e4:.3f}·10⁻⁴, "
            f"θad,c = {mat.theta_ad_c:.0f} °C"
        )

        st.selectbox(
            u_labels["surface_label"],
            options=list(SURFACE_CONDITIONS),
            format_func=lambda s: surface_label(lang, s),
            key="surface_select",
            on_change=_on_surface_change,
        )

        st.markdown("---")
        st.caption(u_labels["force_label"])
        f_col1, f_col2 = st.columns([1.65, 1.0], vertical_alignment="center")
        with f_col1:
            st.slider(
                u_labels["force_label"],
                min_value=STAND_FORCE_MIN_N,
                max_value=STAND_FORCE_MAX_N,
                step=1.0,
                key="force_slider",
                on_change=_on_force_slider_change,
                label_visibility="collapsed",
            )
        with f_col2:
            st.number_input(
                u_labels["force_label"],
                min_value=STAND_FORCE_MIN_N,
                max_value=STAND_FORCE_MAX_N,
                step=1.0,
                format="%.1f",
                key="force_num",
                on_change=_on_force_num_change,
                label_visibility="collapsed",
            )

        st.radio(
            u_labels["direction_label"],
            options=["increasing", "decreasing"],
            format_func=lambda d: direction_label(lang, d),
            key="direction_radio",
            on_change=_on_direction_change,
        )

        st.slider(
            u_labels["peak_force_label"],
            min_value=STAND_FORCE_MIN_N,
            max_value=STAND_FORCE_MAX_N,
            step=5.0,
            key="peak_force_slider",
            on_change=_on_peak_force_change,
            disabled=(direction != "decreasing" or force_n >= STAND_FORCE_MAX_N),
            help=_SUPPLEMENTAL_I18N[lang]["peak_force_hint"],
        )
        if direction == "increasing":
            st.caption(_SUPPLEMENTAL_I18N[lang]["peak_force_inactive_hint"])
        else:
            st.caption(_SUPPLEMENTAL_I18N[lang]["peak_force_hint"])

        st.markdown("---")
        st.caption(u_labels["current_label"])
        i_col1, i_col2 = st.columns([1.65, 1.0], vertical_alignment="center")
        with i_col1:
            st.slider(
                u_labels["current_label"],
                min_value=0.0,
                max_value=active_i_max,
                step=current_step,
                key="current_slider",
                on_change=_on_current_slider_change,
                label_visibility="collapsed",
            )
        with i_col2:
            st.number_input(
                u_labels["current_label"],
                min_value=0.0,
                max_value=active_i_max,
                step=current_step,
                format="%.1f",
                key="current_num",
                on_change=_on_current_num_change,
                label_visibility="collapsed",
            )

        st.slider(
            u_labels["ambient_temp_label"],
            min_value=15.0,
            max_value=60.0,
            step=0.5,
            key="ambient_temp_slider",
            on_change=_on_ambient_temp_change,
        )

        st.toggle(
            u_labels["fan_label"],
            key="fan_toggle",
            on_change=_on_fan_change,
        )

        st.markdown("---")
        st.button(
            u_labels["quick_sweep_btn"],
            key="quick_sweep_btn",
            on_click=_on_quick_sweep,
            type="primary",
            **_stretch_kwargs(_BTN_USES_WIDTH),
        )
        st.button(
            u_labels["reset_btn"],
            key="reset_stand_btn",
            on_click=_on_reset_stand,
            **_stretch_kwargs(_BTN_USES_WIDTH),
        )


def _render_kpis(
    lang: Lang,
    mat: ContactMaterial,
    op: ContactOperatingPoint,
    u_labels: dict[str, str],
) -> None:
    esc = html.escape
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        st.markdown(
            f"""
<div class="kpi-card">
  <div class="kpi-label">{esc(u_labels['kpi_rc'])}</div>
  <div class="kpi-value">{esc(_format_mohm(op.r_c_ohm))}</div>
  <div class="kpi-sub">
    {esc(u_labels['kpi_rs'])}: {esc(_format_mohm(op.r_s_ohm))}<br>
    {esc(u_labels['kpi_rp'])}: {esc(_format_mohm(op.r_p_ohm))} · {esc(u_labels['kpi_spot_radius'])}: {op.spot_radius_um:.1f} µm
  </div>
</div>
""",
            unsafe_allow_html=True,
        )

    with c2:
        st.markdown(
            f"""
<div class="kpi-card">
  <div class="kpi-label">{esc(u_labels['kpi_uc'])}</div>
  <div class="kpi-value">{esc(_format_voltage(op.u_c_v))}</div>
  <div class="kpi-sub">
    {esc(u_labels['kpi_u_limit'])}: {esc(_format_voltage(op.u_limit_v))}<br>
    I = {op.current_a:.1f} A · Fc = {op.force_n:.1f} N
  </div>
</div>
""",
            unsafe_allow_html=True,
        )

    with c3:
        st.markdown(
            f"""
<div class="kpi-card">
  <div class="kpi-label">{esc(u_labels['kpi_power'])}</div>
  <div class="kpi-value">{op.power_w:.3f} W</div>
  <div class="kpi-sub">
    {esc(u_labels['kpi_tau_th'])}: {op.tau_th_s:.0f} s<br>
    θp = {op.ambient_temp_c:.1f} °C
  </div>
</div>
""",
            unsafe_allow_html=True,
        )

    with c4:
        st.markdown(
            f"""
<div class="kpi-card kpi-{esc(op.thermal_status)}">
  <div class="kpi-label">{esc(u_labels['kpi_temp'])}</div>
  <div class="kpi-value">{op.theta_c_c:.2f} °C</div>
  <div class="kpi-sub">
    {esc(u_labels['kpi_delta_t'])}: +{op.delta_t_k:.2f} K<br>
    θad,c = {op.theta_ad_c:.0f} °C · {esc(status_label(lang, op.thermal_status))}
  </div>
</div>
""",
            unsafe_allow_html=True,
        )

    if op.current_a > 0.0 and mat.q_a is not None and mat.q is not None:
        n_ops = compute_electroerosion_operations(mat, op.current_a, mass_loss_kg=1e-3, arc_duration_s=0.01)
        if n_ops is not None:
            ops_str = f"{n_ops:,.0f}" if n_ops >= 100 else f"{n_ops:.1f}"
            st.caption(
                _SUPPLEMENTAL_I18N[lang]["erosion_caption"].format(
                    ops=ops_str,
                    current=op.current_a,
                )
            )


def _render_schematic(lang: Lang, op: ContactOperatingPoint, u_labels: dict[str, str]) -> None:
    st.subheader(u_labels["schematic_header"])
    st.caption(u_labels["schematic_caption"])
    comp = _get_schematic_component()
    if comp is not None:
        svg_html = render_contact_schematic_svg(op, lang)
        comp(
            key="contact_schematic",
            data={"svgHtml": svg_html},
            width="stretch",
            height=360,
            on_action_change=_on_schematic_action,
        )
    else:
        schematic_html = render_contact_schematic_html(op, lang, height_px=360)
        if hasattr(st, "iframe"):
            st.iframe(schematic_html, width="stretch", height=360)
        else:
            components.html(schematic_html, height=360)


def _render_plots(
    lang: Lang,
    mat: ContactMaterial,
    op: ContactOperatingPoint,
    u_labels: dict[str, str],
) -> None:
    st.subheader(u_labels["plots_header"])

    records: list[MeasurementRecord] = list(st.session_state["records"])
    matching_records = [
        rec for rec in records if rec.material_id == mat.id and rec.surface == op.surface
    ]
    sampled_points: list[dict[str, Any]] = list(st.session_state.get("rc_sampled_points", []))
    rc_curves = build_student_rc_curves(sampled_points, mat.id, op.surface)

    active_i_max = _active_current_max(st.session_state["stand_mode"])
    uc_curve = generate_uc_vs_current_curve(
        r_c_ohm=op.r_c_ohm,
        i_max_a=active_i_max,
    )
    tt_curve = generate_temperature_transient(
        t_c_k=op.t_c_k,
        t_p_k=op.t_p_k,
        fan_on=op.fan_on,
    )

    tab_rc, tab_uc, tab_tt = st.tabs(
        [u_labels["tab_rc"], u_labels["tab_uc"], u_labels["tab_tt"]]
    )

    with tab_rc:
        n_asc = len(rc_curves["force_asc"])
        n_desc = len(rc_curves["force_desc"])
        n_total = n_asc + n_desc

        rc_ctrl_left, rc_ctrl_right = st.columns([2.4, 1.0], vertical_alignment="center")
        with rc_ctrl_left:
            st.checkbox(
                u_labels["log_scale_label"],
                key="log_scale_cb",
                on_change=_on_log_scale_change,
            )
        with rc_ctrl_right:
            st.button(
                u_labels["clear_rc_plot_btn"],
                key="clear_rc_plot_btn",
                on_click=_on_clear_rc_plot,
                disabled=(n_total == 0),
                **_stretch_kwargs(_BTN_USES_WIDTH),
            )
        st.caption(
            f"{u_labels['rc_points_count_label']}: {n_total} (↑ {n_asc} · ↓ {n_desc})"
        )

        fig_rc = build_rc_vs_force_figure(
            rc_curves,
            op,
            lang,
            recorded_points=matching_records,
            log_scale=bool(st.session_state["log_scale"]),
            show_curve_markers=True,
            x_range=(0.0, STAND_FORCE_MAX_N + 20.0),
        )
        st.plotly_chart(fig_rc, key="plot_rc_force", **_stretch_kwargs(_PLOTLY_USES_WIDTH))

    with tab_uc:
        fig_uc = build_uc_vs_current_figure(uc_curve, op, lang)
        st.plotly_chart(fig_uc, key="plot_uc_current", **_stretch_kwargs(_PLOTLY_USES_WIDTH))

    with tab_tt:
        fig_tt = build_temperature_transient_figure(tt_curve, op, lang)
        st.plotly_chart(fig_tt, key="plot_temp_transient", **_stretch_kwargs(_PLOTLY_USES_WIDTH))


def _render_student_lab_mode(
    lang: Lang,
    op: ContactOperatingPoint,
    u_labels: dict[str, str],
) -> None:
    st.subheader(u_labels["student_lab_header"])
    tab_recording, tab_guide = st.tabs([u_labels["tab_recording"], u_labels["tab_guide"]])

    records: list[MeasurementRecord] = list(st.session_state["records"])

    with tab_recording:
        b1, b2, b3, b4 = st.columns([1.2, 1.55, 0.95, 0.85])
        with b1:
            st.button(
                u_labels["record_point_btn"],
                key="record_point_btn",
                on_click=_on_record_point,
                type="primary",
                **_stretch_kwargs(_BTN_USES_WIDTH),
            )
        with b2:
            st.button(
                u_labels["record_loop_btn"],
                key="record_loop_btn",
                on_click=_on_record_loop,
                **_stretch_kwargs(_BTN_USES_WIDTH),
            )
        with b3:
            st.button(
                u_labels["delete_last_btn"],
                key="delete_last_btn",
                on_click=_on_delete_last,
                disabled=(len(records) == 0),
                **_stretch_kwargs(_BTN_USES_WIDTH),
            )
        with b4:
            st.button(
                u_labels["clear_table_btn"],
                key="clear_table_btn",
                on_click=_on_clear_table,
                disabled=(len(records) == 0),
                **_stretch_kwargs(_BTN_USES_WIDTH),
            )

        st.caption(f"{u_labels['table_count_label']}: {len(records)}")

        if records:
            df = records_to_dataframe(records, lang)
            st.dataframe(df, hide_index=True, **_stretch_kwargs(_DF_USES_WIDTH))
        else:
            st.info(u_labels["empty_table_msg"])

        st.text_area(
            u_labels["notes_label"],
            placeholder=u_labels["notes_placeholder"],
            key="notes_area",
            on_change=_on_notes_change,
            height=105,
        )

        notes = str(st.session_state["student_notes"])
        csv_bytes = export_records_csv(records, lang)
        excel_bytes = export_lab_report_excel(records, op, lang, student_notes=notes)

        dl1, dl2 = st.columns(2)
        with dl1:
            st.download_button(
                label=u_labels["export_csv_btn"],
                data=csv_bytes,
                file_name=f"contact_lab_measurements_{lang}.csv",
                mime="text/csv",
                key="download_csv_btn",
                **_stretch_kwargs(_DL_USES_WIDTH),
            )
        with dl2:
            st.download_button(
                label=u_labels["export_excel_btn"],
                data=excel_bytes,
                file_name=f"contact_lab_report_{lang}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="download_excel_btn",
                **_stretch_kwargs(_DL_USES_WIDTH),
            )

    with tab_guide:
        guide = get_lab_guide(lang)
        st.markdown(f"### {guide.title}")
        st.write(guide.objective)

        esc = html.escape
        spec_col, theory_col = st.columns(2)
        with spec_col:
            st.markdown(
                f'<h4 class="guide-col-heading">{esc(u_labels["stand_specs_heading"])}</h4>',
                unsafe_allow_html=True,
            )
            for item in guide.hardware_specs:
                st.markdown(f"- {item}")
        with theory_col:
            st.markdown(
                f'<h4 class="guide-col-heading">{esc(u_labels["theory_heading"])}</h4>',
                unsafe_allow_html=True,
            )
            for item in guide.theory_highlights:
                st.markdown(f"- {_format_sup_html(item)}", unsafe_allow_html=True)

        st.markdown(f"#### {u_labels['steps_heading']}")
        for step in guide.steps:
            st.markdown(
                f"""
<div class="guide-step">
  <div class="guide-step-title">{step.number}. {esc(step.title)}</div>
  <div>{esc(step.instruction)}</div>
  <div class="guide-step-note">{esc(step.stand_note)}</div>
</div>
""",
                unsafe_allow_html=True,
            )

        st.markdown(f"#### {u_labels['questions_heading']}")
        for q in guide.questions:
            st.markdown(f"**Q{q.number} ({q.topic}):** {q.question}")
            with st.expander(u_labels["show_answer_label"]):
                st.markdown(
                    f"**{esc(u_labels['hint_label'])}:** {_format_sup_html(q.hint)}",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f"**{esc(u_labels['answer_label'])}:** {_format_sup_html(q.answer_key)}",
                    unsafe_allow_html=True,
                )


def run_app() -> None:
    """Render the full bilingual Virtual Electrical Contact Test Stand application."""
    _init_and_clamp_session_state()
    _inject_styles()

    lang: Lang = st.session_state["lang"]
    u_labels = ui_labels(lang)
    mat = get_material(st.session_state["material_id"])
    op = _evaluate_current_state()

    _render_header(lang, op, u_labels)
    _render_sidebar(lang, u_labels)
    _render_kpis(lang, mat, op, u_labels)
    st.markdown("")
    _render_schematic(lang, op, u_labels)
    st.markdown("")
    _render_plots(lang, mat, op, u_labels)
    st.markdown("")
    _render_student_lab_mode(lang, op, u_labels)


__all__ = [
    "SCHEMATIC_CURRENT_STEP_EXT_A",
    "SCHEMATIC_CURRENT_STEP_LAB_A",
    "SCHEMATIC_FORCE_STEP_N",
    "apply_schematic_action",
    "build_student_rc_curves",
    "reconcile_reversal_on_unload",
    "record_sampled_force_point",
    "run_app",
]
