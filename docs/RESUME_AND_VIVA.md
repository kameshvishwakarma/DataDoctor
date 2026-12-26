# DataDoctor v4.0 — portfolio and interview guide

**Kamesh Vishwakarma · MCA Data Science capstone**

Live demo: <https://datadoctor-kamesh.streamlit.app/>  
Source: <https://github.com/kameshvishwakarma/DataDoctor>

## Suggested resume entry

Adapt the statements to work you can explain and demonstrate independently; do not claim the hosted database is permanent until configured and tested.

**DataDoctor — Data Quality & ML Observability Platform | Python, Pandas, SciPy, scikit-learn, FastAPI, Streamlit, SQLite**

- Developed an interactive data quality and ML observability platform supporting tabular uploads, data profiling, configurable validation, statistical drift tests and ensemble anomaly detection.
- Implemented non-destructive data cleaning pipelines, before/after audit previews, reusable JSON recipes, exploratory visualization and a TF-IDF-based data assistant.
- Built bounded streaming CSV and local Parquet processing; validated a 1-million-row cleaning workflow and a 10-million-row local trim/missing-fill benchmark using synthetic data.
- Implemented account-isolated saved projects, password recovery, threshold-based monitoring, a Docker deployment configuration and automated integration checks.

Optional keywords after you have verified the relevant workflow: Docker, PostgreSQL (TLS-enabled adapter), PyArrow and CI/CD. Do not say Supabase is live until the provider-specific storage test passes.

## 60-second explanation

DataDoctor is a data quality and machine learning observability platform that helps detect data issues before they affect downstream analytics or models. A user uploads a CSV, Excel, JSON, SQLite or flat Parquet file and may also provide a reference dataset. The platform measures missing data, duplicates, rule violations, distribution drift and anomalies. It allows users to preview and apply a reusable cleaning pipeline without modifying the uploaded original. Exploratory analysis and the rule-grounded NLP assistant help users understand the results. Users can evaluate models against real labels, export cleaned data and save reusable recipes. There is a separate streaming mode for larger CSVs. The cloud version preserves the original dashboard, and the local version supports private workflows. The project brings together statistics, data engineering, ML, software design and automated testing.

## Viva questions and answers

| Question | Suggested answer |
| --- | --- |
| Why DataDoctor? | Data quality failures and shifts can affect analytics and ML. DataDoctor reveals those risks and provides reviewable repairs. |
| Why separate quality and anomalies? | Quality rules define expected constraints. An anomaly is unusual and may be a valid observation. |
| What is the data health score? | A weighted aggregate of measured dimensions, normalized over measured weights. It is not proof that individual values are correct. |
| What is data drift? | A distribution change between a current and reference dataset. It does not establish model degradation. |
| Why KS for numeric data? | It compares empirical cumulative distributions. Its D statistic quantifies the maximum distance between them. |
| Why chi-square and Jensen-Shannon? | Chi-square tests categorical distribution differences; JS measures their magnitude. Sparse categories are pooled. |
| Why BH correction? | Simultaneously testing features increases false positives; Benjamini–Hochberg controls the false discovery rate under its assumptions. |
| How are anomalies detected? | IQR and Z-score provide univariate signals. Isolation Forest and LOF provide multivariate and local-density signals. Multiple votes prioritize review. |
| How is data cleaned? | User-approved operations run on a separate working copy; previews, audit records, and undo/redo support review. |
| Can missing values be recovered exactly? | No. Imputation estimates plausible values; the choice depends on the missingness mechanism and domain. |
| What does TF-IDF do? | It weights words by their usefulness in distinguishing questions; cosine similarity matches supported intents to measured dataset facts. The assistant is not an LLM. |
| How are large uploads handled? | Standard scans are bounded by size, rows and cells. Large CSV mode streams simpler operations. The local CLI supports exact disk-backed deduplication and Parquet output. |
| Why Parquet? | It is a column-oriented format with typed metadata; the app allows bounded flat data. Local conversion deliberately writes cleaned values as strings. |
| How is leakage avoided? | Controlled experiments fit preprocessing and the model on training data only, corrupt held-out features and repair with training reference statistics. |
| What is a confusion matrix? | Counts of actual versus predicted classes, with true labels on rows and predictions on columns. |
| Why macro F1? | It averages per-class F1 equally and complements accuracy, particularly for imbalanced classes. |
| Does data drift prove performance loss? | No. Actual labels or trustworthy outcome feedback are needed. |
| Why SQLite and PostgreSQL? | SQLite simplifies local storage. A configured PostgreSQL service provides an external persistent account store. Raw uploaded data is not stored there. |
| How is user data isolated? | Each browser session has its own active dataset; account history and saved recipes are scoped to the authenticated user. Credentials are salted hashes. |
| How does password recovery work? | A signed-in user generates a high-entropy one-time recovery code after re-authentication. Only the code hash is stored; resetting invalidates previous credentials. |
| What does Docker provide? | A repeatable container environment and named data volume. The Dockerfile runs as a non-root user; runtime verification checks HTTP startup and persistence. |
| What are limitations? | Free-host resources and upload caps, no continuous hosted background scan, no email verification, no arbitrary LLM, no proof of real-world throughput or production certification. |

## Five-minute demo

1. Open live DataDoctor and run the synthetic customer sample. Show 1,020 rows, 189 flagged quality rows and five drifted features.
2. Explain data quality versus drift; show anomalies with multiple detector votes.
3. Open Cleaning pipelines. Select exact duplicate removal, preview 1,000 rows, then explicitly apply to a working copy and download it.
4. Open Exploratory analysis and ask Data assistant “How many missing values?” The synthetic original has 45 missing cells in age.
5. Show the Monitoring center, then evaluate the included model prediction sample and display the confusion matrix. Explain the limits of the hosted demo.
6. Optionally upload a non-confidential CSV and replay a compatible saved recipe. Explain cloud storage if configured, or its temporary SQLite limitation if not.

## What to prepare personally

- Be able to reproduce the demo and explain each statistical test, metric, and limit.
- Explain the [system architecture, sequence and database schema](ARCHITECTURE.md).
- Explain the difference between your sample results, verified CI tests, local benchmarks and live service guarantees.
- Disclose AI-assisted development as required by your university or employer; do not claim independent work you cannot substantiate.
