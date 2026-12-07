"""Bilingual laboratory guide, stand hardware specs, and student verification questions for EE-L4."""

from __future__ import annotations

from dataclasses import dataclass

from contact_lab.i18n import Lang


@dataclass(frozen=True)
class LabStep:
    """Single procedural step in the L4 virtual laboratory guide."""

    number: int
    title: str
    instruction: str
    stand_note: str


@dataclass(frozen=True)
class StudentQuestion:
    """Verification question with hint and concise answer key for students."""

    number: int
    topic: str
    question: str
    hint: str
    answer_key: str


@dataclass(frozen=True)
class LabGuideContent:
    """Complete localized laboratory guide grounded in EE-L4 PDF §4 and Fig. 6–7."""

    title: str
    objective: str
    hardware_specs: tuple[str, ...]
    theory_highlights: tuple[str, ...]
    steps: tuple[LabStep, ...]
    questions: tuple[StudentQuestion, ...]


_GUIDE_RO = LabGuideContent(
    title="L4. Studiul contactelor electrice — Îndrumar de laborator",
    objective=(
        "Determinarea experimentală (pe standul virtual) a dependenței rezistenței de contact Rc "
        "de mărimea forței de apăsare Fc la creșterea, respectiv la scăderea acesteia (curba de histerezis), "
        "precum și evaluarea căderii de tensiune Uc, a puterii disipate Pc și a solicitării termice θc "
        "pentru diferite materiale și stări ale suprafeței de contact."
    ),
    hardware_specs=(
        "Sursă de curent de încercare: transformator coborâtor 220 V / 6 V / 300 W cu reglaj al curentului.",
        "Traductor de curent: domeniu 0–50 A (amplificator/convertor 50 mV / 5 Vcc) pe panoul de control.",
        "Sistem mecanic de apăsare: filet micrometric, arc elicoidal și traductor de forță 0–500 N (4–20 mA).",
        "Traductoare de temperatură: termorezistență PT100 și 3 termocupluri pe calea de curent / contact.",
        "Sistem de răcire: grup de ventilare (ventilator 220 Vca / 12 Vcc) pentru regimul de convecție forțată.",
        "Achiziție de date: interfață USB către calculator cu frecvență implicită de eșantionare 5 Hz.",
    ),
    theory_highlights=(
        "Aria reală de contact: Ac = Fc / (ξ·H) = n·π·a², cu ξ = 0,45 și raza micropunctului punctiform a = √(Fc / (π·H)).",
        "Rezistența de contact: Rc(Fc) = Rs + Rp = c·Fc^(-0,6) + e_eff·Fc^(-1), unde Rpo,ref = 10⁻¹² Ω·m².",
        "Histerezisul forței: la descărcare Rc↓(Fc) < Rc↑(Fc) datorită deformației plastice parțial păstrate a micropunctelor.",
        "Relația Kohlrausch: Tc = √(Uc² / (4·L) + Tp²), cu L = 2,4·10⁻⁸ (V/K)² și Uc = Rc·I.",
        "Criterii termice: în regim permanent se admit ΔT = Tc − Tp ≤ 5…10 K și θc = Tc − 273,15 ≤ θad,c.",
    ),
    steps=(
        LabStep(
            number=1,
            title="Alimentarea și inițializarea standului",
            instruction=(
                "Verificați activarea ventilatorului de răcire și selectați domeniul standard al standului "
                "(0–50 A), temperatura ambiantă θp = 20 °C și frecvența implicită de achiziție de 5 Hz."
            ),
            stand_note="Corespondent panou fizic: pornire calculator, cuplare buton «Rețea», confirmare bec «Verde» și apăsare «Start».",
        ),
        LabStep(
            number=2,
            title="Selectarea materialului și a stării suprafeței",
            instruction=(
                "Alegeți perechea de contacte (de ex. Cupru neoxidat sau Argint) și porniți cu "
                "suprafață «Curată (neoxidată)» pentru a observa valorile de referință ale constantelor c și e."
            ),
            stand_note="Contactele de test (Fix și Mobil) permit compararea directă a tuturor celor 7 materiale disponibile (inclusiv Alamă CuZn37).",
        ),
        LabStep(
            number=3,
            title="Reglarea curentului de încercare I",
            instruction=(
                "Fixați curentul electric de încercare în intervalul 20–45 A (de ex. I = 25 A sau 40 A) și "
                "observați în schema animată intensificarea liniilor de curent și a căderii de tensiune Uc."
            ),
            stand_note="Pe standul real, curentul se ajustează din butonul «roșu» al panoului sau din aplicația de achiziție.",
        ),
        LabStep(
            number=4,
            title="Ridicarea ramurii ascendente Rc↑(Fc)",
            instruction=(
                "Cu sensul setat pe «Creștere forță (↑)», variați forța Fc de la 5 N spre 500 N în trepte "
                "(ex. 10, 25, 50, 100, 200, 350, 500 N) și înregistrați fiecare punct în tabelul de măsurători."
            ),
            stand_note="Observați scăderea pronunțată a lui Uc și a rezistenței Rc la primele trepte de strângere cu tija micrometrică.",
        ),
        LabStep(
            number=5,
            title="Evidențierea histerezisului pe ramura descendentă Rc↓(Fc)",
            instruction=(
                "Comutați sensul pe «Scădere forță (↓)» cu Fc,max = 500 N (sau folosiți «Înregistrează buclă histerezis») "
                "și reduceți forța înapoi spre 10 N. Comparați valorile Rc↓ cu Rc↑ la aceleași valori Fc."
            ),
            stand_note="Evidențiază bucla de histerezis mecanic: Rc↓ rămâne sub Rc↑ pe tot intervalul Fc < Fc,max.",
        ),
        LabStep(
            number=6,
            title="Studiul oxidării și al regimului termic",
            instruction=(
                "Comutați starea suprafeței pe «Oxidată» sau «Puternic oxidată» și dezactivați ventilatorul. "
                "Urmăriți graficele Uc(I) și T(t) pentru a identifica depășirea pragului ΔT = 10 K sau a limitei θad,c."
            ),
            stand_note="Repetați pentru Argint (Ag) vs. Cupru (Cu) vs. Aluminiu (Al) pentru a compara influența peliculei Rp.",
        ),
        LabStep(
            number=7,
            title="Exportul datelor și redactarea concluziilor",
            instruction=(
                "Completați observațiile în zona dedicată și descărcați setul de date în format CSV (.csv), "
                "respectiv raportul complet al lucrării (.md / .html) pentru interpretarea rezultatelor."
            ),
            stand_note="Echivalentul preluării fișierului .txt din folderul Test după apăsarea butonului «Stop».",
        ),
    ),
    questions=(
        StudentQuestion(
            number=1,
            topic="Stricțiune vs. peliculă",
            question="Cum variază componenta de stricțiune Rs și componenta peliculară Rp în funcție de forța de apăsare Fc și care dintre ele domină la forțe mici pe suprafețe oxidate?",
            hint="Analizați exponenții din expresia rezistenței de contact: Rs ~ Fc^(-0,6) și Rp ~ Fc^(-1).",
            answer_key="Rs scade proporțional cu Fc^(-0,6), iar Rp scade mai rapid, proporțional cu Fc^(-1). La forțe mici și pe suprafețe oxidate (e_eff mare), termenul pelicular Rp domină rezistența totală Rc.",
        ),
        StudentQuestion(
            number=2,
            topic="Histerezisul rezistenței de contact",
            question="De ce la scăderea forței de apăsare (ramura descendentă) rezistența de contact Rc↓ este mai mică decât la creșterea forței Rc↑ pentru aceeași valoare Fc < Fc,max?",
            hint="Luați în considerare limita de elasticitate și deformația plastică a microasperităților la apăsare.",
            answer_key="În timpul creșterii forței până la Fc,max, vârfurile de contact depășesc limita de elasticitate și se deformează plastic, crescând ireversibil numărul n și aria micropunctelor. La descărcare, această arie mărită se păstrează parțial, menținând Rc↓ < Rc↑.",
        ),
        StudentQuestion(
            number=3,
            topic="Influența oxidării și alegerea materialului",
            question="De ce Argintul (Ag) și Cuprul argintat (Cu–Ag) își păstrează o rezistență de contact redusă în medii oxidante comparativ cu Cuprul neoxidat sau Aluminiul?",
            hint="Comparați factorii de peliculă și proprietățile oxizilor formați la suprafață.",
            answer_key="Aluminiul formează rapid o peliculă de Al₂O₃ foarte dură și izolantă, iar Cu formează oxizi cu rezistivitate ridicată. Oxizii/sulfurile de Ag sunt mult mai subțiri sau ușor străpunși electric/mecanic, menținând Rp scăzut.",
        ),
        StudentQuestion(
            number=4,
            topic="Încălzirea Kohlrausch",
            question="Conform relației Kohlrausch, de ce temperatura contactului Tc poate fi determinată direct prin măsurarea căderii de tensiune Uc, fără a cunoaște geometria exactă a micropunctelor?",
            hint="Verificați mărimile care apar în Tc = √(Uc²/(4L) + Tp²).",
            answer_key="Deoarece fluxurile de curent și de căldură urmează aceleași linii de stricțiune, raportul dintre rezistența electrică și cea termică este fixat de legea Wiedemann–Franz (cifra Lorenz L = 2,4·10⁻⁸ (V/K)²), astfel încât Tc depinde exclusiv de Uc și Tp.",
        ),
        StudentQuestion(
            number=5,
            topic="Criterii termice și răcire forțată",
            question="Cum influențează ventilatorul de răcire evoluția T(t) și ce diferență există între criteriul ΔT ≤ 10 K și temperatura admisibilă de lungă durată θad,c?",
            hint="Observați constanta de timp τth (ventilator pornit vs. oprit) și valoarea θad,c specifică fiecărui material.",
            answer_key="Ventilatorul reduce constanta de timp termică (τth = 12 s față de 35 s în convecție naturală), accelerând stabilizarea regimului tranzitoriu. ΔT ≤ 5…10 K este criteriul orientativ de încălzire redusă în regim permanent, iar θc ≤ θad,c este limita absolută admisibilă a materialului (ex. 85 °C la Al, 115 °C la Ag).",
        ),
        StudentQuestion(
            number=6,
            topic="Aplicații industriale și electroeroziune",
            question="În ce aplicații este preferat contactul sinterizat Cu–W sau Cu cositorit (Cu–Sn), deși Cu–W are o rezistență de contact mai mare?",
            hint="Corelați duritatea H, temperatura admisibilă θad,c și rezistența la electroeroziune produsă de arcul electric.",
            answer_key="Cu–W combină conductivitatea cuprului cu duritatea mare (1400 MPa) și rezistența la eroziune prin arc electric a wolframului, fiind ideal pentru contacte de rupere/comutație. Cu–Sn are duritate redusă (120 MPa), oferind rezistență mică la contacte fixe/îmbinări la cost redus.",
        ),
    ),
)

