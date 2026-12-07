"""Bilingual (Romanian / English) translation dictionary and typed helpers."""

from __future__ import annotations

from typing import Any, Literal

from contact_lab.materials import ContactMaterial, ForceDirection, SurfaceCondition
from contact_lab.physics import ThermalStatus

Lang = Literal["ro", "en"]

_SECTION_SEARCH_ORDER: tuple[str, ...] = (
    "ui",
    "plots",
    "exports",
    "report",
    "schematic",
    "surfaces",
    "directions",
    "statuses",
    "common",
)

TRANSLATIONS: dict[Lang, dict[str, Any]] = {
    "ro": {
        "common": {
            "yes": "Da",
            "no": "Nu",
            "language_ro": "Română",
            "language_en": "English",
            "material_source_pdf": "Date laborator L4",
            "material_source_ref": "Referință Holm / IEC",
            "unit_mohm": "mΩ",
            "unit_mv": "mV",
            "unit_v": "V",
            "unit_a": "A",
            "unit_n": "N",
            "unit_w": "W",
            "unit_c": "°C",
            "unit_k": "K",
            "unit_um": "µm",
            "unit_s": "s",
        },
        "surfaces": {
            "clean": "Curată (neoxidată)",
            "lightly_tarnished": "Ușor pătată (peliculă subțire)",
            "oxidized": "Oxidată",
            "severely_oxidized": "Puternic oxidată",
        },
        "directions": {
            "increasing": "Creștere forță (↑)",
            "decreasing": "Scădere forță (↓)",
        },
        "statuses": {
            "normal": "Regim normal",
            "warning": "Avertisment termic",
            "critical": "Depășire limită termică",
        },
        "ui": {
            "app_title": "Stand virtual pentru studiul contactelor electrice",
            "app_subtitle": "Lucrarea L4 — Rezistența de contact, histerezisul forței și solicitarea termică",
            "course_badge": "Echipamente Electrice · UPB · L4",
            "lang_label": "Limbă / Language",
            "stand_mode_label": "Domeniu curent stand",
            "stand_mode_lab": "Stand laborator (0–50 A)",
            "stand_mode_ext": "Regim extins (0–500 A)",
            "stand_mode_lab_desc": "Transformator 220V/6V/300W, traductor 50 A, forță 5–500 N",
            "stand_mode_ext_desc": "Simulare extinsă până la 500 A pentru regimuri termice severe",
            "controls_header": "Parametrii standului",
            "material_label": "Material contacte",
            "surface_label": "Starea suprafeței",
            "force_label": "Forța de apăsare Fc [N]",
            "direction_label": "Sensul variației forței",
            "peak_force_label": "Forța maximă de inversare Fc,max [N]",
            "current_label": "Intensitatea curentului I [A]",
            "ambient_temp_label": "Temperatura mediului / căii de curent θp [°C]",
            "fan_label": "Ventilator de răcire activ",
            "reset_btn": "Resetează standul",
            "quick_sweep_btn": "Simulează ciclu complet Fc",
            "material_source_label": "Sursă constante",
            "kpi_rc": "Rezistență de contact Rc",
            "kpi_rs": "Rezistență de stricțiune Rs",
            "kpi_rp": "Rezistență peliculară Rp",
            "kpi_uc": "Cădere de tensiune Uc",
            "kpi_power": "Putere disipată Pc",
            "kpi_temp": "Temperatură contact θc",
            "kpi_delta_t": "Supratemperatură ΔT",
            "kpi_status": "Stare termică",
            "kpi_spot_radius": "Rază micropunct a",
            "kpi_u_limit": "Tensiune admisibilă Ulim",
            "kpi_tau_th": "Constantă de timp τth",
            "status_normal_desc": "ΔT ≤ 10 K și θc ≤ θad,c — funcționare sigură în regim permanent.",
            "status_warning_desc": "ΔT > 10 K sau θc > 0,85·θad,c — încălzire ridicată, monitorizați contactul.",
            "status_critical_desc": "θc > θad,c — depășirea temperaturii admisibile de lungă durată!",
            "schematic_header": "Schemă animată a contactului electric",
            "schematic_caption": "Apăsați direct pe comenzile schemei (Creștere / Scădere Fc, Ventilator, Curent I, Material, Suprafață) sau folosiți panoul lateral.",
            "plots_header": "Caracteristici în timp real",
            "log_scale_label": "Scară logaritmică axa Rc",
            "clear_rc_plot_btn": "Golește graficul Rc(Fc)",
            "rc_points_count_label": "Puncte Fc trasate pe grafic",
            "tab_rc": "Rc(Fc) — Forță & Histerezis",
            "tab_uc": "Uc(I) — Cădere de tensiune",
            "tab_tt": "T(t) — Regim termic tranzitoriu",
            "student_lab_header": "Mod laborator studenți",
            "tab_recording": "Înregistrare măsurători & Export",
            "tab_guide": "Îndrumar L4 & Întrebări",
            "record_point_btn": "Înregistrează punctul curent",
            "record_loop_btn": "Înregistrează buclă histerezis (↑ + ↓)",
            "delete_last_btn": "Șterge ultimul rând",
            "clear_table_btn": "Golește tabelul",
            "export_csv_btn": "Descarcă CSV (.csv)",
            "export_excel_btn": "Descarcă Excel (.xlsx)",
            "notes_label": "Observații și concluzii student",
            "notes_placeholder": "Notați observațiile privind influența forței Fc, a histerezisului, oxidării și încălzirii contactului...",
            "empty_table_msg": "Nu există măsurători înregistrate. Folosiți butoanele de mai sus pentru a captura puncte sau o buclă completă.",
            "table_count_label": "Puncte înregistrate",
            "stand_specs_heading": "Structura standului experimental",
            "theory_heading": "Sinteza relațiilor teoretice",
            "steps_heading": "Etapele lucrării de laborator",
            "questions_heading": "Întrebări de verificare pentru studenți",
            "hint_label": "Indiciu",
            "answer_label": "Răspuns orientativ",
            "show_answer_label": "Afișează indiciu și răspuns",
        },
        "plots": {
            "rc_title": "Dependența rezistenței de contact de forța de apăsare Rc(Fc)",
            "rc_x_axis": "Forța de apăsare Fc [N]",
            "rc_y_axis": "Rezistența de contact Rc [mΩ]",
            "rc_asc_trace": "Creștere forță Rc↑(Fc)",
            "rc_desc_trace": "Scădere forță Rc↓(Fc) — histerezis",
            "rc_op_point": "Punct curent de funcționare",
            "rc_recorded_points": "Puncte măsurate (student)",
            "rc_empty_hint": "Modificați forța Fc (din schemă sau panoul lateral) pentru a construi graficul Rc(Fc)",
            "uc_title": "Căderea de tensiune pe contact Uc(I) la Fc constant",
            "uc_x_axis": "Intensitatea curentului I [A]",
            "uc_y_axis": "Căderea de tensiune Uc [mV]",
            "uc_trace": "Caracteristica Uc(I) = Rc · I",
            "uc_limit_trace": "Limită termică admisibilă Ulim",
            "uc_op_point": "Punct curent (I, Uc)",
            "tt_title": "Evoluția temperaturii contactului T(t) spre regimul permanent",
            "tt_x_axis": "Timp t [s]",
            "tt_y_axis": "Temperatura contactului θ [°C]",
            "tt_trace": "Evoluție tranzitorie θ(t)",
            "tt_tp_ref": "Temperatura mediului θp",
            "tt_dt10_ref": "Prag orientativ ΔT = 10 K",
            "tt_steady_ref": "Regim permanent θc (Kohlrausch)",
            "tt_admissible_ref": "Temperatură admisibilă θad,c",
        },
        "exports": {
            "index": "Nr.",
            "timestamp": "Marcaj timp",
            "material": "Material",
            "surface": "Stare suprafață",
            "direction": "Sens forță",
            "force_n": "Fc [N]",
            "peak_force_n": "Fc,max [N]",
            "current_a": "I [A]",
            "ambient_temp_c": "θp [°C]",
            "fan_on": "Ventilator",
            "r_s_mohm": "Rs [mΩ]",
            "r_p_mohm": "Rp [mΩ]",
            "r_c_mohm": "Rc [mΩ]",
            "u_c_mv": "Uc [mV]",
            "power_w": "Pc [W]",
            "theta_c_c": "θc [°C]",
            "delta_t_k": "ΔT [K]",
            "thermal_status": "Stare termică",
        },
        "report": {
            "title": "Raport de laborator — L4: Studiul contactelor electrice",
            "subtitle": "Stand virtual pentru determinarea rezistenței de contact și a regimului termic",
            "generated_at": "Generat la",
            "stand_params_heading": "Parametrii configurației standului",
            "current_op_heading": "Punctul curent de funcționare",
            "measurements_heading": "Tabelul măsurătorilor înregistrate",
            "no_measurements": "Nu au fost înregistrate măsurători în sesiunea curentă.",
            "hysteresis_heading": "Analiza histerezisului (creștere vs. scădere)",
            "hysteresis_summary": "Pentru același material și aceeași stare a suprafeței, la scăderea forței de apăsare rezistența de contact rămâne mai mică (Rc↓ < Rc↑) datorită păstrării parțiale a deformației plastice a microasperităților.",
            "hysteresis_no_pairs": "Nu există perechi (↑ și ↓) la aceeași forță Fc în înregistrările curente. Capturați cel puțin o valoare comună Fc pe ambele ramuri pentru tabelul comparativ.",
            "notes_heading": "Observațiile studentului",
            "questions_heading": "Lista întrebărilor de verificare",
            "yes": "Da",
            "no": "Nu",
            "excel_sheet_measurements": "Măsurători",
            "excel_sheet_summary": "Raport laborator",
            "excel_sheet_hysteresis": "Analiză histerezis",
            "excel_parameter_col": "Parametru",
            "excel_value_col": "Valoare",
            "excel_topic_col": "Temă",
            "excel_question_col": "Întrebare",
        },
        "schematic": {
            "fixed_contact": "Contact fix",
            "moving_contact": "Contact mobil",
            "current_lines": "Linii de curent (stricțiune)",
            "oxide_film": "Peliculă oxid / perturbatoare",
            "clean_interface": "Interfață metalică curată",
            "fan_on": "Ventilator PORNIT",
            "fan_off": "Ventilator OPRIT",
            "force_label": "Forță Fc",
            "current_label": "Curent I",
            "temp_label": "Temp. θc",
            "resistance_label": "Rezistență Rc",
            "voltage_label": "Tensiune Uc",
            "asc_badge": "↑ Creștere Fc",
            "desc_badge": "↓ Scădere Fc",
            "tip_force_inc": "Click pentru a crește forța Fc (+25 N)",
            "tip_force_dec": "Click pentru a scădea forța Fc (−25 N)",
            "tip_toggle_fan": "Click pentru a porni sau opri ventilatorul",
            "tip_cycle_material": "Click pentru a schimba materialul contactelor",
            "tip_cycle_surface": "Click pentru a schimba starea suprafeței",
            "tip_current_inc": "Click pentru a crește curentul I",
            "tip_current_dec": "Click pentru a scădea curentul I",
        },
    },
    "en": {
        "common": {
            "yes": "Yes",
            "no": "No",
            "language_ro": "Română",
            "language_en": "English",
            "material_source_pdf": "Lab L4 data",
            "material_source_ref": "Holm / IEC reference",
            "unit_mohm": "mΩ",
            "unit_mv": "mV",
            "unit_v": "V",
            "unit_a": "A",
            "unit_n": "N",
            "unit_w": "W",
            "unit_c": "°C",
            "unit_k": "K",
            "unit_um": "µm",
            "unit_s": "s",
        },
        "surfaces": {
            "clean": "Clean (unoxidized)",
            "lightly_tarnished": "Lightly tarnished (thin film)",
            "oxidized": "Oxidized",
            "severely_oxidized": "Severely oxidized",
        },
        "directions": {
            "increasing": "Increasing force (↑)",
            "decreasing": "Decreasing force (↓)",
        },
        "statuses": {
            "normal": "Normal regime",
            "warning": "Thermal warning",
            "critical": "Thermal limit exceeded",
        },
        "ui": {
            "app_title": "Virtual Electrical Contact Test Stand",
            "app_subtitle": "Lab L4 — Contact resistance, force hysteresis, and thermal stress",
            "course_badge": "Electrical Apparatus · UPB · L4",
            "lang_label": "Limbă / Language",
            "stand_mode_label": "Stand current range",
            "stand_mode_lab": "Lab stand (0–50 A)",
            "stand_mode_ext": "Extended mode (0–500 A)",
            "stand_mode_lab_desc": "220V/6V/300W transformer, 50 A current sensor, 5–500 N force range",
            "stand_mode_ext_desc": "Extended simulation up to 500 A for high-current thermal stress",
            "controls_header": "Test Stand Controls",
            "material_label": "Contact material",
            "surface_label": "Surface condition",
            "force_label": "Contact force Fc [N]",
            "direction_label": "Force sweep direction",
            "peak_force_label": "Reversal peak force Fc,max [N]",
            "current_label": "Electric current I [A]",
            "ambient_temp_label": "Ambient / busbar temperature θp [°C]",
            "fan_label": "Cooling fan active",
            "reset_btn": "Reset stand",
            "quick_sweep_btn": "Simulate full Fc cycle",
            "material_source_label": "Parameter source",
            "kpi_rc": "Contact resistance Rc",
            "kpi_rs": "Constriction resistance Rs",
            "kpi_rp": "Film resistance Rp",
            "kpi_uc": "Contact voltage drop Uc",
            "kpi_power": "Dissipated power Pc",
            "kpi_temp": "Contact temperature θc",
            "kpi_delta_t": "Temperature rise ΔT",
            "kpi_status": "Thermal status",
            "kpi_spot_radius": "Micro-spot radius a",
            "kpi_u_limit": "Admissible voltage Ulim",
            "kpi_tau_th": "Thermal time constant τth",
            "status_normal_desc": "ΔT ≤ 10 K and θc ≤ θad,c — safe steady-state operation.",
            "status_warning_desc": "ΔT > 10 K or θc > 0.85·θad,c — elevated heating, monitor the contact.",
            "status_critical_desc": "θc > θad,c — admissible long-term contact temperature exceeded!",
            "schematic_header": "Animated Electrical Contact Schematic",
            "schematic_caption": "Click directly on schematic controls (Increase / Decrease Fc, Fan, Current I, Material, Surface) or use the sidebar.",
            "plots_header": "Real-Time Characteristics",
            "log_scale_label": "Logarithmic Rc axis",
            "clear_rc_plot_btn": "Clear Rc(Fc) plot",
            "rc_points_count_label": "Plotted Fc points",
            "tab_rc": "Rc(Fc) — Force & Hysteresis",
            "tab_uc": "Uc(I) — Voltage Drop",
            "tab_tt": "T(t) — Thermal Transient",
            "student_lab_header": "Student Laboratory Mode",
            "tab_recording": "Measurement Recording & Export",
            "tab_guide": "Lab L4 Guide & Questions",
            "record_point_btn": "Record current point",
            "record_loop_btn": "Record hysteresis loop (↑ + ↓)",
            "delete_last_btn": "Delete last row",
            "clear_table_btn": "Clear table",
            "export_csv_btn": "Download CSV (.csv)",
            "export_excel_btn": "Download Excel (.xlsx)",
            "notes_label": "Student observations & conclusions",
            "notes_placeholder": "Record your observations on contact force Fc, hysteresis, oxidation, and contact heating...",
            "empty_table_msg": "No measurements recorded yet. Use the buttons above to capture operating points or a full hysteresis loop.",
            "table_count_label": "Recorded points",
            "stand_specs_heading": "Experimental Stand Architecture",
            "theory_heading": "Summary of Theoretical Equations",
            "steps_heading": "Laboratory Procedure Steps",
            "questions_heading": "Student Verification Questions",
            "hint_label": "Hint",
            "answer_label": "Answer key",
            "show_answer_label": "Show hint and answer key",
        },
        "plots": {
            "rc_title": "Contact Resistance vs. Contact Force Rc(Fc)",
            "rc_x_axis": "Contact force Fc [N]",
            "rc_y_axis": "Contact resistance Rc [mΩ]",
            "rc_asc_trace": "Increasing force Rc↑(Fc)",
            "rc_desc_trace": "Decreasing force Rc↓(Fc) — hysteresis",
            "rc_op_point": "Current operating point",
            "rc_recorded_points": "Recorded measurements",
            "rc_empty_hint": "Adjust contact force Fc (from the schematic or sidebar) to plot the Rc(Fc) curve",
            "uc_title": "Contact Voltage Drop Uc(I) at Constant Fc",
            "uc_x_axis": "Electric current I [A]",
            "uc_y_axis": "Contact voltage drop Uc [mV]",
            "uc_trace": "Uc(I) = Rc · I characteristic",
            "uc_limit_trace": "Admissible thermal limit Ulim",
            "uc_op_point": "Current operating point (I, Uc)",
            "tt_title": "Contact Temperature Transient T(t) to Steady State",
            "tt_x_axis": "Time t [s]",
            "tt_y_axis": "Contact temperature θ [°C]",
            "tt_trace": "Transient temperature θ(t)",
            "tt_tp_ref": "Bulk / ambient temperature θp",
            "tt_dt10_ref": "Admissible rise ΔT = 10 K",
            "tt_steady_ref": "Steady-state θc (Kohlrausch)",
            "tt_admissible_ref": "Admissible limit θad,c",
        },
        "exports": {
            "index": "No.",
            "timestamp": "Timestamp",
            "material": "Material",
            "surface": "Surface condition",
            "direction": "Force direction",
            "force_n": "Fc [N]",
            "peak_force_n": "Fc,max [N]",
            "current_a": "I [A]",
            "ambient_temp_c": "θp [°C]",
            "fan_on": "Cooling fan",
            "r_s_mohm": "Rs [mΩ]",
            "r_p_mohm": "Rp [mΩ]",
            "r_c_mohm": "Rc [mΩ]",
            "u_c_mv": "Uc [mV]",
            "power_w": "Pc [W]",
            "theta_c_c": "θc [°C]",
            "delta_t_k": "ΔT [K]",
            "thermal_status": "Thermal status",
        },
        "report": {
            "title": "Laboratory Report — L4: Study of Electrical Contacts",
            "subtitle": "Virtual test stand for contact resistance and thermal evaluation",
            "generated_at": "Generated at",
            "stand_params_heading": "Test Stand Configuration",
            "current_op_heading": "Current Operating Point",
            "measurements_heading": "Recorded Measurement Table",
            "no_measurements": "No measurements were recorded during this session.",
            "hysteresis_heading": "Hysteresis Analysis (Increasing vs. Decreasing Force)",
            "hysteresis_summary": "For the same contact material and surface condition, contact resistance remains lower during unloading (Rc↓ < Rc↑) because plastic deformation of micro-asperities partially preserves the enlarged real contact area.",
            "hysteresis_no_pairs": "No matching force pairs (↑ and ↓ at the same Fc) were found in the current records. Capture at least one common Fc value on both branches to populate the comparison table.",
            "notes_heading": "Student Observations",
            "questions_heading": "Verification Questions Checklist",
            "yes": "Yes",
            "no": "No",
            "excel_sheet_measurements": "Measurements",
            "excel_sheet_summary": "Lab Report",
            "excel_sheet_hysteresis": "Hysteresis Analysis",
            "excel_parameter_col": "Parameter",
            "excel_value_col": "Value",
            "excel_topic_col": "Topic",
            "excel_question_col": "Question",
        },
        "schematic": {
            "fixed_contact": "Fixed contact",
            "moving_contact": "Moving contact",
            "current_lines": "Current constriction lines",
            "oxide_film": "Surface oxide / tarnish film",
            "clean_interface": "Clean metallic interface",
            "fan_on": "Cooling fan ON",
            "fan_off": "Cooling fan OFF",
            "force_label": "Force Fc",
            "current_label": "Current I",
            "temp_label": "Temp. θc",
            "resistance_label": "Resistance Rc",
            "voltage_label": "Voltage Uc",
            "asc_badge": "↑ Increasing Fc",
            "desc_badge": "↓ Decreasing Fc",
            "tip_force_inc": "Click to increase contact force Fc (+25 N)",
            "tip_force_dec": "Click to decrease contact force Fc (−25 N)",
            "tip_toggle_fan": "Click to toggle cooling fan ON / OFF",
            "tip_cycle_material": "Click to switch contact material",
            "tip_cycle_surface": "Click to cycle surface condition",
            "tip_current_inc": "Click to increase test current I",
            "tip_current_dec": "Click to decrease test current I",
        },
    },
}


