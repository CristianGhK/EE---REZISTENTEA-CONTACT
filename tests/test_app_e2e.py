"""Playwright end-to-end browser acceptance tests for the live Streamlit application."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect, sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_server(url: str, proc: subprocess.Popen[str], timeout_s: float = 45.0) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            stdout, stderr = proc.communicate(timeout=5)
            raise RuntimeError(
                f"Streamlit exited prematurely (code {proc.returncode}).\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
            )
        try:
            with opener.open(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(0.35)
    raise TimeoutError(f"Timed out waiting for Streamlit server at {url}")


@pytest.fixture(scope="module")
def streamlit_url():
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    health_url = f"{base_url}/_stcore/health"

    env = os.environ.copy()
    env["BROWSER"] = "none"
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = "127.0.0.1,localhost"

    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(REPO_ROOT / "app.py"),
        "--server.headless",
        "true",
        "--server.address",
        "127.0.0.1",
        "--server.port",
        str(port),
    ]

    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        _wait_for_server(health_url, proc)
        yield base_url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def _assert_no_exceptions(page: Page) -> None:
    expect(page.locator('[data-testid="stException"]')).to_have_count(0)


def _wait_streamlit_idle(page: Page) -> None:
    # Ensure Streamlit is not stuck in a running spinner/status indicator
    page.wait_for_timeout(350)
    expect(page.locator('[data-testid="stStatusWidget"]')).to_have_count(0, timeout=15000)


@pytest.mark.e2e
def test_streamlit_full_bilingual_workflow_and_exports(streamlit_url: str, tmp_path: Path):
    console_errors: list[str] = []
    page_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 1000})
        page = context.new_page()

        page.on(
            "console",
            lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
        )
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        try:
            # 1. Load app cleanly in default Romanian mode
            page.goto(streamlit_url, wait_until="domcontentloaded", timeout=30000)
            expect(page.locator("h1.lab-title")).to_contain_text(
                "Stand virtual pentru studiul contactelor electrice",
                timeout=25000,
            )
            _wait_streamlit_idle(page)
            _assert_no_exceptions(page)

            # Verify initial KPIs, schematic iframe, and Plotly SVG chart
            expect(page.locator(".kpi-label", has_text="Rezistență de contact Rc")).to_be_visible()
            schematic_frame = page.frame_locator("iframe").first
            expect(schematic_frame.locator("svg[data-material='copper_clean']")).to_be_visible(timeout=15000)
            expect(schematic_frame.locator("svg")).to_contain_text("Contact fix")

            rc_plot = page.locator('[data-testid="stPlotlyChart"]').first
            expect(rc_plot.locator("svg.main-svg").first).to_be_visible(timeout=15000)
            expect(rc_plot).to_contain_text("Dependența rezistenței de contact de forța de apăsare Rc(Fc)")

            # 2. Switch language RO -> EN and verify full localization across UI, schematic, plots, guide
            page.get_by_text("EN · English", exact=True).click()
            expect(page.locator("h1.lab-title")).to_contain_text(
                "Virtual Electrical Contact Test Stand",
                timeout=15000,
            )
            _wait_streamlit_idle(page)
            _assert_no_exceptions(page)

            expect(page.get_by_text("Test Stand Controls", exact=True)).to_be_visible()
            expect(page.locator(".kpi-label", has_text="Contact resistance Rc")).to_be_visible()
            expect(schematic_frame.locator("svg")).to_contain_text("Fixed contact", timeout=15000)
            expect(schematic_frame.locator("svg")).to_contain_text("Cooling fan ON")
            expect(rc_plot).to_contain_text("Contact Resistance vs. Contact Force Rc(Fc)")

            # Check Uc(I) and T(t) plot tabs render SVG charts in English
            page.get_by_role("tab", name="Uc(I) — Voltage Drop").click()
            expect(page.locator('[data-testid="stPlotlyChart"]').nth(1).locator("svg.main-svg").first).to_be_visible(
                timeout=15000
            )
            page.get_by_role("tab", name="T(t) — Thermal Transient").click()
            expect(page.locator('[data-testid="stPlotlyChart"]').nth(2).locator("svg.main-svg").first).to_be_visible(
                timeout=15000
            )
            page.get_by_role("tab", name="Rc(Fc) — Force & Hysteresis").click()

            # Check Lab Guide tab in English
            page.get_by_role("tab", name="Lab L4 Guide & Questions").click()
            expect(page.get_by_text("L4. Study of Electrical Contacts — Laboratory Guide")).to_be_visible()
            expect(page.get_by_text("Student Verification Questions")).to_be_visible()
            page.get_by_role("tab", name="Measurement Recording & Export").click()

            # Switch back to Romanian
            page.get_by_text("RO · Română", exact=True).click()
            expect(page.locator("h1.lab-title")).to_contain_text(
                "Stand virtual pentru studiul contactelor electrice",
                timeout=15000,
            )
            _wait_streamlit_idle(page)
            _assert_no_exceptions(page)

            # 3. Vary Material, Surface Condition, Force, Current, and Stand Mode (clamping check)
            sidebar = page.locator('[data-testid="stSidebar"]')
            expect(sidebar).to_be_visible(timeout=10000)
            selectboxes = sidebar.locator('[data-testid="stSelectbox"]')
            # Select material: Silver (Argint (Ag))
            selectboxes.nth(0).click()
            page.get_by_role("option", name="Argint (Ag)").click()
            _wait_streamlit_idle(page)
            expect(schematic_frame.locator("svg[data-material='silver']")).to_be_visible(timeout=15000)

            # Select surface: Oxidized (Oxidată)
            selectboxes.nth(1).click()
            page.get_by_role("option", name="Oxidată", exact=True).click()
            _wait_streamlit_idle(page)
            expect(schematic_frame.locator("svg[data-surface='oxidized']")).to_be_visible(timeout=15000)

            # Change Force to 100.0 N via sidebar numeric input
            num_inputs = sidebar.locator('[data-testid="stNumberInput"] input')
            force_input = num_inputs.nth(0)
            force_input.fill("100.0")
            force_input.press("Enter")
            _wait_streamlit_idle(page)
            expect(schematic_frame.locator("svg")).to_contain_text("100.0 N", timeout=15000)

            # Switch to Extended mode (0-500 A), set current to 150.0 A, then switch back to Lab stand (0-50 A)
            page.get_by_text("Regim extins (0–500 A)", exact=True).click()
            _wait_streamlit_idle(page)
            _assert_no_exceptions(page)

            current_input = num_inputs.nth(1)
            current_input.fill("150.0")
            current_input.press("Enter")
            _wait_streamlit_idle(page)
            expect(schematic_frame.locator("svg")).to_contain_text("150.0 A", timeout=15000)

            # Switching back to 0-50 A MUST clamp current cleanly without StreamlitAPIException
            page.get_by_text("Stand laborator (0–50 A)", exact=True).click()
            _wait_streamlit_idle(page)
            _assert_no_exceptions(page)
            expect(schematic_frame.locator("svg")).to_contain_text("50.0 A", timeout=15000)

            # 4. Student Laboratory Mode: record single point + hysteresis loop, add notes, download CSV/MD/HTML
            page.get_by_role("button", name="Înregistrează punctul curent").click()
            _wait_streamlit_idle(page)
            expect(page.get_by_text("Puncte înregistrate: 1")).to_be_visible()
            expect(page.locator('[data-testid="stDataFrame"]')).to_be_visible()

            page.get_by_role("button", name="Înregistrează buclă histerezis (↑ + ↓)").click()
            _wait_streamlit_idle(page)
            expect(page.get_by_text("Puncte înregistrate: 14")).to_be_visible()

            notes_box = page.get_by_label("Observații și concluzii student")
            notes_box.fill("Verificare E2E: Rc scade la creșterea forței și prezintă histerezis.")
            notes_box.press("Tab")
            _wait_streamlit_idle(page)

            # Download CSV
            with page.expect_download() as dl_csv:
                page.get_by_role("button", name="Descarcă CSV (.csv)").click()
            csv_path = tmp_path / dl_csv.value.suggested_filename
            dl_csv.value.save_as(str(csv_path))
            csv_raw = csv_path.read_bytes()
            assert csv_raw.startswith(b"\xef\xbb\xbf")
            csv_text = csv_raw.decode("utf-8-sig")
            assert "Argint (Ag)" in csv_text
            assert "Oxidată" in csv_text
            assert len(csv_text.strip().splitlines()) == 15  # 1 header + 14 rows

            # Download Markdown report
            with page.expect_download() as dl_md:
                page.get_by_role("button", name="Descarcă raport (.md)").click()
            md_path = tmp_path / dl_md.value.suggested_filename
            dl_md.value.save_as(str(md_path))
            md_text = md_path.read_text(encoding="utf-8")
            assert "Raport de laborator" in md_text
            assert "Analiza histerezisului" in md_text
            assert "Verificare E2E" in md_text

            # Download HTML report
            with page.expect_download() as dl_html:
                page.get_by_role("button", name="Descarcă raport (.html)").click()
            html_path = tmp_path / dl_html.value.suggested_filename
            dl_html.value.save_as(str(html_path))
            html_text = html_path.read_text(encoding="utf-8")
            assert "<!DOCTYPE html>" in html_text
            assert "Raport de laborator" in html_text
            assert "Verificare E2E" in html_text

            _assert_no_exceptions(page)
            assert console_errors == [], f"Console errors observed: {console_errors}"
            assert page_errors == [], f"Page errors observed: {page_errors}"
        finally:
            context.close()
            browser.close()


def _close_sidebar_if_overlay(page: Page) -> None:
    is_overlay = page.evaluate(
        """() => {
            const sb = document.querySelector('[data-testid="stSidebar"]');
            const main = document.querySelector('[data-testid="stMain"]');
            if (!sb || !main) return false;
            const sbr = sb.getBoundingClientRect();
            const mr = main.getBoundingClientRect();
            return sbr.width > 10 && sbr.right > mr.left + 20;
        }"""
    )
    if is_overlay:
        page.locator('[data-testid="stSidebar"]').hover(position={"x": 150, "y": 30}, force=True)
        page.wait_for_timeout(150)
        page.locator('[data-testid="stSidebar"] button[aria-label="Collapse sidebar"]').first.click(force=True)
        page.wait_for_timeout(400)


def _read_plotly_metrics(page: Page, chart_index: int) -> dict[str, float | None]:
    chart_loc = page.locator('[data-testid="stPlotlyChart"]').nth(chart_index)
    expect(chart_loc.locator("svg.main-svg").first).to_be_visible(timeout=15000)
    expect(chart_loc.locator(".legend").first).to_be_visible(timeout=15000)
    page.wait_for_timeout(200)
    return page.evaluate(
        """(idx) => {
            const chart = document.querySelectorAll('[data-testid="stPlotlyChart"]')[idx];
            const svg = chart.querySelector('svg.main-svg').getBoundingClientRect();
            const plot = chart.querySelector('.plot .xy')?.getBoundingClientRect()
                || chart.querySelector('.cartesianlayer .subplot')?.getBoundingClientRect();
            const xtitle = chart.querySelector('.g-xtitle').getBoundingClientRect();
            const legend = chart.querySelector('.legend').getBoundingClientRect();
            const gtitle = chart.querySelector('.g-gtitle').getBoundingClientRect();
            const modebar = chart.querySelector('.modebar')?.getBoundingClientRect();
            return {
                plotRatio: plot ? plot.width / svg.width : null,
                gapPx: legend.top - xtitle.bottom,
                bottomClearancePx: svg.bottom - legend.bottom,
                titleRightClearancePx: svg.right - gtitle.right,
                titleBelowModebarPx: (modebar && modebar.height > 0) ? (gtitle.top - modebar.bottom) : (gtitle.top - svg.top),
            };
        }""",
        chart_index,
    )


@pytest.mark.e2e
@pytest.mark.parametrize(
    ("viewport", "lang"),
    [
        ({"width": 1440, "height": 900}, "ro"),
        ({"width": 1280, "height": 900}, "ro"),
        ({"width": 1185, "height": 900}, "ro"),
        ({"width": 900, "height": 900}, "ro"),
        ({"width": 811, "height": 900}, "ro"),
        ({"width": 390, "height": 844}, "ro"),
        ({"width": 811, "height": 900}, "en"),
    ],
)
def test_responsive_layout_header_clearance_no_truncation_and_clean_text(
    streamlit_url: str,
    viewport: dict[str, int],
    lang: str,
):
    """Verify header clearance, KPI/button alignment, chart geometry, and zero PDF/caret leaks."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport=viewport)
        page = context.new_page()
        try:
            page.goto(streamlit_url, wait_until="domcontentloaded", timeout=30000)
            expect(page.locator("h1.lab-title")).to_be_visible(timeout=25000)
            _wait_streamlit_idle(page)
            _close_sidebar_if_overlay(page)

            if lang == "en":
                page.get_by_text("EN · English", exact=True).click()
                expect(page.locator("h1.lab-title")).to_contain_text(
                    "Virtual Electrical Contact Test Stand",
                    timeout=15000,
                )
                _wait_streamlit_idle(page)
                _close_sidebar_if_overlay(page)

            _assert_no_exceptions(page)

            # 1. Header, badge, h1 sizing, radio labels, KPI grid alignment, and zero horizontal overflow
            top_metrics = page.evaluate(
                """() => {
                    const header = document.querySelector('[data-testid="stHeader"]').getBoundingClientRect();
                    const hero = document.querySelector('.lab-hero').getBoundingClientRect();
                    const badge = document.querySelector('.lab-badge').getBoundingClientRect();
                    const h1 = document.querySelector('h1.lab-title');
                    const h1FontSizePx = parseFloat(getComputedStyle(h1).fontSize);
                    const radios = Array.from(
                        document.querySelectorAll('[data-testid="stMain"] [data-testid="stRadio"] div[role="radiogroup"] label')
                    ).map(el => ({ text: el.innerText.trim(), h: el.getBoundingClientRect().height }));
                    const kpis = Array.from(document.querySelectorAll('.kpi-card')).map(el => {
                        const r = el.getBoundingClientRect();
                        return { top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height) };
                    });
                    return {
                        docOverflowX: document.documentElement.scrollWidth - window.innerWidth,
                        headerBottom: header.bottom,
                        heroTop: hero.top,
                        badgeTop: badge.top,
                        h1FontSizePx,
                        radios,
                        kpis,
                    };
                }"""
            )
            assert top_metrics["docOverflowX"] <= 0, f"Horizontal page overflow at {viewport}: {top_metrics}"
            assert top_metrics["heroTop"] >= top_metrics["headerBottom"] + 8, top_metrics
            assert top_metrics["badgeTop"] > top_metrics["headerBottom"] + 20, top_metrics
            assert top_metrics["h1FontSizePx"] <= 32.0, f"Hero h1 styling overridden by Streamlit: {top_metrics}"
            assert len(top_metrics["radios"]) == 4
            for radio in top_metrics["radios"]:
                assert radio["h"] <= 32, f"Radio label wrapped onto multiple lines at {viewport}: {radio}"

            # KPI cards in the same visual row must have matching heights and wrapped rows must have clean vertical gap
            kpi_rows: dict[int, list[dict[str, int]]] = {}
            for card in top_metrics["kpis"]:
                kpi_rows.setdefault(card["top"], []).append(card)
            for row_cards in kpi_rows.values():
                heights = [c["h"] for c in row_cards]
                assert max(heights) - min(heights) <= 1, f"KPI row height mismatch at {viewport}: {heights}"
            sorted_kpi_tops = sorted(kpi_rows)
            for t0, t1 in zip(sorted_kpi_tops, sorted_kpi_tops[1:]):
                row_gap = t1 - max(c["bottom"] for c in kpi_rows[t0])
                assert row_gap >= 8, f"KPI rows colliding vertically at {viewport}: gap={row_gap}px"

            # 2. Record a point so Rc(Fc) legend includes all 4 traces, then check buttons & all 3 charts
            rec_btn_name = "Înregistrează punctul curent" if lang == "ro" else "Record current point"
            page.get_by_role("button", name=rec_btn_name).click()
            _wait_streamlit_idle(page)

            buttons = page.evaluate(
                """() => Array.from(
                    document.querySelectorAll('[data-testid="stMain"] div.stButton button, [data-testid="stMain"] div.stDownloadButton button')
                ).map(btn => {
                    const r = btn.getBoundingClientRect();
                    const md = btn.querySelector('[data-testid="stMarkdownContainer"]') || btn;
                    const pEl = btn.querySelector('p') || md;
                    const pr = pEl.getBoundingClientRect();
                    return {
                        text: btn.innerText.trim(),
                        top: Math.round(r.top),
                        h: Math.round(r.height),
                        clippedX: md.scrollWidth > md.clientWidth + 1 || pr.right > r.right + 1,
                        clippedY: btn.scrollHeight > btn.clientHeight + 2,
                    };
                })"""
            )
            assert len(buttons) == 7
            for btn in buttons:
                assert not btn["clippedX"], f"Horizontal button truncation at {viewport} ({lang}): {btn}"
                assert not btn["clippedY"], f"Vertical button overflow at {viewport} ({lang}): {btn}"
            for group in (buttons[:4], buttons[4:]):
                row_heights: dict[int, list[int]] = {}
                for btn in group:
                    row_heights.setdefault(btn["top"], []).append(btn["h"])
                for hs in row_heights.values():
                    assert max(hs) - min(hs) <= 1, f"Button row height mismatch at {viewport} ({lang}): {hs}"

            # Check Rc(Fc) (4 traces), Uc(I) (3 traces), and T(t) (5 traces)
            rc_metrics = _read_plotly_metrics(page, 0)
            uc_tab_name = "Uc(I) — Cădere de tensiune" if lang == "ro" else "Uc(I) — Voltage Drop"
            tt_tab_name = "T(t) — Regim termic tranzitoriu" if lang == "ro" else "T(t) — Thermal Transient"
            page.get_by_role("tab", name=uc_tab_name).click()
            uc_metrics = _read_plotly_metrics(page, 1)
            page.get_by_role("tab", name=tt_tab_name).click()
            tt_metrics = _read_plotly_metrics(page, 2)

            for chart_name, m in (("Rc(Fc)", rc_metrics), ("Uc(I)", uc_metrics), ("T(t)", tt_metrics)):
                assert m["plotRatio"] is not None and m["plotRatio"] >= 0.75, f"{chart_name} plot crushed at {viewport}: {m}"
                assert m["gapPx"] >= 12.0, f"{chart_name} legend too close to X-axis at {viewport} ({lang}): {m}"
                assert m["bottomClearancePx"] >= 8.0, f"{chart_name} legend too close to bottom edge at {viewport} ({lang}): {m}"
                assert m["titleRightClearancePx"] >= 0.0, f"{chart_name} title clipped on right at {viewport} ({lang}): {m}"
                assert m["titleBelowModebarPx"] >= 4.0, f"{chart_name} title overlaps modebar at {viewport} ({lang}): {m}"

            # 3. Verify Lab Guide (with all answers expanded) & full DOM contain no PDF/paragraph/raw-caret leaks
            guide_tab_name = "Îndrumar L4 & Întrebări" if lang == "ro" else "Lab L4 Guide & Questions"
            page.get_by_role("tab", name=guide_tab_name).click()
            page.wait_for_timeout(300)
            expanders = page.locator('[data-testid="stExpander"] summary')
            for i in range(expanders.count()):
                expanders.nth(i).click()
            page.wait_for_timeout(200)
            found_bad = page.evaluate(
                """() => {
                    const txt = document.body.innerText;
                    const tokens = ["^", "θad^c", "PDF", "Tab. 2.1", "Tab. 2.2", "Fig. 2.2", "Fig. 6", "Eq. 2.", "§1", "§2", "§3", "§4"];
                    return tokens.filter(tok => txt.includes(tok));
                }"""
            )
            assert found_bad == [], f"Unexpected PDF/raw-caret tokens visible in DOM ({lang}): {found_bad}"
        finally:
            context.close()
            browser.close()
