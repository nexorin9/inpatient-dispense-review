# Inpatient Dispense Compliance Review

> Hospital inpatient pharmacies drop the batch dispense list into this tool and get a *Pre-Dispense Confirmation List* within minutes: each entry carries the order number, the exact regulation clause (document + decree number + article), a short quoted basis, and the original order row. The pharmacist confirms or rejects each line before deciding whether to release the drugs.

This product is **a pre-dispense compliance review and pharmacist aid only**. It turns manual line-by-line regulation checking into a verifiable confirmation list and preserves the source of every verdict. **It does not diagnose, recommend treatment, auto-reject, co-sign, or release drugs on the pharmacist's behalf.**

---

## Who It Is For

| Role | When | What they get |
|------|------|---------------|
| Inpatient dispensing pharmacist | Before batch dispensing, once the ward list is generated | A list containing only lines that need confirmation: order number, triggering clause, short basis, original row |
| Clinical pharmacist | When semantic items appear (cross-row checks, remark–medication conflicts) | Basis-tagged items explicitly marked as human-judgement prompts, not conclusions |
| Pharmacy QC | Monthly prescription review, pharmacy committee material | Audit trail (clause + confirmer + receipt + catalog version) traceable to the original batch |
| IT interface engineer | Deployment and HIS integration | Clear interface shapes and credential locations (environment variables); no secrets in code |

---

## Key Capabilities

- **Only the lines that matter**: one confirmation screen; compliant lines do not interrupt. An inline drawer shows the original order row and the full clause text.
- **Every verdict has a source**: document, decree number, article, and short quote, ready to paste into committee material.
- **Unknown means undecidable**: a drug absent from the catalog or a missing day count goes to "pending pharmacist decision" — never silently treated as compliant.
- **Dirty data tolerated**: GB18030 rare characters, full-width digits, merged headers, blank/garbage rows, truncated long remarks — all ingested with per-row normalisation traces.
- **Skipped lines are logged**: low-information-density lines are skipped but their row numbers and reasons go into the batch summary.
- **Batches are traceable**: batch number, input/skipped/hit/undecidable counts are persisted per batch for next-day review.

---

## Quick Start

### Requirements

- Python >= 3.10
- Core runtime dependency: `openpyxl` (reads HIS dispense lists / drug catalogs). Optional: `PySide6` (tray / main screen / drawer UI), `httpx` (model gateway and HIS interface).

### Install

```bash
git clone <this-repo>
cd inpatient-dispense-review
python -m pip install -e .                 # core CLI
python -m pip install -e '.[ui,llm]'       # with UI and model gateway
```

### Run

```bash
python scripts/make_samples.py --out-dir tests/samples
python -m inp_review slice \
  --input tests/samples/当批提药单样例.xlsx \
  --out out/verdicts.csv --summary out/batch-summary.json
python -m inp_review parity --input tests/samples/当批提药单样例.xlsx
python -m inp_review export --input out/verdicts.csv --out out/发药前待确认清单.xlsx
python -m pytest tests/ -q
```

### CLI Commands

| Command | Purpose | Key arguments |
|---------|---------|---------------|
| `slice` | Read one dispense list, emit basis-tagged verdicts + batch summary | `--input` (required), `--catalog`, `--out`, `--summary`, `--threshold` |
| `parity` | Compressed vs uncompressed confirmation-set agreement; non-zero exit below threshold | `--input`, `--catalog`, `--threshold`, `--out` |
| `bench` | Measured benchmark (time / recall / false positives / misses / net gain / agreement / 1000-row scale) | `--out` |
| `export` | Export the *Pre-Dispense Confirmation List* xlsx (privacy check before export) | `--input` (required), `--out` |

### Configuration

All settings are environment variables; no code change needed.

| Variable | Default | Meaning |
|----------|---------|---------|
| `INP_DENSITY_THRESHOLD` | `0.35` | Density gate; lines at or below the threshold are skipped |
| `INP_REMARK_MAX_CHARS` | `200` | Remark truncation length, with a per-row trace |
| `INP_MAX_BATCH_ROWS` | `20000` | Max rows per batch; explicit prompt to split above |
| `HIS_BASE_URL` / `HIS_API_TOKEN` | empty | HIS endpoint and Bearer credential slot |
| `PHARMACY_API_TOKEN` | empty | Drug catalog / prescriber roster credential slot |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | empty | Single OpenAI-compatible model gateway |

---

## Architecture

```
HIS dispense list xlsx/csv ─┐
                            ├─► adapter (file_drop) ──► MedOrderRow
drug catalog xlsx ──────────┘        (encoding / merged header / full-width / truncation)
                                          │
                              shape dispatch (router)
                                          │
                              density gate (gate)  ──► skipped lines logged
                                          │
                              rule engine (rules) R1–R16 with basis
                                          │
                    ┌─────────────────────┴─────────────────────┐
                    ▼                                           ▼
              hit / undecidable                        semantic / conflict (judge)
                    │                                           │
                    ▼                                           ▼
            out/verdicts.csv                      pending pharmacist decision
                    │                                           │
                    └──────────────────┬────────────────────────┘
                                       ▼
                     pharmacist confirm (confirm) ──► idempotent writeback (his_client)
                                       │
                                       ▼
                          batch ledger + audit + xlsx export
```

### Key Invariants

- **Entity binding triple**: encounter number + order number + internal drug code; no match by drug name alone.
- **Unknown means undecidable**: catalog misses and missing fields go to pending decision.
- **Every verdict traceable**: source row number and original row are retained.
- **Skips are logged** into the batch summary.
- **Idempotent writeback**: `sha256(batch_no|order_no|rule_id)`; only pharmacist-confirmed items can be written back.
- **Failures never silently mutate data**: distinguishable adapter error codes; model failure degrades to rules-only and advances no state.

---

## Safety and Compliance

- Review aid and documentary prompts only: no diagnosis, treatment advice, co-signing, auto-reject, or clinical state changes.
- Writeback happens only after per-line pharmacist confirmation; conflicting layers are shown side by side and routed to pending decision.
- Audit stores only encounter number, order number, drug code and clause — no names, ID numbers, contact details, or full diagnoses. Logs record row numbers, field names and error codes.
- Rule packs produce blocking verdicts only after institutional confirmation.

---

## Verification

```bash
python -m pytest tests/ -q
python -m inp_review bench --out reports/bench.json
```

`reports/gold-matrix.md` holds the rule-layer and semantic-layer confusion matrices (precision >= 0.92, recall >= 0.85, refusal >= 0.10, agreement >= 0.95). `tests/gold/` is hand-labelled (never generated by the rule engine); `tests/stress/` generated data does not participate in the regression.

---

## Screenshots

Real captured runs live in `docs/screenshots/` (`run-01…08.png`): full main screen, empty / error / loading / degraded states, inline drawer, a real terminal session, and a real exported xlsx fragment. All data rows are desensitised placeholders. The visual target is recorded in `docs/concepts/视觉目标卡.md`.

---

## License

MIT. See `LICENSE`.

---

## Follow Us

Scan the QR code to follow our official account for updates and community access:

![Follow Us](qrcode.jpg)