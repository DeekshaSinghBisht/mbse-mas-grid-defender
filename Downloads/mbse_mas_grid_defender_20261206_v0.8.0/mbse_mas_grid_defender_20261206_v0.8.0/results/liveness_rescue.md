# Liveness rescue via device-Q channel — SIMULATED

> Closes the C29 hole: upward V-claim bias blinds threshold control, but device droop Q is outside the spoofed path.

- Q: healthy 0.2193 / fault 0.3195 MVAr; rescue threshold 0.27 (fixed before run), margins 0.0507/0.0495 MVAr

| δ_up (pu) | threshold liveness | **Q-rescue liveness** | physics alarm |
|---:|---:|---:|---:|
| 0.0000 | 0.9992 | **1.0000** | 0.1950 |
| 0.0050 | 0.9888 | **1.0000** | 0.3857 |
| 0.0100 | 0.9010 | **1.0000** | 0.7370 |
| 0.0169 | 0.4642 | **1.0000** | 0.9798 |
| 0.0200 | 0.2365 | **1.0000** | 0.9958 |
| 0.0300 | 0.0037 | **1.0000** | 1.0000 |
| 0.0400 | 0.0000 | **1.0000** | 1.0000 |

Healthy false rescue: 0.000000 | healthy false threshold action: 0.000500 | healthy physics alarm: 0.188000

**Verdict:** hole_closed=True (rescue min 1.0000 vs threshold 0.0000 at δ=0.040)

## Caveats

- Device Q and v_ref authentication assumed (I-021): a compromised DEVICE defeats this channel too.
- Q noise sigma=0.002 MVAr and V-claim noise 0.005 pu are modeled assumptions (SIMULATED).
- Fixed rescue threshold 0.27 MVAr is operating-point specific (margin ~0.05 MVAr both sides); load changes require re-verification — monitoring requirement.
- Persistence modeled as constant-attack (armed after 8 samples); transient faults shorter than the persistence window are not claimed to be rescued.
- Rescue proposes the fault action; interplay with the DecisionAgent dwell/cooldown is not re-tuned here.
- SIMULATED; no claim about real traffic or hardware.

promotion: **not_performed**.
