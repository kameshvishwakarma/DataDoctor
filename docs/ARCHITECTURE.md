# DataDoctor v4.0 — architecture and data flow

**MCA Data Science capstone · Kamesh Vishwakarma**

## System architecture

The public Streamlit edition preserves the original HTML/CSS/JavaScript interface; use the original FastAPI edition or run Streamlit locally for confidential datasets. The cloud app is an educational demo; public-site uploads must be non-confidential.

```mermaid
flowchart TD
  U["User browser"] --> UI["DataDoctor dashboard<br/>HTML • CSS • JavaScript"]
  UI --> BR["Streamlit component bridge<br/>Allowlisted requests"]
  BR --> WS["Per-session Python workspace<br/>ProWorkspace"]
  WS --> ING["Bounded dataset ingestion<br/>CSV, XLSX, JSON, SQLite, Parquet"]
  ING --> MEM["Session-local data<br/>Current + optional reference"]
  MEM --> QA["Quality and profiling<br/>Rules, score, checks"]
  MEM --> ML["Drift and anomalies<br/>KS, chi-square, IQR, Z-score, IF, LOF"]
  MEM --> EDA["Exploratory analysis<br/>Histograms, correlation, associations"]
  MEM --> PIPE["Cleaning studio and pipelines<br/>Preview, apply, undo/redo"]
  QA --> MON["Monitoring thresholds<br/>Current and historical summaries"]
  QA --> N["Data assistant<br/>TF-IDF intent matching"]
  ML --> N
  EDA --> N
  PIPE --> OUT["Repaired copy, recipe JSON<br/>Audit and report downloads"]
  QA --> OUT
  ML --> OUT
  WS --> ACC["Optional account service<br/>scrypt password hashes, recovery"]
  MON --> ACC
  PIPE --> ACC
  ACC --> SQL["Configured account storage<br/>SQLite OR TLS PostgreSQL"]
  SQL -.-> PR["Private schema<br/>Users, recipes, summaries, policies"]
  WS --> LARGE["Large CSV streaming path<br/>Bounded trim, fill, deduplicate"]
  LARGE --> OUT
  WS --> PRED["Model evaluation / experiments<br/>Labels, predictions, controlled corruption"]
  PRED --> OUT
```

**Storage boundary:** raw uploaded rows and baseline datasets are kept in the active hosted session, not saved in the account database. A saved project contains a compatible cleaning recipe and aggregate summary, not a dataset. The user must upload compatible data again to replay a project. SQLite on free hosting is deployment-lifetime only. The PostgreSQL adapter is implemented with TLS certificate and hostname verification; a managed provider and valid secrets are needed to activate it.

## Processing sequence

```mermaid
sequenceDiagram
  actor U as User
  participant UI as Dashboard
  participant W as Session workspace
  participant E as Analysis engine
  participant A as Account store
  U->>UI: Choose dataset and optional baseline
  UI->>W: Send bounded upload chunks
  W->>E: Parse and validate schema and size
  E-->>W: Profile, quality, drift, anomalies
  W-->>UI: Metrics, findings, recommendations
  U->>UI: Select cleaning pipeline
  UI->>W: Preview recipe
  W->>E: Execute on a separate copy
  E-->>UI: Before / after metrics and audit
  U->>UI: Confirm apply and export
  W-->>UI: Cleaned CSV and recipe JSON
  opt Signed-in user explicitly saves project
    UI->>W: Save project
    W->>A: Store summary and recipe only
    A-->>UI: Project list
  end
```

## Database model

```mermaid
erDiagram
  DD_USERS ||--o{ DD_PROJECTS : owns
  DD_USERS ||--o{ DD_HISTORY : has
  DD_USERS ||--o| DD_RECOVERY : may_have
  DD_USERS ||--o| DD_MONITOR : configures
  DD_USERS {
    text id PK
    text username UK
    text salt
    text digest
    text created
  }
  DD_PROJECTS {
    text id PK
    text user_id FK
    text name
    text payload
    text created
  }
  DD_HISTORY {
    text id PK
    text user_id FK
    text payload
    text created
  }
  DD_RECOVERY {
    text user_id PK, FK
    text code_hash
  }
  DD_MONITOR {
    text user_id PK, FK
    text config
  }
```

Passwords and recovery codes are stored only as hashes. Password changes and
single-use recovery invalidate previous credentials. Each workspace request
scopes project and history operations to the authenticated user. Accounts are
optional; users may scan and clean as guests.

## Deployment topology

| Environment | Application | Storage | Notes |
| --- | --- | --- | --- |
| Public demo | Streamlit Community Cloud | Temporary SQLite or configured managed PostgreSQL | Free app may sleep; no background monitor or raw data persistence. |
| Local Windows | Original FastAPI or v4 Streamlit app | Local SQLite / configured database | Private data stays on user's machine if no external integrations are enabled. |
| Docker | Non-root Python/Streamlit container | Mounted `/data` volume or external PostgreSQL | App port 8501; bind to loopback for local use. |
| Local integration API | Separate token-protected FastAPI process | No retained uploaded dataset | Binds to loopback; separate from public frontend. |
| Large-file CLI | Streaming Python file transform | Local input/output + optional SQLite row-key index | 10 million-row/100 million-cell cap; no full ML on this mode. |

## Scope decisions

- Continuous monitoring and SMTP email on a remote server are future scope; the existing monitoring center evaluates threshold alerts on every normal scan.
- No external generative AI service, distributed compute, or production SLA is claimed.
- Test data and reproducible synthetic benchmarks illustrate functionality, not accuracy or performance guarantees for arbitrary inputs.
- For permanent cloud accounts, follow [v4 operations](V4_OPERATIONS.md). Connection, storage, and restart tests must be verified for the exact provider before presenting it as live.
