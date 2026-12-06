"""IEEE 33-bus radial distribution feeder case data.

PROVENANCE
----------
The bus, branch and load values below are the widely published IEEE 33-bus
radial distribution test feeder data attributed to:

  M. E. Baran and F. F. Wu, "Network reconfiguration in distribution systems
  for loss reduction and load balancing," IEEE Trans. Power Delivery, vol. 4,
  no. 2, pp. 1401-1407, Apr. 1989. (33-bus / 12.66 kV system.)

TRANSCRIPTION NOTE (data variants exist)
----------------------------------------
Public transcriptions of this test case differ in places (notably branch 7-8
R/X and the load split at buses 15-22). This file uses the variant that
reproduces the canonical published base-case results reported across the
literature:

  - Total load:            3715 kW / 2300 kVAr
  - Minimum voltage:       0.9131 pu at bus 18
  - Total active loss:     ~202.67 kW

(An alternative transcription with branch 7-8 = (1.7114, 1.2351) ohm instead
yields Vmin = 0.9038 pu and 211.0 kW losses; that variant is NOT used here.)
Buses 19-33 hang off laterals from buses 2, 3 and 6 - NOT in a chain after
bus 18. These choices are documented in docs/device_model.md.

This file transcribes that published academic test case. It is NOT a model of
any specific physical utility feeder, and agreement of solvers on this data
does not validate any real grid.

UNITS AND BASES
---------------
- Nominal line-to-line base voltage: V_base = 12.66 kV
- Base power (3-phase):              S_base = 10 MVA
- Z_base = V_base^2 / S_base = 16.02756 ohm
- I_base = S_base / (sqrt(3) * V_base) = 455.65 A
- Branch R, X are given in ohm (series impedance, single value per branch).
- Loads are given in kW (P) and kVAr (Q), consumption convention (P>0 draws
  power from the network), converted to per-unit by dividing by 10 MVA.
- Bus 1 is the slack (substation) bus, held at 1.0 pu, angle 0.

SIGN CONVENTIONS
----------------
- Per-unit complex load S = P_pu + j*Q_pu with P_pu > 0 meaning consumption.
- Reactive compensation that INJECTS reactive power into the grid is modeled
  as a reduction of bus Q consumption: Q_net = Q_load - Q_injected.
"""

from __future__ import annotations

from dataclasses import dataclass

V_BASE_KV = 12.66
S_BASE_MVA = 10.0
Z_BASE_OHM = (V_BASE_KV ** 2) / S_BASE_MVA  # 16.02756 ohm
I_BASE_A = (S_BASE_MVA * 1e6) / (3 ** 0.5 * V_BASE_KV * 1e3)  # 455.65 A

# Branch data: (from_bus, to_bus, R_ohm, X_ohm). Topology: main feeder 1->18;
# laterals 2->19->20->21->22, 3->23->24->25, 6->26->27->...->33.
# Variant that reproduces Vmin=0.9131 pu @ bus 18 and Ploss=202.67 kW.
_BRANCHES: list[tuple[int, int, float, float]] = [
    (1, 2, 0.0922, 0.0477),
    (2, 3, 0.4930, 0.2511),
    (3, 4, 0.3660, 0.1864),
    (4, 5, 0.3811, 0.1941),
    (5, 6, 0.8190, 0.7070),
    (6, 7, 0.1872, 0.6188),
    (7, 8, 0.7114, 0.2351),
    (8, 9, 1.0300, 0.7400),
    (9, 10, 1.0400, 0.7400),
    (10, 11, 0.1966, 0.0650),
    (11, 12, 0.3744, 0.1238),
    (12, 13, 1.4680, 1.1550),
    (13, 14, 0.5416, 0.7129),
    (14, 15, 0.5910, 0.5260),
    (15, 16, 0.7463, 0.5450),
    (16, 17, 1.2890, 1.7210),
    (17, 18, 0.7320, 0.5740),
    (2, 19, 0.1640, 0.1565),
    (19, 20, 1.5042, 1.3554),
    (20, 21, 0.4095, 0.4784),
    (21, 22, 0.7089, 0.9373),
    (3, 23, 0.4512, 0.3083),
    (23, 24, 0.8980, 0.7091),
    (24, 25, 0.8960, 0.7011),
    (6, 26, 0.2030, 0.1034),
    (26, 27, 0.2842, 0.1447),
    (27, 28, 1.0590, 0.9337),
    (28, 29, 0.8042, 0.7006),
    (29, 30, 0.5075, 0.2585),
    (30, 31, 0.9744, 0.9630),
    (31, 32, 0.3105, 0.3619),
    (32, 33, 0.3410, 0.5302),
]

