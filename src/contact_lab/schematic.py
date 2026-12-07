"""Animated, interactive classroom-grade SVG/HTML electrical contact schematic generator."""

from __future__ import annotations

import html
import math
from dataclasses import dataclass

from contact_lab.i18n import (
    Lang,
    direction_label,
    material_label,
    schematic_labels,
    status_label,
    surface_label,
)
from contact_lab.materials import SurfaceCondition, get_material
from contact_lab.physics import ContactOperatingPoint, ThermalStatus

SCHEMATIC_ACTION_IDS: tuple[str, ...] = (
    "force_inc",
    "force_dec",
    "toggle_fan",
    "current_inc",
    "current_dec",
    "cycle_material",
    "cycle_surface",
)


@dataclass(frozen=True)
class _MaterialPalette:
    body_light: str
    body_mid: str
    body_dark: str
    cap_light: str | None
    cap_dark: str | None
    sintered: bool = False


_MATERIAL_PALETTES: dict[str, _MaterialPalette] = {
    "silver": _MaterialPalette(
        body_light="#f1f5f9",
        body_mid="#cbd5e1",
        body_dark="#94a3b8",
        cap_light=None,
        cap_dark=None,
    ),
    "copper_clean": _MaterialPalette(
        body_light="#f3a678",
        body_mid="#d97742",
        body_dark="#9a451c",
        cap_light=None,
        cap_dark=None,
    ),
    "aluminum": _MaterialPalette(
        body_light="#e2e8f0",
        body_mid="#b0bec5",
        body_dark="#78909c",
        cap_light=None,
        cap_dark=None,
    ),
    "cu_w": _MaterialPalette(
        body_light="#a68a78",
        body_mid="#736058",
        body_dark="#473c37",
        cap_light=None,
        cap_dark=None,
        sintered=True,
    ),
    "copper_tinned": _MaterialPalette(
        body_light="#f3a678",
        body_mid="#d97742",
        body_dark="#9a451c",
        cap_light="#dce3ea",
        cap_dark="#94a3b8",
    ),
    "copper_silver_plated": _MaterialPalette(
        body_light="#f3a678",
        body_mid="#d97742",
        body_dark="#9a451c",
        cap_light="#f8fafc",
        cap_dark="#cbd5e1",
    ),
    "brass": _MaterialPalette(
        body_light="#f6d56b",
        body_mid="#d4a22c",
        body_dark="#8f6614",
        cap_light=None,
        cap_dark=None,
    ),
}


@dataclass(frozen=True)
class _OxideStyle:
    thickness_px: float
    opacity: float
    fill_color: str
    stroke_color: str


_OXIDE_STYLES: dict[SurfaceCondition, _OxideStyle] = {
    "clean": _OxideStyle(thickness_px=0.0, opacity=0.0, fill_color="#34d399", stroke_color="#10b981"),
    "lightly_tarnished": _OxideStyle(thickness_px=4.5, opacity=0.45, fill_color="#eab308", stroke_color="#ca8a04"),
    "oxidized": _OxideStyle(thickness_px=8.5, opacity=0.76, fill_color="#b45309", stroke_color="#78350f"),
    "severely_oxidized": _OxideStyle(thickness_px=13.0, opacity=0.93, fill_color="#451a03", stroke_color="#1c0a00"),
}


_STATUS_COLORS: dict[ThermalStatus, tuple[str, str, str]] = {
    # (accent, glow, badge_bg)
    "normal": ("#10b981", "#34d399", "#064e3b"),
    "warning": ("#f59e0b", "#fbbf24", "#78350f"),
    "critical": ("#ef4444", "#f87171", "#7f1d1d"),
}


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _format_rc(r_ohm: float) -> str:
    r_mohm = r_ohm * 1e3
    if r_mohm >= 100.0:
        return f"{r_mohm:.1f} mΩ"
    if r_mohm >= 1.0:
        return f"{r_mohm:.2f} mΩ"
    return f"{r_mohm:.3f} mΩ"


def _format_uc(u_v: float) -> str:
    if u_v >= 1.0:
        return f"{u_v:.3f} V"
    return f"{u_v * 1e3:.2f} mV"


def _format_thermo_temp(theta_c: float) -> str:
    if theta_c >= 10000.0:
        return f"{theta_c / 1000.0:.0f}k°C"
    if theta_c >= 1000.0:
        return f"{theta_c / 1000.0:.1f}k°C"
    return f"{theta_c:.1f} °C"


