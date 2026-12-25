# DataDoctor v2 companion note

The foundational v1 guide below is still applicable. For v2-specific UI, benchmarks, hosting and verification, refer to README.md, DEPLOYMENT.md and TEST_RESULTS.md.

# DataDoctor — Project and viva guide

## 1. Abstract
DataDoctor evaluates the reliability of evolving tabular datasets. It integrates profiling, domain-aware validation, robust anomaly discovery, statistical drift tests, schema checks, repair recommendations and model evaluation. A controlled corruption experiment connects data-quality findings to measured ML performance rather than assuming every anomalous record is erroneous or every shifted feature harms a model.

## 2. Architecture
```mermaid
flowchart TD
    A["User: CSV / XLSX / JSON / SQLite current dataset"] --> C["FastAPI ingestion and input validation"]
    B["Optional reference batch + JSON data contract"] --> C
    C --> D["Profiling: Pandas / NumPy"]
    C --> E["Quality and schema engine"]
    C --> F["Anomaly engine: IQR / Z / IF / LOF"]
    C --> G["Drift engine: KS / chi-square / effect sizes / BH"]
    D --> H["Scan orchestration"]
    E --> H
    F --> H
    G --> H
    H --> I["Local browser dashboard"]
    H --> J["SQLite summary history"]
    H --> K["PDF / JSON diagnostic reports"]
    I --> L["Explicit repair selection"]
    L --> M["Separate repaired CSV + audit"]
    I --> N["Labeled predictions: model metrics"]
    I --> P["Controlled corruption lab"]
    P --> Q["Train baseline logistic regression"]
    Q --> R["Evaluate held-out clean / corrupted / repaired data"]
```

The application is deliberately separated into independent computation modules, an orchestration layer, HTTP endpoints, browser presentation and persistence. The API can also be used without the UI.

## 3. Methodology and formulas

### Profiling
For every column, count missing and distinct values and estimate semantic type. Numerical columns include mean, median, sample standard deviation, quartiles, extrema and skewness. Pearson correlation is computed pairwise for numeric, non-ID features only and is limited to 20 columns. Correlation does not prove causation.

### Data quality
- Completeness = 100 × (1 − missing cells / all cells).
- Uniqueness = 100 × (1 − rows with duplicate full records or configured key repetitions / total rows). First occurrence is retained.
- Validity = 100 × (1 − failed present-value rule checks / all applicable present-value rule checks). Numeric and categorical checks may overlap.
- Consistency = 100 × (1 − untrimmed text values / applicable nonmissing values). This is a limited consistency proxy.
- Schema conformity = 100 × unchanged semantic columns / comparable columns in the union of current and reference.
- Timeliness = 100 × (1 − stale/future/unparseable present timestamps / present timestamps covered by configured freshness rules).

Weights are 25, 15, 20, 15, 15 and 10 respectively. Let active dimensions have scores S and weights w. Health = sum(w × S) / sum(w). Coverage = sum(active weights), expressed as percent of all weights. Unknown measurements are excluded, not counted as perfect. This is an original heuristic, not standardized and not evidence of ground-truth accuracy.

### Anomaly detection
- Tukey IQR bounds are Q1 − 1.5×IQR and Q3 + 1.5×IQR. Skip constant-IQR columns.
- Z-score = (x − population mean)/population SD; flag absolute Z > 3. Skip zero SD.
- Isolation Forest isolates uncommon observations through random partitioning. The contamination parameter defaults to 0.02; this is a prior assumption.
- Local Outlier Factor uses local density relative to neighboring observations. Fit novelty mode on baseline or current samples, use IQR scaling, median imputation and bounded fit size. Without a separate baseline, LOF results are exploratory due to scoring training observations.
- The consensus flag requires at least two methods. A flagged record is a candidate for review, not a verified data error.

### Drift
Reference and current datasets should be comparable. KS statistic D = max absolute difference between empirical cumulative distribution functions, applied to finite numeric observations. Categorical chi-square compares frequency table counts after grouping low-frequency categories. Jensen–Shannon distance is the square root of divergence between distributions (base 2); Wasserstein distance measures absolute distribution displacement in the original units. PSI uses reference decile bins and smoothed counts: sum((current − reference) × ln(current/reference)).
- At least 20 non-null samples per batch, ID columns and high-cardinality categoricals excluded.
- Benjamini–Hochberg controls the false discovery rate under appropriate assumptions within the tested feature set.
- Flag if adjusted q < 0.05 and KS D or Jensen–Shannon distance ≥ 0.10. These are deliberate project defaults; calibrate to context.
- Compare missingness separately as percentage-point difference. Data drift ≠ concept drift. Concept drift relates to changes in the feature/target relationship; performance monitoring needs actual labels.

