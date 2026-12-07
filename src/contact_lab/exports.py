"""Measurement record schema and bilingual CSV, Markdown, and HTML report exporters."""

from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime, timezone

import pandas as pd

from contact_lab.i18n import (
    Lang,
    direction_label,
    export_headers,
    material_label,
    material_source_label,
    report_labels,
    status_label,
    surface_label,
    ui_labels,
)
from contact_lab.lab_guide import get_lab_guide
from contact_lab.materials import ForceDirection, SurfaceCondition, get_material
from contact_lab.physics import ContactOperatingPoint, ThermalStatus

_EXPORT_FIELD_ORDER: tuple[str, ...] = (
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


@dataclass(frozen=True)
class MeasurementRecord:
    """Immutable snapshot of stand configuration and computed metrics at capture time."""

    index: int
    timestamp_iso: str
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
    theta_c_c: float
    delta_t_k: float
    thermal_status: ThermalStatus


def record_from_operating_point(
    index: int,
    op: ContactOperatingPoint,
    timestamp_iso: str | None = None,
) -> MeasurementRecord:
    """Create a MeasurementRecord from a live ContactOperatingPoint."""
    ts = (
        timestamp_iso
        if timestamp_iso is not None
        else datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    )
    return MeasurementRecord(
        index=int(index),
        timestamp_iso=str(ts),
        material_id=op.material_id,
        surface=op.surface,
        direction=op.direction,
        force_n=float(op.force_n),
        peak_force_n=float(op.peak_force_n),
        current_a=float(op.current_a),
        ambient_temp_c=float(op.ambient_temp_c),
        fan_on=bool(op.fan_on),
        r_s_ohm=float(op.r_s_ohm),
        r_p_ohm=float(op.r_p_ohm),
        r_c_ohm=float(op.r_c_ohm),
        u_c_v=float(op.u_c_v),
        power_w=float(op.power_w),
        theta_c_c=float(op.theta_c_c),
        delta_t_k=float(op.delta_t_k),
        thermal_status=op.thermal_status,
    )


def records_to_dataframe(records: list[MeasurementRecord], lang: Lang) -> pd.DataFrame:
    """Convert recorded measurements into a localized pandas DataFrame (mΩ and mV)."""
    headers = export_headers(lang)
    r_labels = report_labels(lang)
    columns = [headers[key] for key in _EXPORT_FIELD_ORDER]

    if not records:
        return pd.DataFrame(columns=columns)

    rows: list[dict[str, object]] = []
    for rec in records:
        mat = get_material(rec.material_id)
        rows.append(
            {
                headers["index"]: rec.index,
                headers["timestamp"]: rec.timestamp_iso,
                headers["material"]: material_label(lang, mat),
                headers["surface"]: surface_label(lang, rec.surface),
                headers["direction"]: direction_label(lang, rec.direction),
                headers["force_n"]: rec.force_n,
                headers["peak_force_n"]: rec.peak_force_n,
                headers["current_a"]: rec.current_a,
                headers["ambient_temp_c"]: rec.ambient_temp_c,
                headers["fan_on"]: r_labels["yes"] if rec.fan_on else r_labels["no"],
                headers["r_s_mohm"]: rec.r_s_ohm * 1000.0,
                headers["r_p_mohm"]: rec.r_p_ohm * 1000.0,
                headers["r_c_mohm"]: rec.r_c_ohm * 1000.0,
                headers["u_c_mv"]: rec.u_c_v * 1000.0,
                headers["power_w"]: rec.power_w,
                headers["theta_c_c"]: rec.theta_c_c,
                headers["delta_t_k"]: rec.delta_t_k,
                headers["thermal_status"]: status_label(lang, rec.thermal_status),
            }
        )

    return pd.DataFrame(rows, columns=columns)


def export_records_csv(records: list[MeasurementRecord], lang: Lang) -> bytes:
    """Export measurement records to UTF-8 BOM CSV bytes with localized headers."""
    df = records_to_dataframe(records, lang)
    return df.to_csv(index=False).encode("utf-8-sig")


def _compute_hysteresis_pairs(
    records: list[MeasurementRecord],
    lang: Lang,
) -> list[dict[str, str | float]]:
    """Find matching (material, surface, force) pairs with both ↑ and ↓ recordings."""
    inc_by_key: dict[tuple[str, SurfaceCondition, float], MeasurementRecord] = {}
    dec_by_key: dict[tuple[str, SurfaceCondition, float], MeasurementRecord] = {}

    for rec in records:
        key = (rec.material_id, rec.surface, round(rec.force_n, 4))
        if rec.direction == "increasing":
            inc_by_key[key] = rec
        elif rec.direction == "decreasing":
            dec_by_key[key] = rec

    common_keys = sorted(set(inc_by_key) & set(dec_by_key), key=lambda k: (k[0], k[1], k[2]))
    pairs: list[dict[str, str | float]] = []
    for key in common_keys:
        inc = inc_by_key[key]
        dec = dec_by_key[key]
        mat = get_material(inc.material_id)
        rc_inc_mohm = inc.r_c_ohm * 1000.0
        rc_dec_mohm = dec.r_c_ohm * 1000.0
        diff_mohm = rc_inc_mohm - rc_dec_mohm
        pct = (diff_mohm / rc_inc_mohm * 100.0) if rc_inc_mohm > 0 else 0.0
        pairs.append(
            {
                "material": material_label(lang, mat),
                "surface": surface_label(lang, inc.surface),
                "force_n": inc.force_n,
                "rc_inc_mohm": rc_inc_mohm,
                "rc_dec_mohm": rc_dec_mohm,
                "diff_mohm": diff_mohm,
                "diff_pct": pct,
            }
        )
    return pairs


def _has_hysteresis_directions(records: list[MeasurementRecord]) -> bool:
    directions = {rec.direction for rec in records}
    return "increasing" in directions and "decreasing" in directions


def _format_cell(value: object) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def export_lab_report_markdown(
    records: list[MeasurementRecord],
    current_op: ContactOperatingPoint,
    lang: Lang,
    student_notes: str = "",
) -> str:
    """Generate a comprehensive bilingual Markdown laboratory report."""
    r_labels = report_labels(lang)
    u_labels = ui_labels(lang)
    headers = export_headers(lang)
    guide = get_lab_guide(lang)
    mat = get_material(current_op.material_id)
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines: list[str] = [
        f"# {r_labels['title']}",
        "",
        f"*{r_labels['subtitle']}*",
        "",
        f"**{r_labels['generated_at']}:** {now_iso}",
        "",
        f"## {r_labels['stand_params_heading']}",
        "",
        f"- **{u_labels['material_label']}:** {material_label(lang, mat)} (`{material_source_label(lang, mat)}`)",
        f"- **{u_labels['surface_label']}:** {surface_label(lang, current_op.surface)}",
        f"- **{u_labels['force_label']}:** {current_op.force_n:.2f} N",
        f"- **{u_labels['peak_force_label']}:** {current_op.peak_force_n:.2f} N",
        f"- **{u_labels['direction_label']}:** {direction_label(lang, current_op.direction)}",
        f"- **{u_labels['current_label']}:** {current_op.current_a:.2f} A",
        f"- **{u_labels['ambient_temp_label']}:** {current_op.ambient_temp_c:.2f} °C",
        f"- **{u_labels['fan_label']}:** {r_labels['yes'] if current_op.fan_on else r_labels['no']} "
        f"({u_labels['kpi_tau_th']}: {current_op.tau_th_s:.1f} s)",
        "",
        f"## {r_labels['current_op_heading']}",
        "",
        f"| {u_labels['kpi_rc']} | {u_labels['kpi_rs']} | {u_labels['kpi_rp']} | "
        f"{u_labels['kpi_uc']} | {u_labels['kpi_power']} | {u_labels['kpi_temp']} | "
        f"{u_labels['kpi_delta_t']} | {u_labels['kpi_u_limit']} | {u_labels['kpi_spot_radius']} | "
        f"{u_labels['kpi_status']} |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---|",
        (
            f"| {current_op.r_c_ohm * 1000.0:.4f} mΩ "
            f"| {current_op.r_s_ohm * 1000.0:.4f} mΩ "
            f"| {current_op.r_p_ohm * 1000.0:.4f} mΩ "
            f"| {current_op.u_c_v * 1000.0:.3f} mV "
            f"| {current_op.power_w:.4f} W "
            f"| {current_op.theta_c_c:.2f} °C "
            f"| {current_op.delta_t_k:.2f} K "
            f"| {current_op.u_limit_v * 1000.0:.2f} mV "
            f"| {current_op.spot_radius_um:.2f} µm "
            f"| {status_label(lang, current_op.thermal_status)} |"
        ),
        "",
        f"## {r_labels['measurements_heading']}",
        "",
    ]

    if not records:
        lines.append(r_labels["no_measurements"])
    else:
        df = records_to_dataframe(records, lang)
        col_names = list(df.columns)
        lines.append("| " + " | ".join(col_names) + " |")
        lines.append("| " + " | ".join("---" for _ in col_names) + " |")
        for _, row in df.iterrows():
            cells = [_format_cell(row[col]).replace("|", "\\|") for col in col_names]
            lines.append("| " + " | ".join(cells) + " |")

    if _has_hysteresis_directions(records):
        lines.extend(
            [
                "",
                f"## {r_labels['hysteresis_heading']}",
                "",
                r_labels["hysteresis_summary"],
            ]
        )
        pairs = _compute_hysteresis_pairs(records, lang)
        if pairs:
            lines.extend(
                [
                    "",
                    f"| {headers['material']} | {headers['surface']} | {headers['force_n']} | "
                    f"Rc↑ [mΩ] | Rc↓ [mΩ] | ΔRc = Rc↑ − Rc↓ [mΩ] | ΔRc / Rc↑ [%] |",
                    "|:---|:---|---:|---:|---:|---:|---:|",
                ]
            )
            for pair in pairs:
                lines.append(
                    f"| {pair['material']} | {pair['surface']} | {pair['force_n']:.2f} "
                    f"| {pair['rc_inc_mohm']:.4f} | {pair['rc_dec_mohm']:.4f} "
                    f"| {pair['diff_mohm']:.4f} | {pair['diff_pct']:.2f}% |"
                )

    lines.extend(
        [
            "",
            f"## {r_labels['notes_heading']}",
            "",
            student_notes.strip() if student_notes.strip() else "—",
            "",
            f"## {r_labels['questions_heading']}",
            "",
        ]
    )

    for q in guide.questions:
        lines.append(f"- [ ] **Q{q.number} ({q.topic}):** {q.question}")

    lines.append("")
    return "\n".join(lines)


def export_lab_report_html(
    records: list[MeasurementRecord],
    current_op: ContactOperatingPoint,
    lang: Lang,
    student_notes: str = "",
) -> str:
    """Generate a clean, standalone, printable HTML5 laboratory report."""
    r_labels = report_labels(lang)
    u_labels = ui_labels(lang)
    headers = export_headers(lang)
    guide = get_lab_guide(lang)
    mat = get_material(current_op.material_id)
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S UTC")

    esc = lambda value: html.escape(str(value), quote=True)  # noqa: E731

    status_color_map = {
        "normal": "#047857",
        "warning": "#b45309",
        "critical": "#b91c1c",
    }
    status_bg_map = {
        "normal": "#ecfdf5",
        "warning": "#fffbeb",
        "critical": "#fef2f2",
    }
    st_color = status_color_map[current_op.thermal_status]
    st_bg = status_bg_map[current_op.thermal_status]

    stand_rows = [
        (u_labels["material_label"], f"{material_label(lang, mat)} ({material_source_label(lang, mat)})"),
        (u_labels["surface_label"], surface_label(lang, current_op.surface)),
        (u_labels["force_label"], f"{current_op.force_n:.2f} N"),
        (u_labels["peak_force_label"], f"{current_op.peak_force_n:.2f} N"),
        (u_labels["direction_label"], direction_label(lang, current_op.direction)),
        (u_labels["current_label"], f"{current_op.current_a:.2f} A"),
        (u_labels["ambient_temp_label"], f"{current_op.ambient_temp_c:.2f} °C"),
        (
            u_labels["fan_label"],
            f"{r_labels['yes'] if current_op.fan_on else r_labels['no']} "
            f"({u_labels['kpi_tau_th']}: {current_op.tau_th_s:.1f} s)",
        ),
    ]
    stand_html = "\n".join(
        f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in stand_rows
    )

    op_metrics = [
        (u_labels["kpi_rc"], f"{current_op.r_c_ohm * 1000.0:.4f} mΩ"),
        (u_labels["kpi_rs"], f"{current_op.r_s_ohm * 1000.0:.4f} mΩ"),
        (u_labels["kpi_rp"], f"{current_op.r_p_ohm * 1000.0:.4f} mΩ"),
        (u_labels["kpi_uc"], f"{current_op.u_c_v * 1000.0:.3f} mV"),
        (u_labels["kpi_power"], f"{current_op.power_w:.4f} W"),
        (u_labels["kpi_temp"], f"{current_op.theta_c_c:.2f} °C"),
        (u_labels["kpi_delta_t"], f"{current_op.delta_t_k:.2f} K"),
        (u_labels["kpi_u_limit"], f"{current_op.u_limit_v * 1000.0:.2f} mV"),
        (u_labels["kpi_spot_radius"], f"{current_op.spot_radius_um:.2f} µm"),
    ]
    op_cards_html = "\n".join(
        f'<div class="metric-card"><div class="metric-label">{esc(lbl)}</div>'
        f'<div class="metric-value">{esc(val)}</div></div>'
        for lbl, val in op_metrics
    )

    if not records:
        table_html = f'<p class="muted">{esc(r_labels["no_measurements"])}</p>'
    else:
        df = records_to_dataframe(records, lang)
        th_cells = "".join(f"<th>{esc(col)}</th>" for col in df.columns)
        body_rows: list[str] = []
        for _, row in df.iterrows():
            td_cells = "".join(f"<td>{esc(_format_cell(row[col]))}</td>" for col in df.columns)
            body_rows.append(f"<tr>{td_cells}</tr>")
        table_html = (
            '<div class="table-wrap"><table>'
            f"<thead><tr>{th_cells}</tr></thead>"
            f"<tbody>{''.join(body_rows)}</tbody>"
            "</table></div>"
        )

    hysteresis_html = ""
    if _has_hysteresis_directions(records):
        pairs = _compute_hysteresis_pairs(records, lang)
        pairs_table = ""
        if pairs:
            pair_rows = "".join(
                "<tr>"
                f"<td>{esc(p['material'])}</td>"
                f"<td>{esc(p['surface'])}</td>"
                f"<td class=\"num\">{p['force_n']:.2f}</td>"
                f"<td class=\"num\">{p['rc_inc_mohm']:.4f}</td>"
                f"<td class=\"num\">{p['rc_dec_mohm']:.4f}</td>"
                f"<td class=\"num\">{p['diff_mohm']:.4f}</td>"
                f"<td class=\"num\">{p['diff_pct']:.2f}%</td>"
                "</tr>"
                for p in pairs
            )
            pairs_table = (
                '<div class="table-wrap"><table>'
                "<thead><tr>"
                f"<th>{esc(headers['material'])}</th>"
                f"<th>{esc(headers['surface'])}</th>"
                f"<th>{esc(headers['force_n'])}</th>"
                "<th>Rc↑ [mΩ]</th>"
                "<th>Rc↓ [mΩ]</th>"
                "<th>ΔRc = Rc↑ − Rc↓ [mΩ]</th>"
                "<th>ΔRc / Rc↑ [%]</th>"
                "</tr></thead>"
                f"<tbody>{pair_rows}</tbody>"
                "</table></div>"
            )
        hysteresis_html = (
            f"<section><h2>{esc(r_labels['hysteresis_heading'])}</h2>"
            f"<p>{esc(r_labels['hysteresis_summary'])}</p>"
            f"{pairs_table}</section>"
        )

    notes_text = student_notes.strip()
    notes_html = (
        f'<div class="notes-box">{esc(notes_text).replace(chr(10), "<br>")}</div>'
        if notes_text
        else '<p class="muted">—</p>'
    )

    questions_items = "\n".join(
        f'<li><input type="checkbox" disabled> <strong>Q{q.number} ({esc(q.topic)}):</strong> '
        f"{esc(q.question)}</li>"
        for q in guide.questions
    )

    return f"""<!DOCTYPE html>
<html lang="{esc(lang)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(r_labels['title'])}</title>
  <style>
    :root {{
      --ink: #0f172a;
      --muted: #475569;
      --border: #cbd5e1;
      --bg-subtle: #f8fafc;
      --accent: #1d4ed8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: var(--ink);
      background: #ffffff;
      margin: 0;
      padding: 28px 32px;
      line-height: 1.5;
      max-width: 1120px;
      margin-inline: auto;
    }}
    header {{
      border-bottom: 2px solid var(--accent);
      padding-bottom: 14px;
      margin-bottom: 24px;
    }}
    h1 {{ margin: 0 0 6px; font-size: 1.55rem; color: var(--ink); }}
    .subtitle {{ margin: 0 0 8px; color: var(--muted); font-style: italic; }}
    .meta {{ font-size: 0.88rem; color: var(--muted); }}
    h2 {{
      font-size: 1.15rem;
      color: var(--accent);
      margin: 26px 0 12px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 4px;
    }}
    section {{ margin-bottom: 20px; }}
    .status-badge {{
      display: inline-block;
      padding: 4px 12px;
      border-radius: 999px;
      font-weight: 600;
      font-size: 0.88rem;
      color: {st_color};
      background: {st_bg};
      border: 1px solid {st_color};
      margin-bottom: 12px;
    }}
    .metrics-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
      gap: 10px;
    }}
    .metric-card {{
      background: var(--bg-subtle);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
    }}
    .metric-label {{ font-size: 0.78rem; color: var(--muted); }}
    .metric-value {{ font-size: 1.05rem; font-weight: 600; margin-top: 2px; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.86rem;
      margin-top: 6px;
    }}
    th, td {{
      border: 1px solid var(--border);
      padding: 7px 9px;
      text-align: left;
    }}
    th {{ background: var(--bg-subtle); font-weight: 600; }}
    td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .kv-table th {{ width: 34%; }}
    .notes-box {{
      background: var(--bg-subtle);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
    }}
    .muted {{ color: var(--muted); font-style: italic; }}
    ul.questions {{ list-style: none; padding-left: 0; }}
    ul.questions li {{ margin-bottom: 8px; }}
    @media print {{
      body {{ padding: 12px; }}
      .metric-card, th {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>{esc(r_labels['title'])}</h1>
    <p class="subtitle">{esc(r_labels['subtitle'])}</p>
    <div class="meta"><strong>{esc(r_labels['generated_at'])}:</strong> {esc(now_iso)}</div>
  </header>

  <section>
    <h2>{esc(r_labels['stand_params_heading'])}</h2>
    <table class="kv-table">
      <tbody>{stand_html}</tbody>
    </table>
  </section>

  <section>
    <h2>{esc(r_labels['current_op_heading'])}</h2>
    <div class="status-badge">{esc(u_labels['kpi_status'])}: {esc(status_label(lang, current_op.thermal_status))}</div>
    <div class="metrics-grid">{op_cards_html}</div>
  </section>

  <section>
    <h2>{esc(r_labels['measurements_heading'])}</h2>
    {table_html}
  </section>

  {hysteresis_html}

  <section>
    <h2>{esc(r_labels['notes_heading'])}</h2>
    {notes_html}
  </section>

  <section>
    <h2>{esc(r_labels['questions_heading'])}</h2>
    <ul class="questions">{questions_items}</ul>
  </section>
</body>
</html>
"""


__all__ = [
    "MeasurementRecord",
    "export_lab_report_html",
    "export_lab_report_markdown",
    "export_records_csv",
    "record_from_operating_point",
    "records_to_dataframe",
]