def _validate_lang(lang: Lang) -> Lang:
    if lang not in TRANSLATIONS:
        raise ValueError(f"Unsupported language: {lang!r}. Expected 'ro' or 'en'.")
    return lang


def _lookup_dotted(tree: dict[str, Any], dotted_key: str) -> Any:
    current: Any = tree
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def t(lang: Lang, key: str, **kwargs: Any) -> str:
    """Look up a localized string by dotted path or flat key, formatting optional kwargs."""
    checked_lang = _validate_lang(lang)
    tree = TRANSLATIONS[checked_lang]

    value: Any = None
    if "." in key:
        value = _lookup_dotted(tree, key)
    else:
        if key in tree and isinstance(tree[key], str):
            value = tree[key]
        else:
            for section in _SECTION_SEARCH_ORDER:
                sec_dict = tree.get(section)
                if isinstance(sec_dict, dict) and key in sec_dict and isinstance(sec_dict[key], str):
                    value = sec_dict[key]
                    break

    if not isinstance(value, str):
        raise KeyError(f"Missing translation key {key!r} for language {checked_lang!r}")

    if kwargs:
        return value.format(**kwargs)
    return value


def _section_dict(lang: Lang, section: str) -> dict[str, str]:
    checked_lang = _validate_lang(lang)
    sec = TRANSLATIONS[checked_lang].get(section)
    if not isinstance(sec, dict):
        raise KeyError(f"Missing translation section {section!r} for language {checked_lang!r}")
    return {k: str(v) for k, v in sec.items()}


