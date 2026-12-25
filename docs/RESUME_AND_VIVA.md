# DataDoctor v2.0 - portfolio and interview guide

## Suggested resume entry (adapt to what you can independently explain and demonstrate)
**DataDoctor - Data Quality & ML Observability Platform | Python, Pandas, SciPy, scikit-learn, FastAPI, SQLite**
- Implemented a tabular data observability workflow for data profiling, rule-based validation, schema checks, drift monitoring, and anomaly detection with IQR, Z-score, Isolation Forest and LOF.
- Designed non-destructive data repair with configurable validation rules and before/after checks; in the synthetic demo, flagged quality rows decreased from 189 to 0 and 20 exact duplicates were removed.
- Evaluated the effects of controlled corruption on frozen logistic-regression models using synthetic customer data and the public UCI Wine dataset; added model confusion matrices, per-class metrics and audit exports.

Only use claims you can explain and evidence with the code and demo. Disclose AI assistance as appropriate to your institution and employer. Do not claim this is a production deployment or proven universal accuracy.

## 60-second explanation
DataDoctor addresses data reliability before and after model deployment. It profiles incoming tables, checks explicit data contracts, detects statistically significant distribution changes and identifies unusual records with multiple detectors. I can inspect findings, apply selected repairs to a separate copy and compare the results. It also evaluates predictions against actual labels and runs controlled experiments to show how data corruption can affect a fixed model. The application runs locally with a FastAPI backend and uses SQLite only for aggregate scan history. The project demonstrates statistics, machine learning, data engineering and API development together.

## Key viva questions
1. **Why DataDoctor?** A model trained on good data may receive incomplete, invalid or shifted data later. Quality and drift monitoring help find these risks before business decisions.
2. **Why separate data quality and anomaly detection?** Rule violations are defined failures; anomalies are unusual observations and may be legitimate.
3. **Why KS?** It compares numerical empirical cumulative distributions, not only means. The effect size D is the maximum CDF difference.
4. **Why chi-square and Jensen-Shannon?** Chi-square tests categorical distribution differences; JS distance measures magnitude. Sparse categories are pooled.
5. **Why BH correction?** Testing many features increases false positives; Benjamini-Hochberg controls the false discovery rate under its assumptions.
6. **What does the score mean?** Weighted configured dimension scores, normalized over measured dimensions. It is not proof of true data accuracy.
7. **How does Isolation Forest work?** It isolates unusual observations with randomly chosen splits. LOF examines local density; IQR and Z-score are univariate methods.
8. **How do you avoid leakage?** Experiments fit preprocessing and the model on training data only, then corrupt held-out features, keep the labels, and repair using training reference statistics.
9. **What is a confusion matrix?** Counts of true-class versus predicted-class combinations, with actual labels on rows and predictions on columns.
10. **Why macro F1?** It averages class-specific F1 equally and complements accuracy, especially with imbalanced classes.
11. **Does drift prove performance degradation?** No. Labels or trustworthy outcomes are needed to evaluate performance; drift is an investigation signal.
12. **Can repairs recover the exact missing values?** No. Imputation estimates plausible values; domain review is essential.
13. **Why use a real dataset and synthetic corruption?** Real feature measurements make the benchmark less artificial, while planted errors give known detection labels. A small fixed split does not prove generalization.
14. **Why FastAPI and SQLite?** FastAPI exposes typed endpoints and interactive documentation; SQLite stores lightweight local aggregate history with no database server.
15. **What would you improve for production?** Multi-tenant isolation, authentication, authorization, encrypted storage, monitoring, rate limiting, distributed processing and repeated external benchmark validation.

## Demo sequence (5 minutes)
1. Run sample analysis; explain quality score, coverage, affected rows.
2. Display quality and drift details; change FDR/effect thresholds.
3. Inspect anomalies, apply selected repairs, show the audit and repaired CSV.
4. Load sample predictions and evaluate churn vs predicted_churn; show confusion matrix.
5. Run Wine experiment and compare results with the synthetic benchmark.
6. Show scan history and PDF/JSON export. Explain limitations honestly.