# Load data: bus -> (P_kW, Q_kVAr), sums to the canonical 3715 kW / 2300 kVAr.
_LOADS_KW_KVAR: dict[int, tuple[float, float]] = {
    2: (100.0, 60.0),
    3: (90.0, 40.0),
    4: (120.0, 80.0),
    5: (60.0, 30.0),
    6: (60.0, 20.0),
    7: (200.0, 100.0),
    8: (200.0, 100.0),
    9: (60.0, 20.0),
    10: (60.0, 20.0),
    11: (45.0, 30.0),
    12: (60.0, 35.0),
    13: (60.0, 35.0),
    14: (120.0, 80.0),
    15: (60.0, 10.0),
    16: (60.0, 20.0),
    17: (60.0, 20.0),
    18: (90.0, 40.0),
    19: (90.0, 40.0),
    20: (90.0, 40.0),
    21: (90.0, 40.0),
    22: (90.0, 40.0),
    23: (90.0, 50.0),
    24: (420.0, 200.0),
    25: (420.0, 200.0),
    26: (60.0, 25.0),
    27: (60.0, 25.0),
    28: (60.0, 20.0),
    29: (120.0, 70.0),
    30: (200.0, 600.0),
    31: (150.0, 70.0),
    32: (210.0, 100.0),
    33: (60.0, 40.0),
}

SLACK_BUS = 1


@dataclass(frozen=True)
class Branch:
    frm: int
    to: int
    r_ohm: float
    x_ohm: float

    @property
    def r_pu(self) -> float:
        return self.r_ohm / Z_BASE_OHM

    @property
    def x_pu(self) -> float:
        return self.x_ohm / Z_BASE_OHM


@dataclass(frozen=True)
class IEEE33Case:
    """Immutable IEEE 33-bus case in per-unit on the 12.66 kV / 10 MVA base."""

    branches: tuple[Branch, ...]
    base_load_pu: dict[int, tuple[float, float]]  # bus -> (P_pu, Q_pu) consumption
    v_base_kv: float = V_BASE_KV
    s_base_mva: float = S_BASE_MVA
    slack_bus: int = SLACK_BUS
    source: str = (
        "Baran & Wu (1989) IEEE 33-bus radial test feeder; "
        "transcribed academic data, not a physical utility model."
    )

    @property
    def n_buses(self) -> int:
        return 33

    @property
    def buses(self) -> list[int]:
        return list(range(1, 34))

    def children_map(self) -> dict[int, list[int]]:
        kids: dict[int, list[int]] = {b: [] for b in self.buses}
        for br in self.branches:
            kids[br.frm].append(br.to)
        return kids

    def parent_map(self) -> dict[int, int]:
        return {br.to: br.frm for br in self.branches}

    def branch_to(self, bus: int) -> Branch:
        for br in self.branches:
            if br.to == bus:
                return br
        raise KeyError(f"bus {bus} has no upstream branch")

    def loads_pu(self, scale: dict[int, float] | None = None) -> dict[int, tuple[float, float]]:
        """Return loads in pu, optionally scaling specific buses (e.g. fault steps)."""
        scale = scale or {}
        out: dict[int, tuple[float, float]] = {}
        for bus, (p, q) in self.base_load_pu.items():
            f = scale.get(bus, 1.0)
            out[bus] = (p * f, q * f)
        return out


def load_ieee33() -> IEEE33Case:
    """Load the published IEEE 33-bus case, converted to per-unit."""
    branches = tuple(Branch(f, t, r, x) for (f, t, r, x) in _BRANCHES)
    loads = {
        bus: (kw / (S_BASE_MVA * 1000.0), kvar / (S_BASE_MVA * 1000.0))
        for bus, (kw, kvar) in _LOADS_KW_KVAR.items()
    }
    return IEEE33Case(branches=branches, base_load_pu=loads)


def ohm_to_pu(z_ohm: float) -> float:
    return z_ohm / Z_BASE_OHM
