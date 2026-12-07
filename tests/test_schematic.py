"""Tests for the animated SVG/HTML electrical contact schematic."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import pytest

from contact_lab.i18n import schematic_labels, status_label
from contact_lab.materials import MATERIALS
from contact_lab.physics import evaluate_operating_point
from contact_lab.schematic import (
    SCHEMATIC_ACTION_IDS,
    render_contact_schematic_css,
    render_contact_schematic_html,
    render_contact_schematic_svg,
)


def _extract_svg_element(html_doc: str) -> ET.Element:
    match = re.search(r"<svg\b.*</svg>", html_doc, flags=re.DOTALL)
    assert match is not None, "Expected <svg> element inside rendered HTML"
    return ET.fromstring(match.group(0))


def test_schematic_html_structure_and_responsive_svg() -> None:
    op = evaluate_operating_point("copper_clean", force_n=50.0, current_a=25.0)
    html_doc = render_contact_schematic_html(op, lang="ro", height_px=360)

    assert "<!DOCTYPE html>" in html_doc
    assert "html, body" in html_doc
    assert "overflow: hidden;" in html_doc
    assert "max-height: 360px" in html_doc
    assert 'viewBox="0 0 920 360"' in html_doc

    svg = _extract_svg_element(html_doc)
    assert svg.attrib["data-material"] == "copper_clean"
    assert svg.attrib["data-surface"] == "clean"
    assert svg.attrib["data-direction"] == "increasing"
    assert svg.attrib["data-fan"] == "true"
    assert svg.attrib["data-status"] == "normal"


def test_schematic_custom_height_and_invalid_height() -> None:
    op = evaluate_operating_point("silver", force_n=100.0, current_a=20.0)
    html_420 = render_contact_schematic_html(op, lang="en", height_px=420)
    assert "max-height: 420px" in html_420
    assert "height: 420px" in html_420

    with pytest.raises(ValueError):
        render_contact_schematic_html(op, lang="en", height_px=0)


def test_schematic_responds_to_force_and_direction() -> None:
    op_low = evaluate_operating_point("copper_clean", force_n=10.0, current_a=25.0, direction="increasing")
    op_high = evaluate_operating_point("copper_clean", force_n=450.0, current_a=25.0, direction="increasing")
    op_desc = evaluate_operating_point(
        "copper_clean",
        force_n=50.0,
        current_a=25.0,
        direction="decreasing",
        peak_force_n=500.0,
    )

    html_low = render_contact_schematic_html(op_low, lang="en")
    html_high = render_contact_schematic_html(op_high, lang="en")
    html_desc = render_contact_schematic_html(op_desc, lang="en")

    assert "Fc = 10.0 N" in html_low
    assert "Fc = 450.0 N" in html_high
    assert html_low != html_high

    # Higher force yields more micro-spots than 10 N
    assert html_high.count('fill="#fde68a"') > html_low.count('fill="#fde68a"')

    labels_en = schematic_labels("en")
    assert labels_en["asc_badge"] in html_high
    assert labels_en["desc_badge"] in html_desc
    assert 'data-direction="decreasing"' in html_desc


def test_schematic_responds_to_current_zero_vs_active() -> None:
    op_idle = evaluate_operating_point("copper_clean", force_n=50.0, current_a=0.0)
    op_active = evaluate_operating_point("copper_clean", force_n=50.0, current_a=45.0)

    html_idle = render_contact_schematic_html(op_idle, lang="en")
    html_active = render_contact_schematic_html(op_active, lang="en")

    assert 'class="current-stream idle"' in html_idle
    assert 'class="current-stream active"' in html_active
    assert "animation: currentFlow" in html_active
    assert "0.0 A" in html_idle
    assert "45.0 A" in html_active


def test_schematic_responds_to_surface_conditions() -> None:
    op_clean = evaluate_operating_point("copper_clean", force_n=50.0, current_a=20.0, surface="clean")
    op_tarn = evaluate_operating_point("copper_clean", force_n=50.0, current_a=20.0, surface="lightly_tarnished")
    op_ox = evaluate_operating_point("copper_clean", force_n=50.0, current_a=20.0, surface="oxidized")
    op_sev = evaluate_operating_point("copper_clean", force_n=50.0, current_a=20.0, surface="severely_oxidized")

    html_clean = render_contact_schematic_html(op_clean, lang="ro")
    html_tarn = render_contact_schematic_html(op_tarn, lang="ro")
    html_ox = render_contact_schematic_html(op_ox, lang="ro")
    html_sev = render_contact_schematic_html(op_sev, lang="ro")

    labels_ro = schematic_labels("ro")
    assert labels_ro["clean_interface"] in html_clean
    assert labels_ro["oxide_film"] in html_ox
    assert labels_ro["oxide_film"] in html_sev

    assert 'width="4.5"' in html_tarn
    assert 'width="8.5"' in html_ox
    assert 'width="13.0"' in html_sev
    assert len({html_clean, html_tarn, html_ox, html_sev}) == 4


def test_schematic_responds_to_fan_and_thermal_status() -> None:
    op_normal_fan = evaluate_operating_point("copper_clean", force_n=100.0, current_a=20.0, fan_on=True)
    op_normal_nofan = evaluate_operating_point("copper_clean", force_n=100.0, current_a=20.0, fan_on=False)
    op_warning = evaluate_operating_point("copper_clean", force_n=50.0, current_a=50.0, surface="oxidized")
    op_critical = evaluate_operating_point("aluminum", force_n=15.0, current_a=50.0, surface="severely_oxidized")

    assert op_normal_fan.thermal_status == "normal"
    assert op_warning.thermal_status == "warning"
    assert op_critical.thermal_status == "critical"

    html_fan_on = render_contact_schematic_html(op_normal_fan, lang="en")
    html_fan_off = render_contact_schematic_html(op_normal_nofan, lang="en")
    html_warn = render_contact_schematic_html(op_warning, lang="en")
    html_crit = render_contact_schematic_html(op_critical, lang="en")

    assert 'class="fan-rotor spinning"' in html_fan_on
    assert 'class="fan-rotor stopped"' in html_fan_off
    assert schematic_labels("en")["fan_on"] in html_fan_on
    assert schematic_labels("en")["fan_off"] in html_fan_off

    assert 'data-status="normal"' in html_fan_on
    assert 'data-status="warning"' in html_warn
    assert 'data-status="critical"' in html_crit
    assert "critical-pulse" in html_crit
    assert status_label("en", "warning") in html_warn
    assert status_label("en", "critical") in html_crit


def test_schematic_renders_all_seven_materials_and_both_languages() -> None:
    rendered_en: set[str] = set()
    for mat_id in MATERIALS:
        op = evaluate_operating_point(mat_id, force_n=50.0, current_a=25.0)
        html_ro = render_contact_schematic_html(op, lang="ro")
        html_en = render_contact_schematic_html(op, lang="en")

        _extract_svg_element(html_ro)
        _extract_svg_element(html_en)
        assert MATERIALS[mat_id].name_ro in html_ro
        assert MATERIALS[mat_id].name_en in html_en
        assert html_ro != html_en
        rendered_en.add(html_en)

    assert len(rendered_en) == 7


@pytest.mark.parametrize("lang", ["ro", "en"])
def test_schematic_exposes_interactive_action_targets_and_active_direction(lang: str) -> None:
    op_inc = evaluate_operating_point("copper_clean", force_n=50.0, current_a=25.0, direction="increasing")
    op_dec = evaluate_operating_point(
        "copper_clean", force_n=50.0, current_a=25.0, direction="decreasing", peak_force_n=200.0
    )

    svg_markup_inc = render_contact_schematic_svg(op_inc, lang=lang)  # type: ignore[arg-type]
    svg_markup_dec = render_contact_schematic_svg(op_dec, lang=lang)  # type: ignore[arg-type]

    svg_inc = _extract_svg_element(svg_markup_inc)
    svg_dec = _extract_svg_element(svg_markup_dec)

    action_nodes = [el for el in svg_inc.iter() if "data-action" in el.attrib]
    found_actions = {el.attrib["data-action"] for el in action_nodes}
    assert set(SCHEMATIC_ACTION_IDS) == found_actions

    for node in action_nodes:
        assert node.attrib.get("role") == "button"
        assert node.attrib.get("tabindex") == "0"
        assert node.attrib.get("aria-label", "").strip() != ""
        title_el = node.find("title")
        assert title_el is not None and (title_el.text or "").strip() != ""

    # Verify active force button indicator flips cleanly with direction
    inc_btn_on_inc = next(el for el in svg_inc.iter() if el.attrib.get("id") == "btn-force-inc")
    dec_btn_on_inc = next(el for el in svg_inc.iter() if el.attrib.get("id") == "btn-force-dec")
    assert inc_btn_on_inc.attrib.get("data-active") == "true"
    assert dec_btn_on_inc.attrib.get("data-active") == "false"

    inc_btn_on_dec = next(el for el in svg_dec.iter() if el.attrib.get("id") == "btn-force-inc")
    dec_btn_on_dec = next(el for el in svg_dec.iter() if el.attrib.get("id") == "btn-force-dec")
    assert inc_btn_on_dec.attrib.get("data-active") == "false"
    assert dec_btn_on_dec.attrib.get("data-active") == "true"

    css = render_contact_schematic_css(360)
    assert ".svg-btn" in css
    assert "cursor: pointer" in css


def test_schematic_thermometer_compacts_extreme_temperatures_while_preserving_telemetry() -> None:
    op_extreme = evaluate_operating_point("cu_w", force_n=5.0, current_a=500.0, surface="severely_oxidized")
    assert op_extreme.theta_c_c >= 10000.0
    svg = _extract_svg_element(render_contact_schematic_svg(op_extreme, lang="ro"))
    gauge = next(el for el in svg.iter() if el.attrib.get("id") == "thermometer-gauge")
    gauge_texts = [t.text or "" for t in gauge.findall("text")]
    assert any("k°C" in txt for txt in gauge_texts)
    # Full precision remains in the wide bottom Temp. θc telemetry card
    strip = next(el for el in svg.iter() if el.attrib.get("id") == "telemetry-strip")
    strip_texts = [t.text or "" for t in strip.findall("text")]
    assert f"{op_extreme.theta_c_c:.1f} °C" in strip_texts
