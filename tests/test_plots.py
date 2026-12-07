"""Tests for interactive Plotly builders in contact_lab.plots."""

from __future__ import annotations

import plotly.graph_objects as go
import pytest

from contact_lab.exports import record_from_operating_point
from contact_lab.i18n import Lang, direction_label, plot_labels
from contact_lab.materials import get_material
from contact_lab.physics import (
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


@pytest.mark.parametrize("lang", ["ro", "en"])
@pytest.mark.parametrize("log_scale", [False, True])
def test_build_rc_vs_force_figure_traces_and_scaling(lang: Lang, log_scale: bool) -> None:
    mat = get_material("copper_clean")
    curves = generate_rc_vs_force_curves(
        mat, surface="oxidized", peak_force_n=350.0, f_min_n=5.0, f_max_n=500.0, num_points=80
    )
    op = evaluate_operating_point(
        mat,
        force_n=120.0,
        current_a=30.0,
        surface="oxidized",
        direction="decreasing",
        peak_force_n=350.0,
    )
    labels = plot_labels(lang)

    # Test with MeasurementRecord sequence
    rec = record_from_operating_point(1, op, timestamp_iso="2026-12-07T10:00:00Z")
    fig_rec = build_rc_vs_force_figure(
        curves, op, lang, recorded_points=[rec], log_scale=log_scale
    )
    assert isinstance(fig_rec, go.Figure)
    assert fig_rec.layout.title.text == labels["rc_title"]
    assert fig_rec.layout.xaxis.title.text == labels["rc_x_axis"]
    assert fig_rec.layout.yaxis.title.text == labels["rc_y_axis"]
    assert fig_rec.layout.yaxis.type == ("log" if log_scale else "linear")

    trace_names = [trace.name for trace in fig_rec.data]
    assert labels["rc_asc_trace"] in trace_names
    assert labels["rc_desc_trace"] in trace_names
    assert labels["rc_recorded_points"] in trace_names
    assert labels["rc_op_point"] in trace_names

    # Verify Ohm -> mOhm unit conversion
    asc_trace = next(tr for tr in fig_rec.data if tr.name == labels["rc_asc_trace"])
    assert list(asc_trace.y[:3]) == pytest.approx(list(curves["rc_asc"][:3] * 1000.0), rel=1e-12)

    op_trace = next(tr for tr in fig_rec.data if tr.name == labels["rc_op_point"])
    assert op_trace.x[0] == pytest.approx(op.force_n)
    assert op_trace.y[0] == pytest.approx(op.r_c_ohm * 1000.0, rel=1e-12)

    rec_trace = next(tr for tr in fig_rec.data if tr.name == labels["rc_recorded_points"])
    assert rec_trace.x[0] == pytest.approx(rec.force_n)
    assert rec_trace.y[0] == pytest.approx(rec.r_c_ohm * 1000.0, rel=1e-12)
    assert rec_trace.customdata[0] == direction_label(lang, rec.direction)

    # Test with Mapping sequence
    mapping_pts = [
        {"force_n": 50.0, "r_c_ohm": 0.012, "direction": "increasing"},
        {"force_n": 100.0, "r_c_ohm": 0.007, "direction": "decreasing"},
    ]
    fig_map = build_rc_vs_force_figure(curves, op, lang, recorded_points=mapping_pts)
    rec_trace_map = next(tr for tr in fig_map.data if tr.name == labels["rc_recorded_points"])
    assert list(rec_trace_map.x) == pytest.approx([50.0, 100.0])
    assert list(rec_trace_map.y) == pytest.approx([12.0, 7.0])
    assert list(rec_trace_map.customdata) == [
        direction_label(lang, "increasing"),
        direction_label(lang, "decreasing"),
    ]


def test_build_rc_vs_force_single_point_descending_edge_case() -> None:
    mat = get_material("silver")
    curves = generate_rc_vs_force_curves(
        mat, surface="clean", peak_force_n=5.0, f_min_n=5.0, f_max_n=500.0, num_points=40
    )
    op = evaluate_operating_point(mat, force_n=5.0, current_a=20.0, surface="clean")
    labels = plot_labels("en")

    fig = build_rc_vs_force_figure(curves, op, "en")
    desc_trace = next(tr for tr in fig.data if tr.name == labels["rc_desc_trace"])
    assert len(desc_trace.x) == 1
    assert desc_trace.mode == "markers"
    assert desc_trace.x[0] == pytest.approx(5.0)
    assert desc_trace.y[0] == pytest.approx(curves["rc_desc"][0] * 1000.0, rel=1e-12)


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_build_uc_vs_current_figure(lang: Lang) -> None:
    op = evaluate_operating_point("aluminum", force_n=30.0, current_a=25.0, surface="oxidized")
    curve = generate_uc_vs_current_curve(op.r_c_ohm, i_max_a=50.0, num_points=60)
    labels = plot_labels(lang)

    fig = build_uc_vs_current_figure(curve, op, lang)
    assert isinstance(fig, go.Figure)
    assert fig.layout.title.text == labels["uc_title"]
    assert fig.layout.xaxis.title.text == labels["uc_x_axis"]
    assert fig.layout.yaxis.title.text == labels["uc_y_axis"]

    trace_names = [tr.name for tr in fig.data]
    assert trace_names == [labels["uc_trace"], labels["uc_limit_trace"], labels["uc_op_point"]]

    uc_trace = fig.data[0]
    lim_trace = fig.data[1]
    op_trace = fig.data[2]

    assert list(uc_trace.y[-3:]) == pytest.approx(list(curve["u_c_v"][-3:] * 1000.0), rel=1e-12)
    assert list(lim_trace.y) == pytest.approx([op.u_limit_v * 1000.0, op.u_limit_v * 1000.0])
    assert op_trace.x[0] == pytest.approx(op.current_a)
    assert op_trace.y[0] == pytest.approx(op.u_c_v * 1000.0, rel=1e-12)


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_build_temperature_transient_figure(lang: Lang) -> None:
    op = evaluate_operating_point(
        "copper_clean", force_n=25.0, current_a=45.0, surface="oxidized", ambient_temp_c=22.0, fan_on=False
    )
    curve = generate_temperature_transient(op.t_c_k, op.t_p_k, fan_on=op.fan_on, t_max_s=180.0, num_points=90)
    labels = plot_labels(lang)

    fig = build_temperature_transient_figure(curve, op, lang)
    assert isinstance(fig, go.Figure)
    assert fig.layout.title.text == labels["tt_title"]
    assert fig.layout.xaxis.title.text == labels["tt_x_axis"]
    assert fig.layout.yaxis.title.text == labels["tt_y_axis"]

    trace_by_name = {tr.name: tr for tr in fig.data}
    assert set(trace_by_name.keys()) == {
        labels["tt_trace"],
        labels["tt_tp_ref"],
        labels["tt_dt10_ref"],
        labels["tt_steady_ref"],
        labels["tt_admissible_ref"],
    }

    assert list(trace_by_name[labels["tt_tp_ref"]].y) == pytest.approx([22.0, 22.0])
    assert list(trace_by_name[labels["tt_dt10_ref"]].y) == pytest.approx([32.0, 32.0])
    assert list(trace_by_name[labels["tt_steady_ref"]].y) == pytest.approx([op.theta_c_c, op.theta_c_c])
    assert list(trace_by_name[labels["tt_admissible_ref"]].y) == pytest.approx([op.theta_ad_c, op.theta_ad_c])


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_plot_layout_reserves_legend_clearance_and_clean_theta_notation(lang: Lang) -> None:
    mat = get_material("copper_clean")
    op = evaluate_operating_point(mat, force_n=50.0, current_a=25.0)
    rc_fig = build_rc_vs_force_figure(
        generate_rc_vs_force_curves(mat, "clean", 500.0), op, lang
    )
    tt_fig = build_temperature_transient_figure(
        generate_temperature_transient(op.t_c_k, op.t_p_k, fan_on=True), op, lang
    )

    for fig in (rc_fig, tt_fig):
        assert fig.layout.height >= 470
        assert fig.layout.margin.t >= 72
        assert fig.layout.margin.b >= 155
        assert fig.layout.title.yref == "container"
        assert fig.layout.legend.y <= -0.25
        assert fig.layout.xaxis.automargin is True

    assert tt_fig.layout.margin.b >= 185

    tt_names = [tr.name for tr in tt_fig.data]
    assert any("θad,c" in name for name in tt_names)
    assert all("θad^c" not in name for name in tt_names)
