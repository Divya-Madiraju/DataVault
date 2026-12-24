# AI/ML Intelligence Methodology

DataVault prioritizes **explainable, reproducible statistical and classical ML methods** over opaque black-box models.

## 1. Anomaly Detection (`app/ml/engine.py`)
- **Primary method:** `IsolationForest(n_estimators=100, random_state=42)` with configurable contamination (`0.005–0.45`).
- **Baseline:** Robust modified Z-score using median and MAD (`1.4826 * MAD`) for univariate interpretability and benchmarking.
- **Explainability:** Each flagged row reports its `top_driver_column`, observed value, and standard-deviation distance from the column mean.
- **Limitations:** Requires ≥ 10 rows and ≥ 1 numeric column; multivariate correlations can trigger flags even when individual values appear normal.

## 2. Data Drift Detection
- **Schema drift:** Set difference of column names (`added_columns`, `removed_columns`).
- **Numerical drift:** Two-sample Kolmogorov–Smirnov test (`ks_alpha=0.05`) + Population Stability Index (`psi_threshold=0.2`).
- **Categorical drift:** Square-root Jensen–Shannon distance (`js_threshold=0.2`).

## 3. Intelligent Profiling & Sensitive Column Heuristics
- Infers candidate identifiers (unique, non-null columns with ID-like names), probable date columns, and conservative PII hints via regex (email, phone, SSN-like, IPv4) and column-name heuristics.
- **Limitations:** Heuristics produce false positives and false negatives; human governance review is required for formal regulatory classification.

## 4. Safe Natural-Language Discovery & Analytics
- Parses intent deterministically into allow-listed catalog filters or read-only pandas aggregation plans (`count`, `sum`, `mean`, `min`, `max`).
- Never generates or executes unrestricted SQL or arbitrary code.

## Evaluation
Reproducible evaluation tests live in `backend/tests/test_intelligence_ml.py` (`pytest -m ml`) verifying outlier recall on injected anomalies and drift detection sensitivity on controlled distribution shifts.
