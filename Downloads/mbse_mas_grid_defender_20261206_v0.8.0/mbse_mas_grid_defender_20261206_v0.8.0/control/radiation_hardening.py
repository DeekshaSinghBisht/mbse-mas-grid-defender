#!/usr/bin/env python3
"""
Radiation Hardening Analysis for Space-Applied Quantum & Classical Electronics.

Analyzes radiation effects on the MBSE grid defender's quantum and classical
components when deployed on space assets (satellites, CubeSats, space stations).

Radiation environments analyzed:
- LEO (Low Earth Orbit): ~400-2000 km, trapped protons/electrons, solar particle events
- GEO (Geostationary): ~35,786 km, higher proton flux, deep charging
- Deep space: galactic cosmic rays (GCR), solar particle events (SPE)

Radiation effects modeled:
- TID (Total Ionizing Dose): cumulative damage, parameter drift
- SEE (Single Event Effects): SEU (bit flips), SEL (latch-up), SEB (burnout)
- Displacement damage: lattice defects, increased dark current in photodetectors

Quantum-specific concerns:
- Qubit decoherence from ionizing radiation
- Superconductor quasiparticle generation
- Control electronics SEU causing gate errors

Honest limitations:
- Analysis is analytical/empirical, not based on actual space radiation testing.
- No radiation test facility data; coefficients from published literature.
- Mission-specific shielding, orbit, and solar cycle not modeled.
- Quantum hardware radiation sensitivity is an active research area.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Radiation environment reference levels (annualized dose, behind typical
# spacecraft aluminum shielding ~2-5 mm equivalent)
# ---------------------------------------------------------------------------

@dataclass
class RadiationEnvironment:
    name: str
    altitude_km: float
    tid_krad_year: float  # kilo-rad (Si) per year behind shielding
    proton_flux_cm2_s: float  # >10 MeV protons
    electron_flux_cm2_s: float  # >1 MeV electrons
    gcr_flux_cm2_s: float  # galactic cosmic rays
    spe_probability: float  # annual probability of major solar particle event


LEO_ISS = RadiationEnvironment(
    name="LEO_ISS",
    altitude_km=400.0,
    tid_krad_year=5.0,
    proton_flux_cm2_s=1e3,
    electron_flux_cm2_s=1e4,
    gcr_flux_cm2_s=1e2,
    spe_probability=0.3,
)

LEO_SSO = RadiationEnvironment(
    name="LEO_SSO",
    altitude_km=550.0,
    tid_krad_year=15.0,
    proton_flux_cm2_s=5e3,
    electron_flux_cm2_s=5e4,
    gcr_flux_cm2_s=2e2,
    spe_probability=0.5,
)

GEO = RadiationEnvironment(
    name="GEO",
    altitude_km=35786.0,
    tid_krad_year=50.0,
    proton_flux_cm2_s=1e4,
    electron_flux_cm2_s=1e5,
    gcr_flux_cm2_s=3e2,
    spe_probability=0.8,
)

DEEP_SPACE = RadiationEnvironment(
    name="DEEP_SPACE",
    altitude_km=0.0,
    tid_krad_year=100.0,
    proton_flux_cm2_s=2e4,
    electron_flux_cm2_s=1e4,
    gcr_flux_cm2_s=1e3,
    spe_probability=1.0,
)


# ---------------------------------------------------------------------------
# Component radiation tolerance reference values
# ---------------------------------------------------------------------------

@dataclass
class ComponentTolerance:
    name: str
    tid_tolerance_krad: float  # TID failure threshold
    see_upset_rate_per_day: float  # SEU events per device-day at reference flux
    latchup_threshold_let: float  # LET threshold for latch-up (MeV-cm^2/mg)
    burnout_threshold_let: float  # LET threshold for burnout
    notes: str = ""


# Classical electronics (typical COTS rad-hard / rad-tolerant values)
CLASSICAL_COTS = ComponentTolerance(
    name="Classical_COTS",
    tid_tolerance_krad=5.0,
    see_upset_rate_per_day=1e-3,
    latchup_threshold_let=25.0,
    burnout_threshold_let=60.0,
    notes="Commercial off-the-shelf; needs shielding for space",
)

CLASSICAL_RAD_HARD = ComponentTolerance(
    name="Classical_RadHard",
    tid_tolerance_krad=100.0,
    see_upset_rate_per_day=1e-6,
    latchup_threshold_let=80.0,
    burnout_threshold_let=120.0,
    notes="Radiation-hardened microcontroller/FPGA",
)

# Quantum components (control electronics + qubit systems)
QUANTUM_CONTROL_CLASSICAL = ComponentTolerance(
    name="Quantum_Control_Classical",
    tid_tolerance_krad=10.0,
    see_upset_rate_per_day=1e-4,
    latchup_threshold_let=30.0,
    burnout_threshold_let=70.0,
    notes="Classical control electronics for quantum device",
)

QUANTUM_PROCESSOR = ComponentTolerance(
    name="Quantum_Processor",
    tid_tolerance_krad=1.0,
    see_upset_rate_per_day=1e-1,  # qubits are extremely radiation-sensitive
    latchup_threshold_let=5.0,
    burnout_threshold_let=10.0,
    notes="Qubits and cryogenic control; high radiation sensitivity",
)


@dataclass
class RadiationEffectAssessment:
    component: str
    environment: str
    mission_years: float
    estimated_tid_krad: float
    tid_failure_risk: str  # "LOW", "MODERATE", "HIGH", "CRITICAL"
    see_events_per_mission: float
    see_risk: str
    recommended_hardening: list[str]
    quantum_specific: list[str] = field(default_factory=list)


def assess_component(
    component: ComponentTolerance,
    env: RadiationEnvironment,
    mission_years: float,
    shielding_mm_al: float = 3.0,
) -> RadiationEffectAssessment:
    """Assess radiation effects on a component in a given environment.

    Simple analytical model:
    - TID scales linearly with time and environment flux, reduced by shielding
    - SEE rate scales with proton/GCR flux and mission duration
    - Shielding reduces dose approximately exponentially (simplified)
    """
    # Shielding factor: exponential attenuation (simplified)
    # 3 mm Al reduces dose by ~30%; each additional mm adds ~10% reduction
    shielding_factor = max(0.3, 1.0 - 0.1 * shielding_mm_al)

    estimated_tid = env.tid_krad_year * mission_years * shielding_factor

    # TID risk classification
    tid_ratio = estimated_tid / component.tid_tolerance_krad
    if tid_ratio < 0.3:
        tid_risk = "LOW"
    elif tid_ratio < 0.7:
        tid_risk = "MODERATE"
    elif tid_ratio < 1.0:
        tid_risk = "HIGH"
    else:
        tid_risk = "CRITICAL"

    # SEE events: rate scales with environment flux relative to reference
    flux_factor = max(
        env.proton_flux_cm2_s,
        env.gcr_flux_cm2_s,
    ) / 1e3  # reference flux
    see_events = (
        component.see_upset_rate_per_day * 365.0 * mission_years * flux_factor
    )

    if see_events < 0.01:
        see_risk = "LOW"
    elif see_events < 0.1:
        see_risk = "MODERATE"
    elif see_events < 1.0:
        see_risk = "HIGH"
    else:
        see_risk = "CRITICAL"

    # Recommended hardening
    hardening = []
    if tid_risk in ("HIGH", "CRITICAL"):
        hardening.append("Increase aluminum shielding to 5-10 mm equivalent")
        hardening.append("Use radiation-hardened components (TID > 100 krad)")
    if see_risk in ("HIGH", "CRITICAL"):
        hardening.append("Implement EDAC (error detection and correction) memory")
        hardening.append("Use triple modular redundancy (TMR) for logic")
        hardening.append("Latch-up current limiters and watchdog timers")
    if not hardening:
        hardening.append("Standard COTS acceptable for short missions")

    quantum_specific = []
    if "Quantum" in component.name:
        quantum_specific.extend(
            [
                "Shield qubits with high-Z material (Pb, W) for gamma attenuation",
                "Operate quantum processor at cryogenic temp (reduces thermal noise)",
                "Implement quantum error correction (surface code) for radiation-induced errors",
                "Use dynamical decoupling to mitigate quasiparticle bursts",
                "Place quantum processor in deepest shielded section of spacecraft",
            ]
        )
    else:
        quantum_specific.extend(
            [
                "Use rad-hard microcontroller for control loop",
                "Implement watchdog timer and safe-mode on SEU detection",
                "Store critical parameters in radiation-tolerant memory (FeRAM/MRAM)",
            ]
        )

    return RadiationEffectAssessment(
        component=component.name,
        environment=env.name,
        mission_years=mission_years,
        estimated_tid_krad=round(estimated_tid, 2),
        tid_failure_risk=tid_risk,
        see_events_per_mission=round(see_events, 4),
        see_risk=see_risk,
        recommended_hardening=hardening,
        quantum_specific=quantum_specific,
    )


def assess_full_system(
    env: RadiationEnvironment,
    mission_years: float,
    shielding_mm_al: float = 3.0,
) -> list[RadiationEffectAssessment]:
    """Assess all MBSE components in a given space environment."""
    components = [
        CLASSICAL_COTS,
        CLASSICAL_RAD_HARD,
        QUANTUM_CONTROL_CLASSICAL,
        QUANTUM_PROCESSOR,
    ]
    return [assess_component(c, env, mission_years, shielding_mm_al)
            for c in components]


def generate_radiation_report(
    assessments: list[RadiationEffectAssessment],
) -> str:
    """Generate a human-readable radiation hardening report."""
    lines = []
    lines.append("=" * 70)
    lines.append("RADIATION HARDENING ANALYSIS — MBSE GRID DEFENDER SPACE ASSETS")
    lines.append("=" * 70)
    lines.append("")

    for a in assessments:
        lines.append(f"Component: {a.component}")
        lines.append(f"Environment: {a.environment}")
        lines.append(f"Mission duration: {a.mission_years} years")
        lines.append(f"Estimated TID: {a.estimated_tid_krad} krad (Si)")
        lines.append(f"TID failure risk: {a.tid_failure_risk}")
        lines.append(f"SEE events per mission: {a.see_events_per_mission}")
        lines.append(f"SEE risk: {a.see_risk}")
        lines.append("")
        lines.append("Recommended hardening:")
        for h in a.recommended_hardening:
            lines.append(f"  - {h}")
        if a.quantum_specific:
            lines.append("Quantum-specific considerations:")
            for q in a.quantum_specific:
                lines.append(f"  - {q}")
        lines.append("-" * 70)
        lines.append("")

    lines.append("Honest limitations:")
    lines.append("- Analytical model only; no actual space radiation testing performed.")
    lines.append("- Radiation coefficients from published literature, not measured.")
    lines.append("- Quantum hardware radiation sensitivity is an active research area.")
    lines.append("- Mission-specific shielding, orbit, and solar cycle not fully modeled.")
    lines.append("=" * 70)

    return "\n".join(lines)


def main() -> int:
    print("Radiation Hardening Analysis — MBSE Grid Defender Space Assets")
    print("=" * 70)

    environments = [LEO_ISS, LEO_SSO, GEO, DEEP_SPACE]
    mission_years = 3.0
    shielding_mm_al = 3.0

    all_assessments: list[RadiationEffectAssessment] = []

    for env in environments:
        print(f"\n{'=' * 70}")
        print(f"Environment: {env.name} ({env.altitude_km} km altitude)")
        print(f"TID: {env.tid_krad_year} krad/year | Proton flux: {env.proton_flux_cm2_s:.0e} /cm^2/s")
        print(f"{'=' * 70}")

        assessments = assess_full_system(env, mission_years, shielding_mm_al)
        all_assessments.extend(assessments)

        for a in assessments:
            print(f"\n  Component: {a.component}")
            print(f"    TID risk: {a.tid_failure_risk} (est. {a.estimated_tid_krad} krad over {mission_years} yr)")
            print(f"    SEE risk: {a.see_risk} ({a.see_events_per_mission:.4f} events/mission)")
            for h in a.recommended_hardening[:3]:
                print(f"    - {h}")

    # Save results
    out_dir = Path("results/radiation_hardening")
    out_dir.mkdir(parents=True, exist_ok=True)

    out_data = []
    for a in all_assessments:
        out_data.append({
            "component": a.component,
            "environment": a.environment,
            "mission_years": a.mission_years,
            "estimated_tid_krad": a.estimated_tid_krad,
            "tid_failure_risk": a.tid_failure_risk,
            "see_events_per_mission": a.see_events_per_mission,
            "see_risk": a.see_risk,
            "recommended_hardening": a.recommended_hardening,
            "quantum_specific": a.quantum_specific,
        })

    with open(out_dir / "radiation_assessment.json", "w", encoding="utf-8") as fh:
        json.dump(out_data, fh, indent=2)

    print(f"\n\nFull report saved to {out_dir / 'radiation_assessment.json'}")

    # Print summary report
    report = generate_radiation_report(all_assessments)
    print(report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
