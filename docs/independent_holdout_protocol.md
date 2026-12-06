# Independent Holdout Protocol

**Status: PROTOCOL DEFINED — execution NOT PERFORMED.**
No independent holdout evaluation has been run in this project. The steps
below define exactly what must happen, who must do it, and what this
repository already provides to support it.

## 1. Purpose

Prevent self-evaluation bias: the party that tunes a detector must not be the
party that scores it on the final data. This protocol separates **curation**
(private), **audit** (tooling here), **locking** (model freeze), and
**scoring** (locked path here).

## 2. Roles (minimum two parties)

| Role | Responsibilities | Tooling |
|---|---|---|
| **Curator** (party A) | Obtains raw data; establishes label provenance and onset times; declares splits; stages inputs (possibly on a private network); runs the split audit; resolves overlap findings | `scripts/curator_split_audit.py`; private staging script NOT in this release |
| **Model owner** (party B) | Trains ONLY on dev split; freezes model JSON (weights, threshold, feature order, `model_hash`); publishes hash; does not see holdout labels | `detection/train.py` (or equivalent), `results/frozen_models/` |
| **Evaluator** (party A or C, not B) | Verifies hashes; runs locked scoring; reports nulls/unscored honestly; does not tune | `scripts/locked_logistic_holdout.py` |
| **Reviewer** (external) | Checks protocol adherence; approves any promotion claim | Not available in this project |

## 3. Steps

1. **Split declaration (before any modeling).** Curator writes split files
   with `record_id`, labels, `environment`, `campaign`, `event_id`,
   `feature_time`, `start_time` + six frozen features. Hashes recorded.
2. **Split audit (curator, private).**
   `curator_split_audit.py --split dev=... --split holdout=...`
   → zero shared record ids, zero feature-tuple overlaps, no unresolved
   duplicate warnings. Findings must be RESOLVED BY THE CURATOR (the tool
   does not modify data). Report saved with the dataset version.
3. **Dev-only training (model owner).** Train on dev; choose threshold by a
   dev-internal rule (e.g. Youden J); write model JSON with embedded
   `model_hash`, frozen `feature_order`, frozen threshold. Publish
   `sha256(model JSON)`.
4. **Lock attestation.** Model owner states: holdout was not accessed;
   threshold not adjusted after lock. (Attestation is an out-of-band human
   step — NOT automatable here.)
5. **Locked scoring (evaluator).**
   ```
   locked_logistic_holdout.py --model M --expected-model-sha256 H \
       --data holdout.csv --expected-dataset-sha256 D \
       --benign-exposure-hours HOURS --out report.json
   ```
   - hash mismatch → hard error, no score;
   - invalid rows → `unscored` + reasons;
   - no attack events → `attack_detection_rate: null`;
   - no exposure → `false_alerts_per_hour: null`;
   - `promotion: "not_performed"` unless an external reviewer says otherwise.
6. **Reporting.** Report includes model/dataset hashes, feature order,
   threshold, counts of scored/unscored, confusion matrix with explicit
   denominators, and the standing caveat that this protocol has NOT been
   executed with real data in this repository.

## 4. What has actually been executed here

| Step | Executed? | Evidence |
|---|---|---|
| Split audit tool on synthetic fixtures | YES (tooling test) | `results/curator_split_audit_report.json` — dev 1200 rows / holdout 800 rows, 0 shared ids, 0 feature overlaps (SYNTHETIC) |
| Locked scoring on synthetic holdout | YES (tooling test) | `results/locked_holdout_fixture_report.json` — 800 scored, 0 unscored, hash lock verified (SYNTHETIC) |
| Unscored handling | YES (tooling test) | `synthetic_holdout_bad.csv` → 3 unscored with reasons (`results/locked_holdout_fixture_console.txt` history; `tests/test_data_tools.py`) |
| Null denominators | YES (unit test) | `test_null_denominators_not_zero` |
| Hash-mismatch fail-closed | YES (unit test) | `test_locked_scoring_hash_mismatch_fails_closed` |
| Threshold never tuned on holdout | YES (unit test) | `test_locked_scoring_never_trains` |
| **Real-data curation** | **YES (2026-12-04)** | CIC-IDS2017 prepared by `scripts/prepare_real_dataset.py`: hash-verified, environment split, manifest with caveats (`data/real/cicids2017_manifest.json`) |
| **Real independent holdout scoring** | **YES (2026-12-04)** | `results/real_holdout_report.{json,md}` — locked path, frozen threshold, bootstrap CIs; promotion still `not_performed` |
| **Real independent holdout scoring** | **NO** | MISSING — see claims register X1/X2 |
| **External review of any report** | **NO** | MISSING (unchanged) |

## 5. Explicit non-claims

- Synthetic fixture scores (ADR 1.0, FPR 2.0/h on the generated holdout) are
  **outputs of a tooling smoke test**. They carry NO probative value about
  detection capability on real traffic.
- This protocol being written down is not evidence that it was followed for
  any dataset.
- ToN-IoT remains **retired/unverifiable**; no holdout protocol can retroactively
  validate prior numbers without the original artifacts.
