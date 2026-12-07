# Virtual Electrical Contact Test Stand — Echipamente Electrice (L4)

Interactive, classroom-ready bilingual (**Romanian / English**) Streamlit web laboratory platform for the university course **Echipamente Electrice — Lucrarea L4 (Rezistența de contact)**.

Students can vary the contact pressing force $F_c$, loading/unloading direction, electric current $I$, contact material, surface oxidation state, bulk/ambient temperature $\theta_p$, and forced cooling fan state, while observing real-time updates across numerical readouts, an animated SVG electrical contact schematic, interactive Plotly curves, and a full student measurement/export workflow.

---

## Key Features

- **Full Bilingual Experience (`RO` / `EN`)**: Single-click switching across the UI header, controls, KPI cards, interactive schematic labels, Plotly chart titles/axes/legends, laboratory guide, student verification questions, and exported CSV/Excel (`.xlsx`) reports.
- **Stand Operating Ranges**:
  - **Lab Stand Mode (`0–50 A`)**: Mirrors the physical L4 test stand (`220 V / 6 V / 300 W` transformer, `0–50 A` current transducer, `5–500 N` micrometric screw + spring force transducer, PT100/thermocouples, cooling fan).
  - **Extended Mode (`0–500 A`)**: Explores high-current thermal stress and Kohlrausch limit exceedance.
- **7 Contact Materials & 4 Surface Conditions**:
  - Standard laboratory contact materials (`Silver`, `Unoxidized Copper`, `Aluminum`, `Sintered Cu–W`, `Tinned Copper`, `Silver-plated Copper`) plus `Brass (CuZn37)` (`Holm / IEC reference`).
  - Surface states: `clean`, `lightly_tarnished`, `oxidized`, `severely_oxidized`.
- **Interactive Animated Contact Schematic**: Clickable SVG diagram (via `st.components.v2`) showing electrode material colors/platings, spring compression & force arrow $F_c$, active micro-spots, surface oxide film thickness, animated current constriction streamlines scaled with $I$, cooling fan rotation, thermal glow halo, and thermometer bar — with actionable controls directly on the schematic (`↑ Creștere Fc` / `↓ Scădere Fc`, cooling fan ON/OFF, current `−`/`+`, material & surface selectors) fully synchronized with the sidebar.
- **Interactive Real-Time Plots**:
  - $R_c(F_c)$ built progressively from the contact force values $F_c$ set by the student (ascending $R_c^{\uparrow}$ and descending hysteresis $R_c^{\downarrow}$ branches), with logarithmic/linear toggle, operating point marker, and recorded student points overlay.
  - $U_c(I)$ linear drop with admissible thermal threshold $U_{\text{limit}}$.
  - $T(t)$ thermal transient approaching steady state $\theta_c$ with $\tau_{\text{th}} = 12\ \text{s}$ (fan ON) or $35\ \text{s}$ (fan OFF) and $\theta_p$, $\Delta T = 10\ \text{K}$, $\theta_{\text{ad},c}$ reference lines.
- **Student Laboratory Mode**:
  - Record single operating points or capture a complete ascending + descending hysteresis loop in one click.
  - Interactive measurement table with delete-last / clear controls and student observations box.
  - Export UTF-8 BOM CSV (`.csv`) and formatted multi-sheet Excel laboratory report (`.xlsx`).
  - Complete bilingual L4 laboratory guide, hardware specifications, theory summary, and 6 verification questions with expandable hints and answer keys.

---

## Physics Model Summary

Grounded in classical electrical contact theory (Holm constriction & film resistance, plastic asperity hysteresis, and Kohlrausch thermal balance):

- **Real Contact Area & Spot Radius**:
  $$A_c = \frac{F_c}{\xi H} = n \pi a^2 \ (\xi = 0.45), \qquad a = \sqrt{\frac{F_c}{\pi H}}$$
- **Contact Resistance**:
  $$R_c^{\uparrow}(F_c) = R_s^{\uparrow} + R_p^{\uparrow} = c F_c^{-0.6} + e_{\text{eff}} F_c^{-1}, \qquad e_{\text{eff}} = e \cdot k_{\text{film}}(\text{material}, \text{surface})$$