def _build_spring_path(x_start: float, x_end: float, y_center: float, coils: int = 8, amp: float = 15.0) -> str:
    span = max(24.0, x_end - x_start)
    lead = 8.0
    coil_span = max(8.0, span - 2.0 * lead)
    step = coil_span / (coils * 2)
    points = [f"M {x_start:.1f} {y_center:.1f}", f"L {x_start + lead:.1f} {y_center:.1f}"]
    x = x_start + lead
    for idx in range(coils * 2):
        x += step
        y = y_center - amp if idx % 2 == 0 else y_center + amp
        points.append(f"L {x:.1f} {y:.1f}")
    points.append(f"L {x_end:.1f} {y_center:.1f}")
    return " ".join(points)


def _compute_microspots(force_n: float, spot_count_ratio: float) -> list[tuple[float, float]]:
    """Return list of (y_center, half_height) for active metallic micro-spots."""
    force_norm = min(
        1.0,
        max(0.0, (math.log10(max(force_n, 1.0)) - math.log10(5.0)) / (math.log10(500.0) - math.log10(5.0))),
    )
    base_count = 3 + round(force_norm * 3.0)
    if spot_count_ratio > 1.08:
        base_count += 1
    count = max(3, min(7, base_count))

    spot_half_h = 1.6 + force_norm * 2.1 + min(0.8, (spot_count_ratio - 1.0) * 1.4)
    y_min = 144.0
    y_max = 196.0
    if count == 1:
        ys = [(y_min + y_max) / 2.0]
    else:
        ys = [y_min + i * (y_max - y_min) / (count - 1) for i in range(count)]
    return [(y, spot_half_h) for y in ys]


def render_contact_schematic_css(height_px: int = 360) -> str:
    """Return CSS rules shared by standalone HTML and interactive Streamlit v2 component."""
    if height_px <= 0:
        raise ValueError(f"height_px must be > 0, got {height_px!r}")
    return f"""
  html, body {{
    margin: 0;
    padding: 0;
    overflow: hidden;
    background: #0f172a;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
  }}
  .schematic-wrap {{
    width: 100%;
    height: {height_px}px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 12px;
    overflow: hidden;
    background: radial-gradient(circle at 46% 45%, #1e293b 0%, #0f172a 75%);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    user-select: none;
    -webkit-user-select: none;
  }}
  svg {{
    width: 100%;
    height: 100%;
    max-height: {height_px}px;
    display: block;
  }}
  .current-stream {{
    stroke-dasharray: 10 12;
  }}
  .current-stream.idle {{
    stroke-dasharray: 4 7;
    animation: none;
  }}
  @keyframes currentFlow {{
    from {{ stroke-dashoffset: 44; }}
    to {{ stroke-dashoffset: 0; }}
  }}
  .fan-rotor {{
    transform-origin: 410px 82px;
  }}
  .fan-rotor.spinning {{
    animation: fanSpin 0.95s linear infinite;
  }}
  .fan-rotor.stopped {{
    animation: none;
  }}
  @keyframes fanSpin {{
    from {{ transform: rotate(0deg); }}
    to {{ transform: rotate(360deg); }}
  }}
  .critical-pulse {{
    animation: thermalPulse 1.1s ease-in-out infinite alternate;
  }}
  @keyframes thermalPulse {{
    from {{ transform: scale(0.95); opacity: 0.72; }}
    to {{ transform: scale(1.12); opacity: 1.0; }}
  }}
  .svg-btn {{
    cursor: pointer;
    outline: none;
  }}
  .svg-btn .btn-bg {{
    transition: filter 150ms ease, stroke 150ms ease, stroke-width 150ms ease;
  }}
  @media (hover: hover) and (pointer: fine) {{
    .svg-btn:hover .btn-bg {{
      filter: brightness(1.25);
      stroke: #7dd3fc;
    }}
  }}
  .svg-btn:focus-visible .btn-bg {{
    stroke: #7dd3fc;
    stroke-width: 2;
  }}
  .svg-btn:active .btn-bg {{
    filter: brightness(0.88);
  }}
  @media (prefers-reduced-motion: reduce) {{
    .current-stream.active,
    .fan-rotor.spinning,
    .critical-pulse {{
      animation: none !important;
    }}
  }}
"""


