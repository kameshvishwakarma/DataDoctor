# DataDoctor v2.0 — Verification record

**24/24 Python unittest and FastAPI API tests passed.** Node syntax and API-fixture view smoke tests passed for all ten views, new model evidence, both experiment charts, missing baseline and validation-rule serialization.

Tested on Python 3.12.16 with pandas 2.2.3, numpy 2.3.5, scipy 1.17.0, scikit-learn 1.8.0, fastapi 0.141.1, uvicorn 0.52.1, reportlab 4.4.10.

The original 16 tests cover ingestion, scoring, schema, freshness, drift, anomaly detection, non-destructive repair, model metrics, API exports/history, invalid uploads and the synthetic experiment. Eight new tests cover confusion matrix and missing labels, unseen labels, residuals, configurable re-scan and history, v1 SQLite migration, rule/threshold validation, Wine benchmark/sample downloads, and private authentication/origin checks.

Actual private-mode Uvicorn HTTP smoke test: health endpoint 200; unauthenticated root 401; authenticated root, JS, CSS and API docs 200.

Node VM smoke tests use genuine API results and a minimal DOM stub. They are not real browser interaction tests. The browser executable is unavailable in this environment: Windows setup, physical visual layout, Docker build and live cloud deployment have not been verified.

## Demo scan and repair (synthetic)
| Measure | Before | After |
|---|---:|---:|
| Rows | 1020 | 1000 |
| Health score | 98.97 | 100.0 |
| Affected rows | 189 | 0 |
| Scoring coverage | 90% | 90% |

Reference: 1,500 rows. Drift: 5 flagged of 7 eligible features. Consensus anomaly flags: 200 (not verified errors). The repair score is evidence of configured checks only, not true data accuracy or eliminated drift.

## Model monitoring sample
600 synthetic labeled prediction pairs; accuracy 68.33%, macro F1 0.6455, majority-class baseline 64.00%. Confusion rows = actual; columns = predicted: [[303, 81], [109, 107]]. 

## Synthetic customer churn

2275 training / 1225 held-out test records. F1 averaging: binary.

| Rate per type | Planted rows | Clean accuracy | Corrupted accuracy | Repaired accuracy | Rule F1 | Isolation F1 |
|---|---:|---:|---:|---:|---:|---:|
| 0% | 0 | 72.33% | 72.33% | 72.33% | 0.0000 | 0.0000 |
| 5% | 183 | 72.33% | 71.84% | 72.08% | 1.0000 | 0.3058 |
| 10% | 366 | 72.33% | 68.82% | 72.24% | 1.0000 | 0.3158 |
| 20% | 735 | 72.33% | 65.55% | 72.41% | 1.0000 | 0.2991 |
| 30% | 1101 | 72.33% | 61.14% | 72.90% | 1.0000 | 0.3122 |

Source: Seeded generated data

## Wine (UCI; public benchmark)

115 training / 63 held-out test records. F1 averaging: macro.

| Rate per type | Planted rows | Clean accuracy | Corrupted accuracy | Repaired accuracy | Rule F1 | Isolation F1 |
|---|---:|---:|---:|---:|---:|---:|
| 0% | 0 | 98.41% | 98.41% | 98.41% | 0.0000 | 0.0000 |
| 5% | 9 | 98.41% | 93.65% | 98.41% | 1.0000 | 0.0000 |
| 10% | 18 | 98.41% | 88.89% | 98.41% | 1.0000 | 0.1053 |
| 20% | 36 | 98.41% | 80.95% | 98.41% | 1.0000 | 0.1053 |
| 30% | 54 | 98.41% | 66.67% | 100.00% | 1.0000 | 0.0000 |

Source: UCI Wine Recognition dataset, bundled with scikit-learn (load_wine; 178 records, 13 chemical measurements; class labels 0–2). https://archive.ics.uci.edu/dataset/109/wine

Corruption types are planted at the specified per-type rates on disjoint subsets; original labels unchanged. F1 is zero at zero planted corruption by convention. Rule precision/recall are perfect for these planted rule violations, not a universal detection guarantee. F1 does not uniformly improve for the synthetic experiment; Wine is a small fixed split. See JSON outputs in docs for all metrics.

## Windows user acceptance smoke check (25 December 2026)

The user installed v2.0 successfully on Windows and opened the local application. Screenshots provided during the walkthrough show the synthetic demo (1,020 rows, 189 affected), successful visual rule builder submission, drift flags changing from 5/7 to 0/7 with effect cutoffs raised, model metrics/confusion matrix, and the UCI Wine experiment matching the packaged benchmark. These verify the principal tested v2 flows on the user's laptop; they are not exhaustive UI or production-deployment tests. Selected screenshots are in `docs/screenshots/` with the Windows taskbar omitted.