_GUIDE_EN = LabGuideContent(
    title="L4. Study of Electrical Contacts — Laboratory Guide",
    objective=(
        "Experimental determination (on the virtual test stand) of the dependence of contact resistance Rc "
        "on contact force Fc during force increase and decrease (hysteresis loop), together with evaluation "
        "of contact voltage drop Uc, dissipated Joule power Pc, and contact temperature θc across materials "
        "and surface oxidation conditions."
    ),
    hardware_specs=(
        "Test power supply: step-down transformer 220 V / 6 V / 300 W with adjustable load current.",
        "Current transducer: 0–50 A range (50 mV / 5 Vdc amplifier/converter) on the control cabinet.",
        "Mechanical loading assembly: micrometric screw, helical spring, and 0–500 N force transducer (4–20 mA).",
        "Temperature instrumentation: PT100 resistance sensor and 3 thermocouples along the contact path.",
        "Cooling system: forced-air cooling fan unit (220 Vac / 12 Vdc) for transient thermal control.",
        "Data acquisition: USB PC interface operating at a default sampling frequency of 5 Hz.",
    ),
    theory_highlights=(
        "Real contact area: Ac = Fc / (ξ·H) = n·π·a², with ξ = 0.45 and single-spot radius a = √(Fc / (π·H)).",
        "Contact resistance: Rc(Fc) = Rs + Rp = c·Fc^(-0.6) + e_eff·Fc^(-1), baseline Rpo,ref = 10⁻¹² Ω·m².",
        "Force hysteresis: during unloading Rc↓(Fc) < Rc↑(Fc) due to retained plastic deformation of micro-asperities.",
        "Kohlrausch relation: Tc = √(Uc² / (4·L) + Tp²), with L = 2.4×10⁻⁸ (V/K)² and Uc = Rc·I.",
        "Thermal limits: steady-state guidelines require ΔT = Tc − Tp ≤ 5–10 K and θc = Tc − 273.15 ≤ θad,c.",
    ),
    steps=(
        LabStep(
            number=1,
            title="Power-up and Stand Initialization",
            instruction=(
                "Verify that the cooling fan is enabled, select the standard 0–50 A lab stand range, "
                "set bulk/ambient temperature θp = 20 °C, and use the default 5 Hz acquisition baseline."
            ),
            stand_note="Hardware equivalent: boot PC, engage 'Mains' switch, wait for the green indicator, and press 'Start'.",
        ),
        LabStep(
            number=2,
            title="Material and Surface Condition Selection",
            instruction=(
                "Choose a contact pair (e.g., Unoxidized Copper or Silver) and start with "
                "'Clean (unoxidized)' surface condition to inspect the reference constants c and e."
            ),
            stand_note="Fixed and moving test electrodes allow direct comparison of all 7 available contact materials (including Brass CuZn37).",
        ),
        LabStep(
            number=3,
            title="Setting Test Current I",
            instruction=(
                "Adjust electric current I between 20 A and 45 A (e.g., I = 25 A or 40 A) and observe the "
                "animated constriction streamlines, current pulse velocity, and voltage drop Uc."
            ),
            stand_note="On the physical stand, current is adjusted via the red panel knob or software control.",
        ),
        LabStep(
            number=4,
            title="Recording the Ascending Curve Rc↑(Fc)",
            instruction=(
                "With direction set to 'Increasing force (↑)', step Fc from 5 N up to 500 N "
                "(e.g., 10, 25, 50, 100, 200, 350, 500 N) and record each operating point into the table."
            ),
            stand_note="Notice the steep drop in Uc and Rc during initial tightening of the micrometric screw.",
        ),
        LabStep(
            number=5,
            title="Capturing Hysteresis on the Descending Curve Rc↓(Fc)",
            instruction=(
                "Switch direction to 'Decreasing force (↓)' with Fc,max = 500 N (or click 'Record hysteresis loop') "
                "and unload back toward 10 N. Compare Rc↓ against Rc↑ at matching force levels."
            ),
            stand_note="Demonstrates the mechanical hysteresis loop directly: Rc↓ remains strictly below Rc↑ for all Fc < Fc,max.",
        ),
        LabStep(
            number=6,
            title="Investigating Surface Oxidation and Thermal Stress",
            instruction=(
                "Switch surface condition to 'Oxidized' or 'Severely oxidized' and toggle the cooling fan OFF. "
                "Inspect Uc(I) and T(t) to observe where ΔT > 10 K or θc > θad,c occurs."
            ),
            stand_note="Compare Silver (Ag), Copper (Cu), and Aluminum (Al) to see the impact of film resistance Rp.",
        ),
        LabStep(
            number=7,
            title="Exporting Measurements and Lab Report",
            instruction=(
                "Enter your analytical notes in the student observations box and export the recorded table "
                "as CSV (.csv) along with the full lab report (.md / .html)."
            ),
            stand_note="Mirrors exporting the recorded .txt data from the Test folder after pressing 'Stop'.",
        ),
    ),
    questions=(
        StudentQuestion(
            number=1,
            topic="Constriction vs. Film Resistance",
            question="How do constriction resistance Rs and film resistance Rp scale with contact force Fc, and which component dominates at low force on oxidized contacts?",
            hint="Inspect the exponents in the contact resistance formula: Rs ~ Fc^(-0.6) versus Rp ~ Fc^(-1).",
            answer_key="Rs decreases as Fc^(-0.6) while Rp decreases faster as Fc^(-1). At low force and on oxidized surfaces (high e_eff), film resistance Rp dominates total contact resistance Rc.",
        ),
        StudentQuestion(
            number=2,
            topic="Contact Resistance Hysteresis",
            question="Why does contact resistance remain lower during unloading (Rc↓ < Rc↑) than during initial loading at the same force Fc < Fc,max?",
            hint="Consider elastic vs. plastic deformation of micro-asperities under contact load.",
            answer_key="During loading up to Fc,max, micro-asperities exceed their elastic limit and deform plastically, permanently increasing the active spot count n and real area. Upon unloading, part of this enlarged area persists, keeping Rc↓ < Rc↑.",
        ),
        StudentQuestion(
            number=3,
            topic="Oxidation & Material Selection",
            question="Why do Silver (Ag) and Silver-plated Copper (Cu–Ag) maintain low contact resistance under oxidation compared to bare Copper or Aluminum?",
            hint="Compare the surface film factors and electrical properties of Al₂O₃, Cu₂O/CuO, and Ag tarnish films.",
            answer_key="Aluminum rapidly forms a hard, insulating Al₂O₃ layer and Copper develops resistive oxides. Silver films are thin and easily fractured/tunneled, keeping Rp small.",
        ),
        StudentQuestion(
            number=4,
            topic="Kohlrausch Heating Law",
            question="According to Kohlrausch's equation, why can the contact hot-spot temperature Tc be inferred solely from the voltage drop Uc without knowing micro-spot geometry?",
            hint="Look at the quantities inside Tc = √(Uc²/(4L) + Tp²).",
            answer_key="Because electrical current and heat flow share the exact same constriction paths, the Wiedemann–Franz law fixes their ratio via the Lorenz number L = 2.4×10⁻⁸ (V/K)², making Tc depend only on Uc and bulk temperature Tp.",
        ),
        StudentQuestion(
            number=5,
            topic="Thermal Limits & Forced Cooling",
            question="How does the cooling fan affect the thermal transient T(t), and how do the ΔT ≤ 10 K guideline and long-term admissible temperature limit θad,c differ?",
            hint="Compare τth with fan ON vs. OFF and check the material-specific θad,c values.",
            answer_key="Forced ventilation reduces the thermal time constant (τth = 12 s vs. 35 s for natural convection), reaching steady state faster. ΔT ≤ 5–10 K is the standard steady-state temperature-rise guideline, whereas θc ≤ θad,c is the material's absolute long-term temperature limit (e.g., 85 °C for Al, 115 °C for Ag).",
        ),
        StudentQuestion(
            number=6,
            topic="Industrial Applications & Electroerosion",
            question="Why are sintered Cu–W or tinned Copper (Cu–Sn) selected in practice even though Cu–W exhibits a higher baseline contact resistance?",
            hint="Relate hardness H, admissible temperature θad,c, and arc-erosion endurance.",
            answer_key="Cu–W pairs copper's conductivity with tungsten's high hardness (1400 MPa) and superior arc-erosion endurance for switching/arcing contacts. Cu–Sn has low hardness (120 MPa), yielding large real area and low resistance in bolted/fixed joints.",
        ),
    ),
)


def get_lab_guide(lang: Lang) -> LabGuideContent:
    """Return the complete localized L4 laboratory guide for 'ro' or 'en'."""
    if lang == "ro":
        return _GUIDE_RO
    if lang == "en":
        return _GUIDE_EN
    raise ValueError(f"Unsupported language: {lang!r}. Expected 'ro' or 'en'.")


__all__ = [
    "LabGuideContent",
    "LabStep",
    "StudentQuestion",
    "get_lab_guide",
]
