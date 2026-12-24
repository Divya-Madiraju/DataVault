# Synthetic Demonstration Datasets

All files in this directory are **100% synthetic** and generated deterministically by `scripts/generate_demo_data.py` (seed=42). They contain **no real customer, financial, or patient information**.

| File | Domain | Scenario |
| --- | --- | --- |
| `customer_transactions_v1_valid.csv` | Customer Transactions | Clean baseline |
| `customer_transactions_v2_drift_dirty.csv` | Customer Transactions | Missing values, duplicates, anomalies, schema & distribution drift |
| `retail_inventory_synthetic.csv` | Retail Inventory | Negative stock validation defects |
| `financial_records_synthetic.csv` | Financial Records | Multi-currency journal entries |
| `iot_sensor_measurements_synthetic.jsonl` | IoT Sensors | JSONL time-series with temperature spikes |
| `healthcare_operations_synthetic.csv` | Healthcare Ops | Synthetic encounters (no real PII/PHI) |
| `operational_metrics_synthetic.csv` | Operational Metrics | Service latency, errors, CPU |