- **Force Hysteresis**: Plastic deformation of micro-asperities during loading up to $F_{c,\text{peak}}$ preserves enlarged contact area during unloading ($F_c < F_{c,\text{peak}}$), yielding $R_c^{\downarrow}(F_c) < R_c^{\uparrow}(F_c)$ with exact continuity at $F_{c,\text{peak}}$.
- **Voltage Drop, Joule Power & Kohlrausch Temperature**:
  $$U_c = R_c I, \qquad P_c = R_c I^2, \qquad T_c = \sqrt{\frac{U_c^2}{4L} + T_p^2} \quad \left(L = 2.4 \times 10^{-8}\ \text{(V/K)}^2\right)$$
  Thermal status classifies `normal` ($\Delta T \le 10\ \text{K}$ and $\theta_c \le \theta_{\text{ad},c}$), `warning` ($\Delta T > 10\ \text{K}$ or $\theta_c > 0.85\,\theta_{\text{ad},c}$), and `critical` ($\theta_c > \theta_{\text{ad},c}$).
- **Thermal Transient & Electroerosion**:
  $$T(t) = T_p + (T_c - T_p)\left(1 - e^{-t / \tau_{\text{th}}}\right)$$
  plus switching endurance estimation $N$ for Silver and Copper.

---

## Repository Layout

```text
├── app.py                              # Streamlit entrypoint (adds src/ to sys.path)
├── pyproject.toml                      # Project metadata, runtime & dev deps, pytest config
├── requirements.txt                    # Runtime dependencies for Streamlit Community Cloud
├── .python-version                     # 3.12
├── .streamlit/
│   └── config.toml                     # Light theme & headless configuration
├── .gitignore                          # Excludes .venv, caches, and large *.mp4 videos
├── src/
│   └── contact_lab/
│       ├── __init__.py
│       ├── materials.py                # Contact material constants & surface film factors
│       ├── physics.py                  # Holm, hysteresis, Kohlrausch, T(t), electroerosion
│       ├── i18n.py                     # Complete RO/EN dictionary & typed helpers
│       ├── lab_guide.py                # Bilingual L4 procedure & student questions
│       ├── schematic.py                # Animated SVG/HTML contact schematic generator
│       ├── plots.py                    # Plotly Rc(Fc), Uc(I), T(t) figure builders
│       ├── exports.py                  # MeasurementRecord, CSV, and Excel (.xlsx) exporters
│       └── ui.py                       # Streamlit UI, state clamping, callbacks
└── tests/
    ├── test_materials.py
    ├── test_physics.py
    ├── test_i18n.py
    ├── test_schematic.py
    ├── test_plots.py
    ├── test_exports.py
    ├── test_ui_interactions.py
    ├── test_acceptance.py
    └── test_app_e2e.py
```

---

## Local Setup & Running

### Option A — Using `uv` (Recommended)

```bash
uv python install 3.12
uv venv --python 3.12 .venv
uv sync --extra dev

# Launch the Streamlit app
uv run streamlit run app.py
```

### Option B — Using `pip`

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

streamlit run app.py
```

---

## Running Tests

```bash
# Run unit and integration tests
uv run pytest -v -m "not e2e"

# Install Chromium once (for Playwright browser E2E tests)
uv run playwright install chromium

# Run the complete test suite including Playwright E2E
uv run pytest -v
```

---

## Deploying to Streamlit Community Cloud

1. Push the repository to GitHub. Note that `.gitignore` automatically excludes large local `*.mp4` video recordings so they are not uploaded.
2. Go to [share.streamlit.io](https://share.streamlit.io/) and create a new app pointing to your GitHub repository.
3. Set the deployment parameters:
   - **Main file path**: `app.py`
   - **Python version**: `3.12` (automatically detected from `.python-version`)
   - **Dependencies**: `requirements.txt` (`streamlit`, `plotly`, `numpy`, `pandas`, `openpyxl`)
4. Deploy — `app.py` automatically prepends `src/` to `sys.path`, so no editable package installation step is required.