### Repairs
Explicitly selected operations are applied to a deep copy. Recommended order is exact duplicates (if legitimate), trim, invalid to missing, then imputation. Numerical mean/median and categorical mode use reference data when available. The audit counts changed cells/rows by step. A better health score does not demonstrate improved truth or fairness.

### Machine learning impact experiment
1. Generate a fixed-seed synthetic churn dataset with a nontrivial stochastic target.
2. Make a stratified train/test split. Fit preprocessing (median/mode imputation, scaling/one-hot encoding) and logistic regression only on training.
3. Plant missing ages, invalid spending and invalid categories in disjoint held-out rows. Keep a known corruption mask.
4. Run quality checks and Isolation Forest, compare detection with the known mask via precision, recall and F1.
5. Predict the clean, corrupted and repaired hold-out sets with the same frozen model.
6. Compare accuracy and binary F1. No test labels are changed and reference statistics drive imputation.
7. Report improvements or declines honestly. Each rate is applied per corruption type (up to three times as many unique rows). Zero-rate detector F1 uses zero convention.

Precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = 2PR/(P+R). Accuracy = correct/total. MAE is mean absolute prediction error, RMSE is square root of mean squared error, R² = 1 − SSE/SST (unavailable for constant ground truth here).
Model monitoring uses macro-averaged classification metrics. If a baseline exists, alerts trigger for accuracy/Macro F1/R² decreases > 0.05 or MAE/RMSE increases > 20%. Review rather than automatically retrain.

## 4. Database design

Table scans:
- id TEXT primary key (random unique scan identifier)
- created_at TEXT ISO-8601 UTC
- dataset TEXT filename
- rows / cols INTEGER
- health REAL, coverage INTEGER
- affected / drift / anomaly INTEGER
- alerts TEXT JSON array of aggregate alert messages

The database intentionally does not persist raw uploaded data or individual anomaly samples; those exist in a bounded memory cache. An analyst can clear history with explicit confirmation. Reports are exported on demand. CLI watch mode can create reports in a local output folder.

## 5. Demonstration sequence

1. Launch app, click Run sample analysis. Explain health and scoring coverage.
2. Show profile, distributions, correlations and duplicate/missing values.
3. Check schema comparison, drifted variables, q-values and effects.
4. Compare anomaly detectors and explain differences.
5. Review findings, choose repair operations, compare score and affected rows. Export separate CSV and PDF.
6. Open Experiment lab. Run it and report observed clean, corrupted and repaired model metrics, including any declines.
7. Upload prediction sample; evaluate model metrics with actual labels.
8. Show history and FastAPI docs. Optional CLI file-watch demo.
9. Explain limitations and next steps.

## 6. Viva questions

**What problem does DataDoctor solve?**  
It automates explainable data-quality assessment, drift detection, and labeled prediction monitoring instead of relying on manual snapshots.

**Why is the health score weighted?**  
Some dimensions matter differently; the project uses explicit heuristic weights and displays coverage. It avoids treating unavailable information as perfect.

**What is the difference between outlier and invalid value?**  
An outlier is statistically unusual and may be valid. An invalid value violates a known contract or parsing rule.

**Why use both Isolation Forest and LOF?**  
Isolation Forest measures isolation by random partitions; LOF measures local density. Both capture different anomaly patterns.

**Why use the KS test?**  
It compares empirical distributions and can detect changes in shape as well as location for numerical features.

**Why multiple-testing correction?**  
Testing many variables increases spurious significance. BH adjusts p-values to control expected false discovery rate under assumptions.

**What is data leakage?**  
Using test information during training or preprocessing can exaggerate performance. The corruption experiment freezes training preprocessing and the trained model.

**Why not automatically fix all anomalous rows?**  
Anomalous values may represent legitimate rare events. Automatic deletion or imputation can bias analyses. Repairs require explicit selection.

**How do you evaluate detection?**  
Plant known corruptions, compare flagged rows against the ground-truth mask and calculate precision, recall, and F1.

**Does drift indicate model degradation?**  
Not necessarily. Use actual labels and predictions to quantify model performance; investigate observed changes before retraining.

**What makes this project distinct from a basic EDA dashboard?**  
It includes reference-driven comparisons, statistical significance and effect sizes, ML anomaly detectors, controlled corruption experiments, auditable repairs, API, scan history and reproducible reports.

**How would you make it enterprise-ready?**  
Authentication, RBAC, stronger file isolation, batch queue, schema contracts, scalable data connectors, drift threshold calibration, audit governance, encryption and monitored deployment.

## 7. Future improvements
Time-series-aware drift testing; data contract versioning; multiple workspaces; column lineage; production connectors and streaming; calibrated detector thresholds; fairness and subgroup monitoring; real datasets and external benchmark comparisons; role-based access; model registry integration and email/webhook alerting.

The project is authored with assistance. Run it, understand the design, and follow the institution's project attribution policies.