def render_contact_schematic_svg(
    op: ContactOperatingPoint,
    lang: Lang,
) -> str:
    """Render the interactive contact cross-section SVG wrapped in `.schematic-wrap`."""
    mat = get_material(op.material_id)
    palette = _MATERIAL_PALETTES.get(op.material_id, _MATERIAL_PALETTES["copper_clean"])
    oxide = _OXIDE_STYLES[op.surface]
    accent_color, glow_color, badge_bg = _STATUS_COLORS[op.thermal_status]
    labels = schematic_labels(lang)

    # Mechanical geometry scaling with force_n
    force_clamped = min(500.0, max(5.0, op.force_n))
    force_norm = (force_clamped - 5.0) / 495.0
    spring_comp = force_norm * 30.0
    spring_x_start = 616.0
    spring_x_end = 738.0 - spring_comp
    spring_path = _build_spring_path(spring_x_start, spring_x_end, y_center=170.0)
    screw_x = spring_x_end

    force_arrow_len = 56.0 + force_norm * 86.0
    force_arrow_x2 = 588.0
    force_arrow_x1 = force_arrow_x2 + force_arrow_len

    # Micro-spots
    spots = _compute_microspots(op.force_n, op.spot_count_ratio)

    # Current animation parameters
    current_active = op.current_a > 0.0
    if current_active:
        i_eff = min(500.0, max(0.5, op.current_a))
        i_norm = min(1.0, math.log10(1.0 + i_eff) / math.log10(51.0))
        flow_duration_s = max(0.28, 2.2 - 1.72 * min(1.3, i_norm))
        stream_opacity = 0.45 + 0.50 * min(1.0, i_norm)
        stream_width = 1.6 + 1.8 * min(1.0, i_norm)
        pulse_class = "current-stream active"
    else:
        flow_duration_s = 0.0
        stream_opacity = 0.22
        stream_width = 1.4
        pulse_class = "current-stream idle"

    # Constriction streamlines routing through active micro-spots (up to 5 representative lines)
    spot_indices = [0, len(spots) // 4, len(spots) // 2, (3 * len(spots)) // 4, len(spots) - 1]
    streamline_paths: list[str] = []
    y_bulk_positions = (138.0, 154.0, 170.0, 186.0, 202.0)
    for y_bulk, s_idx in zip(y_bulk_positions, spot_indices):
        y_spot = spots[s_idx][0]
        d = (
            f"M 86 {y_bulk:.1f} "
            f"C 245 {y_bulk:.1f}, 345 {y_spot:.1f}, 410 {y_spot:.1f} "
            f"C 475 {y_spot:.1f}, 525 {y_bulk:.1f}, 582 {y_bulk:.1f}"
        )
        streamline_paths.append(d)

    # Thermal halo & thermometer scaling
    dt_norm = min(1.0, max(0.0, op.delta_t_k / 45.0))
    halo_radius = 34.0 + dt_norm * 36.0
    halo_opacity = 0.14 + dt_norm * 0.56
    if op.thermal_status == "critical":
        halo_opacity = max(0.62, halo_opacity)
    halo_class = "thermal-halo critical-pulse" if op.thermal_status == "critical" else "thermal-halo"

    # Thermometer bar range: 0°C .. max(140°C, theta_ad_c + 25°C)
    temp_scale_max = max(140.0, op.theta_ad_c + 25.0)
    temp_fill_norm = min(1.0, max(0.03, op.theta_c_c / temp_scale_max))
    thermo_top = 82.0
    thermo_bottom = 228.0
    thermo_span = thermo_bottom - thermo_top
    thermo_fill_h = thermo_span * temp_fill_norm
    thermo_fill_y = thermo_bottom - thermo_fill_h
    ad_norm = min(1.0, max(0.0, op.theta_ad_c / temp_scale_max))
    ad_marker_y = thermo_bottom - thermo_span * ad_norm

    # Fan styling
    fan_rotor_class = "fan-rotor spinning" if op.fan_on else "fan-rotor stopped"
    fan_badge_text = labels["fan_on"] if op.fan_on else labels["fan_off"]
    fan_badge_fill = "#065f46" if op.fan_on else "#334155"
    fan_badge_stroke = "#34d399" if op.fan_on else "#64748b"
    fan_dot_fill = "#34d399" if op.fan_on else "#94a3b8"
    airflow_opacity = "0.75" if op.fan_on else "0.12"

    # Force button active vs standby styling
    inc_active = op.direction == "increasing"
    dec_active = op.direction == "decreasing"
    inc_fill = "#0c4a6e" if inc_active else "#111c33"
    inc_stroke = "#38bdf8" if inc_active else "#334155"
    inc_stroke_w = "1.6" if inc_active else "1.1"
    inc_text_fill = "#e0f2fe" if inc_active else "#94a3b8"

    dec_fill = "#134e4a" if dec_active else "#111c33"
    dec_stroke = "#2dd4bf" if dec_active else "#334155"
    dec_stroke_w = "1.6" if dec_active else "1.1"
    dec_text_fill = "#ccfbf1" if dec_active else "#94a3b8"

    # Localized escaped strings
    mat_txt = _esc(material_label(lang, mat))
    surf_txt = _esc(surface_label(lang, op.surface))
    status_txt = _esc(status_label(lang, op.thermal_status))
    asc_badge = _esc(labels["asc_badge"])
    desc_badge = _esc(labels["desc_badge"])
    dir_title = _esc(direction_label(lang, op.direction))
    fixed_txt = _esc(labels["fixed_contact"])
    moving_txt = _esc(labels["moving_contact"])
    lines_txt = _esc(labels["current_lines"])
    interface_txt = _esc(labels["clean_interface"] if op.surface == "clean" else labels["oxide_film"])
    fan_txt = _esc(fan_badge_text)

    tip_force_inc = _esc(labels["tip_force_inc"])
    tip_force_dec = _esc(labels["tip_force_dec"])
    tip_toggle_fan = _esc(labels["tip_toggle_fan"])
    tip_cycle_material = _esc(labels["tip_cycle_material"])
    tip_cycle_surface = _esc(labels["tip_cycle_surface"])
    tip_current_inc = _esc(labels["tip_current_inc"])
    tip_current_dec = _esc(labels["tip_current_dec"])

    force_val_txt = _esc(f"{op.force_n:.1f} N")
    current_val_txt = _esc(f"{op.current_a:.1f} A")
    rc_val_txt = _esc(_format_rc(op.r_c_ohm))
    uc_val_txt = _esc(_format_uc(op.u_c_v))
    temp_val_txt = _esc(f"{op.theta_c_c:.1f} °C")
    thermo_temp_txt = _esc(_format_thermo_temp(op.theta_c_c))

    force_hdr = _esc(labels["force_label"])
    current_hdr = _esc(labels["current_label"])
    rc_hdr = _esc(labels["resistance_label"])
    uc_hdr = _esc(labels["voltage_label"])
    temp_hdr = _esc(labels["temp_label"])

    # Plating caps for Cu-Sn and Cu-Ag
    cap_svg = ""
    if palette.cap_light and palette.cap_dark:
        cap_svg = (
            '<rect x="394" y="138" width="10" height="64" rx="2" fill="url(#capGrad)" />'
            '<rect x="416" y="138" width="10" height="64" rx="2" fill="url(#capGrad)" />'
        )
        cap_defs = (
            '<linearGradient id="capGrad" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{palette.cap_light}"/>'
            f'<stop offset="100%" stop-color="{palette.cap_dark}"/>'
            "</linearGradient>"
        )
    else:
        cap_defs = ""

    # Sintered grain overlay for Cu-W
    sinter_svg = ""
    if palette.sintered:
        sinter_svg = (
            '<rect x="122" y="130" width="278" height="80" fill="url(#sinterPattern)" opacity="0.45" />'
            '<rect x="420" y="130" width="164" height="80" fill="url(#sinterPattern)" opacity="0.45" />'
        )

    # Oxide layer at x=410
    if oxide.thickness_px > 0.0:
        ox_x = 410.0 - oxide.thickness_px / 2.0
        oxide_svg = (
            f'<rect x="{ox_x:.1f}" y="138" width="{oxide.thickness_px:.1f}" height="64" rx="1.5" '
            f'fill="{oxide.fill_color}" fill-opacity="{oxide.opacity:.2f}" '
            f'stroke="{oxide.stroke_color}" stroke-width="1" />'
        )
        interface_badge_fill = "#78350f" if op.surface in ("lightly_tarnished", "oxidized") else "#450a0a"
        interface_badge_stroke = oxide.fill_color
    else:
        oxide_svg = (
            '<line x1="410" y1="138" x2="410" y2="202" stroke="#34d399" '
            'stroke-width="1.4" stroke-opacity="0.7" />'
        )
        interface_badge_fill = "#064e3b"
        interface_badge_stroke = "#34d399"

    # Micro-spot bridges drawn over oxide interface so real metallic conduction spots remain visible
    spots_svg_parts = []
    for y_spot, half_h in spots:
        y_top = y_spot - half_h
        h_box = half_h * 2.0
        spots_svg_parts.append(
            f'<rect x="403" y="{y_top:.1f}" width="14" height="{h_box:.1f}" rx="1.5" '
            f'fill="#fde68a" fill-opacity="0.92" stroke="#f59e0b" stroke-width="0.6" />'
        )
    spots_svg = "\n        ".join(spots_svg_parts)

    # Streamline paths with inline animation speed so both standalone HTML and v2 component animate dynamically
    stream_svg_parts = []
    for idx, d in enumerate(streamline_paths):
        delay = f"-{idx * 0.14:.2f}s" if current_active else "0s"
        anim_style = (
            f"animation: currentFlow {flow_duration_s:.3f}s linear infinite; animation-delay: {delay};"
            if current_active
            else "animation: none;"
        )
        stream_svg_parts.append(
            f'<path d="{d}" fill="none" stroke="#0ea5e9" stroke-opacity="{stream_opacity * 0.38:.2f}" '
            f'stroke-width="{stream_width + 1.4:.1f}" stroke-linecap="round" />'
        )
        stream_svg_parts.append(
            f'<path d="{d}" class="{pulse_class}" fill="none" stroke="#7dd3fc" '
            f'stroke-opacity="{stream_opacity:.2f}" stroke-width="{stream_width:.1f}" '
            f'stroke-linecap="round" style="{anim_style}" />'
        )
    streamlines_svg = "\n        ".join(stream_svg_parts)

    # Screw knurl lines
    knurl_lines = "\n        ".join(
        f'<line x1="{screw_x + 56 + k * 6:.1f}" y1="150" x2="{screw_x + 56 + k * 6:.1f}" y2="190" '
        f'stroke="#475569" stroke-width="1.2" />'
        for k in range(6)
    )

    return f"""<div class="schematic-wrap">
  <svg viewBox="0 0 920 360" preserveAspectRatio="xMidYMid meet" role="img"
       aria-label="{mat_txt} — {surf_txt}"
       data-material="{_esc(op.material_id)}"
       data-surface="{_esc(op.surface)}"
       data-direction="{_esc(op.direction)}"
       data-fan="{str(op.fan_on).lower()}"
       data-status="{_esc(op.thermal_status)}">
    <defs>
      <linearGradient id="electrodeGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="{palette.body_light}" />
        <stop offset="52%" stop-color="{palette.body_mid}" />
        <stop offset="100%" stop-color="{palette.body_dark}" />
      </linearGradient>
      {cap_defs}
      <linearGradient id="steelGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#cbd5e1" />
        <stop offset="50%" stop-color="#94a3b8" />
        <stop offset="100%" stop-color="#475569" />
      </linearGradient>
      <radialGradient id="thermalHalo" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="{glow_color}" stop-opacity="{halo_opacity:.2f}" />
        <stop offset="55%" stop-color="{accent_color}" stop-opacity="{halo_opacity * 0.45:.2f}" />
        <stop offset="100%" stop-color="{accent_color}" stop-opacity="0" />
      </radialGradient>
      <pattern id="sinterPattern" width="8" height="8" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r="1.1" fill="#e2e8f0" fill-opacity="0.35" />
        <circle cx="6" cy="6" r="1.2" fill="#1e293b" fill-opacity="0.45" />
      </pattern>
      <marker id="forceHead" markerWidth="10" markerHeight="10" refX="7" refY="5" orient="auto">
        <path d="M 0 1 L 8 5 L 0 9 z" fill="#38bdf8" />
      </marker>
      <marker id="currentHead" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto">
        <path d="M 0 1 L 7 4 L 0 7 z" fill="#38bdf8" />
      </marker>
    </defs>

    <!-- Subtle laboratory grid background -->
    <rect x="0" y="0" width="920" height="360" fill="none" />
    <rect x="14" y="48" width="892" height="224" rx="12" fill="#0b1222" fill-opacity="0.72"
          stroke="#1e293b" stroke-width="1.2" />

    <!-- Top HUD Bar -->
    <g id="hud-top">
      <rect x="14" y="8" width="892" height="34" rx="8" fill="#111c33" stroke="#24344d" stroke-width="1" />

      <!-- Clickable Material pill -->
      <g id="btn-material" class="svg-btn" data-action="cycle_material" role="button" tabindex="0"
         aria-label="{tip_cycle_material}">
        <title>{tip_cycle_material}</title>
        <rect class="btn-bg" x="20" y="13" width="236" height="24" rx="12"
              fill="#172542" stroke="#334155" stroke-width="1" />
        <text x="32" y="29" fill="#f8fafc" font-size="11.5" font-weight="700">{mat_txt}</text>
        <text x="245" y="29" text-anchor="end" fill="#7dd3fc" font-size="10.5" font-weight="700">▾</text>
      </g>

      <!-- Clickable Surface pill -->
      <g id="btn-surface" class="svg-btn" data-action="cycle_surface" role="button" tabindex="0"
         aria-label="{tip_cycle_surface}">
        <title>{tip_cycle_surface}</title>
        <rect class="btn-bg" x="264" y="13" width="272" height="24" rx="12"
              fill="#172542" stroke="#334155" stroke-width="1" />
        <text x="276" y="29" fill="#cbd5e1" font-size="11.2" font-weight="600">{surf_txt}</text>
        <text x="525" y="29" text-anchor="end" fill="#7dd3fc" font-size="10.5" font-weight="700">▾</text>
      </g>

      <!-- Clickable Fan status pill -->
      <g id="btn-fan-pill" class="svg-btn" data-action="toggle_fan" role="button" tabindex="0"
         aria-label="{tip_toggle_fan}">
        <title>{tip_toggle_fan}</title>
        <rect class="btn-bg" x="544" y="13" width="154" height="24" rx="12"
              fill="{fan_badge_fill}" stroke="{fan_badge_stroke}" stroke-width="1.2" />
        <circle cx="558" cy="25" r="3.8" fill="{fan_dot_fill}" />
        <text x="627" y="29" text-anchor="middle" fill="#f8fafc" font-size="11.2" font-weight="700">{fan_txt}</text>
      </g>

      <!-- Thermal status pill (read-only indicator) -->
      <g id="thermal-status-pill">
        <rect x="706" y="13" width="192" height="24" rx="12" fill="{badge_bg}" stroke="{accent_color}" stroke-width="1.2" />
        <circle cx="720" cy="25" r="4.5" fill="{glow_color}" />
        <text x="807" y="29" text-anchor="middle" fill="#f8fafc" font-size="11.2" font-weight="700">{status_txt}</text>
      </g>
    </g>

    <!-- Interactive Cooling Fan Assembly (above contact zone) -->
    <g id="cooling-fan" class="svg-btn" data-action="toggle_fan" role="button" tabindex="0"
       aria-label="{tip_toggle_fan}">
      <title>{tip_toggle_fan}</title>
      <circle class="btn-bg" cx="410" cy="82" r="23" fill="#1e293b" stroke="{fan_badge_stroke}" stroke-width="1.6" />
      <g class="{fan_rotor_class}">
        <path d="M 410 82 C 403 68, 417 62, 414 78 Z" fill="#cbd5e1" />
        <path d="M 410 82 C 424 75, 430 89, 414 86 Z" fill="#cbd5e1" />
        <path d="M 410 82 C 417 96, 403 102, 406 86 Z" fill="#cbd5e1" />
        <path d="M 410 82 C 396 89, 390 75, 406 78 Z" fill="#cbd5e1" />
      </g>
      <circle cx="410" cy="82" r="4.5" fill="#38bdf8" stroke="#0f172a" stroke-width="1.2" />
      <!-- Airflow lines down to contact -->
      <g opacity="{airflow_opacity}" stroke="#38bdf8" stroke-width="1.4" stroke-dasharray="3 3">
        <line x1="395" y1="108" x2="395" y2="128" />
        <line x1="410" y1="108" x2="410" y2="128" />
        <line x1="425" y1="108" x2="425" y2="128" />
      </g>
    </g>

    <!-- Dynamic Force Arrow & Interactive Direction/Step Buttons -->
    <g id="force-indicator">
      <g id="btn-force-dec" class="svg-btn" data-action="force_dec" data-active="{str(dec_active).lower()}"
         role="button" tabindex="0" aria-label="{tip_force_dec}">
        <title>{tip_force_dec}</title>
        <rect class="btn-bg" x="480" y="56" width="154" height="25" rx="7"
              fill="{dec_fill}" stroke="{dec_stroke}" stroke-width="{dec_stroke_w}" />
        <text x="557" y="72.5" text-anchor="middle" fill="{dec_text_fill}" font-size="11.3" font-weight="700">{desc_badge}</text>
      </g>

      <g id="btn-force-inc" class="svg-btn" data-action="force_inc" data-active="{str(inc_active).lower()}"
         role="button" tabindex="0" aria-label="{tip_force_inc}">
        <title>{tip_force_inc}</title>
        <rect class="btn-bg" x="642" y="56" width="154" height="25" rx="7"
              fill="{inc_fill}" stroke="{inc_stroke}" stroke-width="{inc_stroke_w}" />
        <text x="719" y="72.5" text-anchor="middle" fill="{inc_text_fill}" font-size="11.3" font-weight="700">{asc_badge}</text>
      </g>

      <line x1="{force_arrow_x1:.1f}" y1="96" x2="{force_arrow_x2:.1f}" y2="96"
            stroke="#38bdf8" stroke-width="{2.5 + force_norm * 2.5:.1f}"
            marker-end="url(#forceHead)">
        <title>{dir_title}</title>
      </line>
      <text x="{(force_arrow_x1 + force_arrow_x2) / 2.0:.1f}" y="117" text-anchor="middle"
            fill="#e0f2fe" font-size="11.5" font-weight="700">Fc = {force_val_txt}</text>
    </g>

    <!-- Thermal Halo centered at contact spot -->
    <g id="thermal-halo-group" style="transform-origin: 410px 170px;" class="{halo_class}">
      <circle cx="410" cy="170" r="{halo_radius:.1f}" fill="url(#thermalHalo)" />
    </g>

    <!-- Left Busbar & Current Inflow -->
    <g id="left-busbar">
      <rect x="26" y="138" width="60" height="64" rx="5" fill="#1e293b" stroke="#475569" stroke-width="1.4" />
      <line x1="34" y1="170" x2="78" y2="170" stroke="#38bdf8" stroke-width="2.4"
            marker-end="url(#currentHead)" opacity="{1.0 if current_active else 0.35:.2f}" />
      <text x="56" y="157" text-anchor="middle" fill="#bae6fd" font-size="11" font-weight="700">{current_val_txt}</text>
    </g>

    <!-- Fixed Electrode (Left) -->
    <g id="fixed-electrode">
      <path d="M 86 128 L 355 128 L 404 138 L 404 202 L 355 212 L 86 212 Z"
            fill="url(#electrodeGrad)" stroke="#1e293b" stroke-width="1.5" />
    </g>

    <!-- Moving Electrode (Right) -->
    <g id="moving-electrode">
      <path d="M 416 138 L 465 128 L 586 128 L 586 212 L 465 212 L 416 202 Z"
            fill="url(#electrodeGrad)" stroke="#1e293b" stroke-width="1.5" />
    </g>

    {cap_svg}
    {sinter_svg}

    <!-- Surface Oxide Layer & Metallic Micro-Spots -->
    <g id="contact-interface">
      {oxide_svg}
      {spots_svg}
    </g>

    <!-- Current Constriction Streamlines -->
    <g id="current-streamlines">
      {streamlines_svg}
    </g>

    <!-- Mechanical Assembly: Force Transducer + Compression Spring + Micrometric Screw -->
    <g id="mechanical-drive">
      <!-- Force Transducer 0-500N -->
      <rect x="586" y="146" width="30" height="48" rx="4" fill="#1e293b" stroke="#64748b" stroke-width="1.5" />
      <text x="601" y="174" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-weight="700"
            transform="rotate(-90 601 170)">0–500N</text>

      <!-- Helical Spring -->
      <path d="{spring_path}" fill="none" stroke="#e2e8f0" stroke-width="2.8"
            stroke-linejoin="round" stroke-linecap="round" />

      <!-- Micrometric Screw & Knurled Knob -->
      <rect x="{screw_x:.1f}" y="158" width="12" height="24" rx="2" fill="url(#steelGrad)" stroke="#334155" />
      <rect x="{screw_x + 12:.1f}" y="164" width="36" height="12" fill="url(#steelGrad)" stroke="#334155" />
      <rect x="{screw_x + 48:.1f}" y="146" width="46" height="48" rx="5" fill="url(#steelGrad)" stroke="#334155" stroke-width="1.4" />
      {knurl_lines}
    </g>

    <!-- Electrode & Interface Captions -->
    <g id="stage-captions">
      <text x="235" y="234" text-anchor="middle" fill="#cbd5e1" font-size="11.5" font-weight="600">{fixed_txt}</text>
      <text x="505" y="234" text-anchor="middle" fill="#cbd5e1" font-size="11.5" font-weight="600">{moving_txt}</text>
      <text x="200" y="255" text-anchor="middle" fill="#38bdf8" font-size="10.8" font-weight="500">── {lines_txt}</text>

      <g id="btn-interface" class="svg-btn" data-action="cycle_surface" role="button" tabindex="0"
         aria-label="{tip_cycle_surface}">
        <title>{tip_cycle_surface}</title>
        <rect class="btn-bg" x="322" y="241" width="176" height="22" rx="6"
              fill="{interface_badge_fill}" stroke="{interface_badge_stroke}" stroke-width="1.1" />
        <text x="410" y="255.5" text-anchor="middle" fill="#f8fafc" font-size="10.3" font-weight="600">{interface_txt}</text>
      </g>
    </g>

    <!-- Vertical Thermometer Gauge -->
    <g id="thermometer-gauge">
      <rect x="850" y="58" width="46" height="202" rx="10" fill="#111c33" stroke="#24344d" stroke-width="1" />
      <text x="873" y="74" text-anchor="middle" fill="#cbd5e1" font-size="10.5" font-weight="700">°C</text>
      <!-- Glass tube -->
      <rect x="867" y="82" width="12" height="146" rx="6" fill="#0f172a" stroke="#475569" stroke-width="1.2" />
      <!-- Mercury / thermal bar -->
      <rect x="869" y="{thermo_fill_y:.1f}" width="8" height="{thermo_fill_h:.1f}" rx="4" fill="{accent_color}" />
      <!-- Bulb -->
      <circle cx="873" cy="238" r="10.5" fill="{accent_color}" stroke="#475569" stroke-width="1.2" />
      <!-- Admissible temperature limit tick -->
      <line x1="858" y1="{ad_marker_y:.1f}" x2="888" y2="{ad_marker_y:.1f}"
            stroke="#f87171" stroke-width="1.6" stroke-dasharray="3 2" />
      <text x="873" y="256" text-anchor="middle" fill="#f8fafc" font-size="10" font-weight="700">{thermo_temp_txt}</text>
    </g>

    <!-- Bottom Live Telemetry Strip -->
    <g id="telemetry-strip">
      <!-- Force Fc card with − / + step buttons -->
      <rect x="14" y="282" width="170" height="66" rx="8" fill="#111c33" stroke="#24344d" stroke-width="1" />
      <text x="26" y="303" fill="#94a3b8" font-size="11" font-weight="600">{force_hdr}</text>
      <text x="26" y="332" fill="#38bdf8" font-size="17" font-weight="700">{force_val_txt}</text>
      <g id="btn-card-force-dec" class="svg-btn" data-action="force_dec" role="button" tabindex="0"
         aria-label="{tip_force_dec}">
        <title>{tip_force_dec}</title>
        <rect class="btn-bg" x="130" y="290" width="22" height="22" rx="5" fill="#172542" stroke="#38bdf8" stroke-width="1" />
        <text x="141" y="305.5" text-anchor="middle" fill="#e0f2fe" font-size="14" font-weight="700">−</text>
      </g>
      <g id="btn-card-force-inc" class="svg-btn" data-action="force_inc" role="button" tabindex="0"
         aria-label="{tip_force_inc}">
        <title>{tip_force_inc}</title>
        <rect class="btn-bg" x="156" y="290" width="22" height="22" rx="5" fill="#172542" stroke="#38bdf8" stroke-width="1" />
        <text x="167" y="305.5" text-anchor="middle" fill="#e0f2fe" font-size="14" font-weight="700">+</text>
      </g>

      <!-- Current I card with − / + step buttons -->
      <rect x="194" y="282" width="170" height="66" rx="8" fill="#111c33" stroke="#24344d" stroke-width="1" />
      <text x="206" y="303" fill="#94a3b8" font-size="11" font-weight="600">{current_hdr}</text>
      <text x="206" y="332" fill="#7dd3fc" font-size="17" font-weight="700">{current_val_txt}</text>
      <g id="btn-card-current-dec" class="svg-btn" data-action="current_dec" role="button" tabindex="0"
         aria-label="{tip_current_dec}">
        <title>{tip_current_dec}</title>
        <rect class="btn-bg" x="310" y="290" width="22" height="22" rx="5" fill="#172542" stroke="#7dd3fc" stroke-width="1" />
        <text x="321" y="305.5" text-anchor="middle" fill="#e0f2fe" font-size="14" font-weight="700">−</text>
      </g>
      <g id="btn-card-current-inc" class="svg-btn" data-action="current_inc" role="button" tabindex="0"
         aria-label="{tip_current_inc}">
        <title>{tip_current_inc}</title>
        <rect class="btn-bg" x="336" y="290" width="22" height="22" rx="5" fill="#172542" stroke="#7dd3fc" stroke-width="1" />
        <text x="347" y="305.5" text-anchor="middle" fill="#e0f2fe" font-size="14" font-weight="700">+</text>
      </g>

      <!-- Derived telemetry cards -->
      <rect x="374" y="282" width="170" height="66" rx="8" fill="#111c33" stroke="#24344d" stroke-width="1" />
      <text x="386" y="303" fill="#94a3b8" font-size="11" font-weight="600">{rc_hdr}</text>
      <text x="386" y="332" fill="#fbbf24" font-size="17" font-weight="700">{rc_val_txt}</text>

      <rect x="554" y="282" width="170" height="66" rx="8" fill="#111c33" stroke="#24344d" stroke-width="1" />
      <text x="566" y="303" fill="#94a3b8" font-size="11" font-weight="600">{uc_hdr}</text>
      <text x="566" y="332" fill="#c084fc" font-size="17" font-weight="700">{uc_val_txt}</text>

      <rect x="734" y="282" width="172" height="66" rx="8" fill="#111c33" stroke="{accent_color}" stroke-width="1.2" />
      <text x="746" y="303" fill="#94a3b8" font-size="11" font-weight="600">{temp_hdr}</text>
      <text x="746" y="332" fill="{glow_color}" font-size="17" font-weight="700">{temp_val_txt}</text>
    </g>
  </svg>
</div>"""


def render_contact_schematic_html(
    op: ContactOperatingPoint,
    lang: Lang,
    height_px: int = 360,
) -> str:
    """Render a self-contained animated HTML/SVG contact cross-section schematic."""
    css = render_contact_schematic_css(height_px=height_px)
    svg_markup = render_contact_schematic_svg(op, lang)
    return f"""<!DOCTYPE html>
<html lang="{_esc(lang)}">
<head>
<meta charset="utf-8" />
<style>{css}</style>
</head>
<body>
{svg_markup}
</body>
</html>"""


__all__ = [
    "SCHEMATIC_ACTION_IDS",
    "render_contact_schematic_css",
    "render_contact_schematic_html",
    "render_contact_schematic_svg",
]