def material_label(lang: Lang, material: ContactMaterial) -> str:
    """Return localized display label for a ContactMaterial."""
    checked_lang = _validate_lang(lang)
    return material.name_ro if checked_lang == "ro" else material.name_en


def material_source_label(lang: Lang, material: ContactMaterial) -> str:
    """Return localized display label for a ContactMaterial's parameter source."""
    key = (
        "common.material_source_pdf"
        if material.source == "PDF Tab. 2.1"
        else "common.material_source_ref"
    )
    return t(lang, key)


def surface_label(lang: Lang, surface: SurfaceCondition) -> str:
    """Return localized display label for a SurfaceCondition."""
    return t(lang, f"surfaces.{surface}")


def direction_label(lang: Lang, direction: ForceDirection) -> str:
    """Return localized display label for a ForceDirection."""
    return t(lang, f"directions.{direction}")


def status_label(lang: Lang, status: ThermalStatus) -> str:
    """Return localized display label for a ThermalStatus."""
    return t(lang, f"statuses.{status}")


def plot_labels(lang: Lang) -> dict[str, str]:
    """Return all localized Plotly chart titles, axis labels, and trace names."""
    return _section_dict(lang, "plots")


def export_headers(lang: Lang) -> dict[str, str]:
    """Return localized column headers keyed by MeasurementRecord canonical field names."""
    return _section_dict(lang, "exports")


def report_labels(lang: Lang) -> dict[str, str]:
    """Return all localized headings and labels for Excel lab reports."""
    return _section_dict(lang, "report")


def schematic_labels(lang: Lang) -> dict[str, str]:
    """Return all localized labels for the animated SVG contact schematic."""
    return _section_dict(lang, "schematic")


def ui_labels(lang: Lang) -> dict[str, str]:
    """Return all localized UI labels for controls, KPIs, tabs, and student lab mode."""
    return _section_dict(lang, "ui")


__all__ = [
    "Lang",
    "TRANSLATIONS",
    "direction_label",
    "export_headers",
    "material_label",
    "material_source_label",
    "plot_labels",
    "report_labels",
    "schematic_labels",
    "status_label",
    "surface_label",
    "t",
    "ui_labels",
]
