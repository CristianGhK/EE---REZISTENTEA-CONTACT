"""Plotly figure builders for Rc(Fc), Uc(I), and thermal transient T(t)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import plotly.graph_objects as go

from contact_lab.exports import MeasurementRecord
from contact_lab.i18n import Lang, direction_label, plot_labels
from contact_lab.materials import ForceDirection
from contact_lab.physics import ContactOperatingPoint, ThermalStatus

_STATUS_COLORS: dict[ThermalStatus, str] = {
    "normal": "#059669",
    "warning": "#d97706",
    "critical": "#dc2626",
}


def _status_color(status: ThermalStatus) -> str:
    return _STATUS_COLORS.get(status, "#1d4ed8")


def _apply_common_layout(
    fig: go.Figure,
    title: str,
    x_title: str,
    y_title: str,
    *,
    y_type: str = "linear",
    height: int = 516,
    margin_b: int = 164,
) -> go.Figure:
    fig.update_layout(
        title=dict(
            text=title,
            x=0.01,
            xanchor="left",
            y=0.925,
            yref="container",
            yanchor="top",
            font=dict(size=13.5, color="#0f172a"),
        ),
        template="plotly_white",
        height=height,
        margin=dict(l=64, r=20, t=78, b=margin_b),
        hovermode="closest",
        font=dict(
            family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
            size=12.5,
            color="#1e293b",
        ),
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.26,
            xanchor="center",
            x=0.48,
            bgcolor="rgba(255,255,255,0.88)",
            bordercolor="#e2e8f0",
            borderwidth=1,
            font=dict(size=11.5),
        ),
        xaxis=dict(
            title=dict(text=x_title, font=dict(size=13), standoff=10),
            automargin=True,
            showgrid=True,
            gridcolor="#e2e8f0",
            zeroline=False,
        ),
        yaxis=dict(
            title=dict(text=y_title, font=dict(size=13)),
            type=y_type,
            showgrid=True,
            gridcolor="#e2e8f0",
            zeroline=False,
        ),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
    )
    return fig


def _extract_recorded_point(
    point: MeasurementRecord | Mapping[str, Any],
) -> tuple[float, float, ForceDirection]:
    if isinstance(point, Mapping):
        force_n = float(point["force_n"])
        r_c_ohm = float(point["r_c_ohm"])
        raw_dir = point.get("direction", "increasing")
    else:
        force_n = float(point.force_n)
        r_c_ohm = float(point.r_c_ohm)
        raw_dir = point.direction
    direction: ForceDirection = "decreasing" if raw_dir == "decreasing" else "increasing"
    return force_n, r_c_ohm, direction


def build_rc_vs_force_figure(
    curves: dict[str, np.ndarray] | None,
    op: ContactOperatingPoint,
    lang: Lang,
    recorded_points: Sequence[MeasurementRecord | Mapping[str, Any]] | None = None,
    log_scale: bool = False,
    *,
    show_curve_markers: bool = False,
    x_range: tuple[float, float] | None = None,
) -> go.Figure:
    """Build interactive Plotly figure for Rc(Fc) ascending, descending hysteresis, and points."""
    labels = plot_labels(lang)
    fig = go.Figure()
    curve_map = curves or {}

    force_asc = np.asarray(curve_map.get("force_asc", np.array([], dtype=float)), dtype=float)
    rc_asc_mohm = np.asarray(curve_map.get("rc_asc", np.array([], dtype=float)), dtype=float) * 1000.0
    if len(force_asc) >= 1 and len(rc_asc_mohm) == len(force_asc):
        if len(force_asc) == 1:
            asc_mode = "markers"
        elif show_curve_markers:
            asc_mode = "lines+markers"
        else:
            asc_mode = "lines"
        fig.add_trace(
            go.Scatter(
                x=force_asc,
                y=rc_asc_mohm,
                mode=asc_mode,
                name=labels["rc_asc_trace"],
                line=dict(color="#1d4ed8", width=2.8),
                marker=dict(color="#1d4ed8", size=8, symbol="circle", line=dict(width=1.2, color="#ffffff")),
                hovertemplate=(
                    f"{labels['rc_asc_trace']}<br>"
                    "Fc: %{x:.2f} N<br>"
                    "Rc: %{y:.4f} mΩ<extra></extra>"
                ),
            )
        )

    force_desc = np.asarray(curve_map.get("force_desc", np.array([], dtype=float)), dtype=float)
    rc_desc_mohm = np.asarray(curve_map.get("rc_desc", np.array([], dtype=float)), dtype=float) * 1000.0
    if len(force_desc) >= 1 and len(rc_desc_mohm) == len(force_desc):
        if len(force_desc) == 1:
            desc_mode = "markers"
        elif show_curve_markers:
            desc_mode = "lines+markers"
        else:
            desc_mode = "lines"
        fig.add_trace(
            go.Scatter(
                x=force_desc,
                y=rc_desc_mohm,
                mode=desc_mode,
                name=labels["rc_desc_trace"],
                line=dict(color="#0d9488", width=2.5, dash="dash"),
                marker=dict(color="#0d9488", size=9, symbol="diamond", line=dict(width=1.2, color="#ffffff")),
                hovertemplate=(
                    f"{labels['rc_desc_trace']}<br>"
                    "Fc: %{x:.2f} N<br>"
                    "Rc: %{y:.4f} mΩ<extra></extra>"
                ),
            )
        )

    has_recorded = bool(recorded_points)
    if recorded_points:
        rec_forces: list[float] = []
        rec_rc_mohm: list[float] = []
        rec_dirs: list[str] = []
        for item in recorded_points:
            f_n, r_c_ohm, direction = _extract_recorded_point(item)
            rec_forces.append(f_n)
            rec_rc_mohm.append(r_c_ohm * 1000.0)
            rec_dirs.append(direction_label(lang, direction))

        fig.add_trace(
            go.Scatter(
                x=rec_forces,
                y=rec_rc_mohm,
                mode="markers",
                name=labels["rc_recorded_points"],
                customdata=rec_dirs,
                marker=dict(
                    size=9,
                    color="#7c3aed",
                    symbol="circle",
                    line=dict(width=1.4, color="#ffffff"),
                ),
                hovertemplate=(
                    f"{labels['rc_recorded_points']}<br>"
                    "%{customdata}<br>"
                    "Fc: %{x:.2f} N<br>"
                    "Rc: %{y:.4f} mΩ<extra></extra>"
                ),
            )
        )

    op_color = _status_color(op.thermal_status)
    op_dir_lbl = direction_label(lang, op.direction)
    op_rc_mohm = op.r_c_ohm * 1000.0
    fig.add_trace(
        go.Scatter(
            x=[op.force_n],
            y=[op_rc_mohm],
            mode="markers",
            name=labels["rc_op_point"],
            marker=dict(
                size=14,
                symbol="star",
                color=op_color,
                line=dict(width=1.5, color="#0f172a"),
            ),
            hovertemplate=(
                f"{labels['rc_op_point']}<br>"
                f"{op_dir_lbl}<br>"
                "Fc: %{x:.2f} N<br>"
                "Rc: %{y:.4f} mΩ<extra></extra>"
            ),
        )
    )

    fig = _apply_common_layout(
        fig,
        title=labels["rc_title"],
        x_title=labels["rc_x_axis"],
        y_title=labels["rc_y_axis"],
        y_type="log" if log_scale else "linear",
    )

    if x_range is not None:
        fig.update_xaxes(range=[float(x_range[0]), float(x_range[1])])

    if len(force_asc) == 0 and len(force_desc) == 0 and not has_recorded:
        if not log_scale:
            y_upper = max(op_rc_mohm * 2.1, 0.05)
            fig.update_yaxes(range=[0.0, y_upper])
        fig.add_annotation(
            text=labels["rc_empty_hint"],
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.88,
            showarrow=False,
            font=dict(size=12, color="#475569"),
            bgcolor="rgba(248, 250, 252, 0.94)",
            bordercolor="#cbd5e1",
            borderwidth=1,
            borderpad=7,
        )

    return fig


def build_uc_vs_current_figure(
    curve: dict[str, np.ndarray],
    op: ContactOperatingPoint,
    lang: Lang,
) -> go.Figure:
    """Build interactive Plotly figure for Uc(I), admissible voltage Ulim, and operating point."""
    labels = plot_labels(lang)
    fig = go.Figure()

    current_a = np.asarray(curve["current_a"], dtype=float)
    uc_mv = np.asarray(curve["u_c_v"], dtype=float) * 1000.0

    fig.add_trace(
        go.Scatter(
            x=current_a,
            y=uc_mv,
            mode="lines",
            name=labels["uc_trace"],
            line=dict(color="#2563eb", width=2.8),
            hovertemplate=(
                f"{labels['uc_trace']}<br>"
                "I: %{x:.2f} A<br>"
                "Uc: %{y:.3f} mV<extra></extra>"
            ),
        )
    )

    u_limit_mv = op.u_limit_v * 1000.0
    x_min = float(current_a[0]) if len(current_a) else 0.0
    x_max = float(current_a[-1]) if len(current_a) else max(op.current_a, 50.0)
    fig.add_trace(
        go.Scatter(
            x=[x_min, x_max],
            y=[u_limit_mv, u_limit_mv],
            mode="lines",
            name=labels["uc_limit_trace"],
            line=dict(color="#dc2626", width=2.1, dash="dash"),
            hovertemplate=(
                f"{labels['uc_limit_trace']}<br>"
                "Ulim: %{y:.2f} mV<extra></extra>"
            ),
        )
    )

    op_color = _status_color(op.thermal_status)
    fig.add_trace(
        go.Scatter(
            x=[op.current_a],
            y=[op.u_c_v * 1000.0],
            mode="markers",
            name=labels["uc_op_point"],
            marker=dict(
                size=12,
                symbol="circle",
                color=op_color,
                line=dict(width=1.8, color="#0f172a"),
            ),
            hovertemplate=(
                f"{labels['uc_op_point']}<br>"
                "I: %{x:.2f} A<br>"
                "Uc: %{y:.3f} mV<extra></extra>"
            ),
        )
    )

    return _apply_common_layout(
        fig,
        title=labels["uc_title"],
        x_title=labels["uc_x_axis"],
        y_title=labels["uc_y_axis"],
    )


def build_temperature_transient_figure(
    curve: dict[str, np.ndarray],
    op: ContactOperatingPoint,
    lang: Lang,
) -> go.Figure:
    """Build interactive Plotly figure for transient temperature T(t) with thermal limits."""
    labels = plot_labels(lang)
    fig = go.Figure()

    time_s = np.asarray(curve["time_s"], dtype=float)
    temp_c = np.asarray(curve["temp_c"], dtype=float)

    fig.add_trace(
        go.Scatter(
            x=time_s,
            y=temp_c,
            mode="lines",
            name=labels["tt_trace"],
            line=dict(color="#ea580c", width=3.0),
            hovertemplate=(
                f"{labels['tt_trace']}<br>"
                "t: %{x:.1f} s<br>"
                "θ: %{y:.2f} °C<extra></extra>"
            ),
        )
    )

    t_min = float(time_s[0]) if len(time_s) else 0.0
    t_max = float(time_s[-1]) if len(time_s) else 180.0

    ref_specs: tuple[tuple[str, float, str, str], ...] = (
        ("tt_tp_ref", op.ambient_temp_c, "#64748b", "dot"),
        ("tt_dt10_ref", op.ambient_temp_c + 10.0, "#d97706", "dashdot"),
        ("tt_steady_ref", op.theta_c_c, "#2563eb", "dash"),
        ("tt_admissible_ref", op.theta_ad_c, "#dc2626", "dash"),
    )
    for key, y_val, color, dash in ref_specs:
        fig.add_trace(
            go.Scatter(
                x=[t_min, t_max],
                y=[y_val, y_val],
                mode="lines",
                name=labels[key],
                line=dict(color=color, width=1.8, dash=dash),
                hovertemplate=(
                    f"{labels[key]}<br>"
                    "θ: %{y:.2f} °C<extra></extra>"
                ),
            )
        )

    return _apply_common_layout(
        fig,
        title=labels["tt_title"],
        x_title=labels["tt_x_axis"],
        y_title=labels["tt_y_axis"],
        height=544,
        margin_b=192,
    )


__all__ = [
    "build_rc_vs_force_figure",
    "build_temperature_transient_figure",
    "build_uc_vs_current_figure",
]
