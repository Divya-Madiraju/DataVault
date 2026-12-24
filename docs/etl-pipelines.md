# ETL Pipelines

DataVault pipelines execute ordered, DAG-validated, parameterized steps (`backend/app/processing/transforms.py`):
`select_columns`, `rename_columns`, `cast_type`, `filter`, `sort`, `deduplicate`, `null_handling`, `group_aggregate`, `date_extract`, `normalize`, and `join`.

- Cycle detection runs before persistence and before execution (`validate_dag_order`).
- Every run records `rows_input`, `rows_output`, `status`, `attempt`, structured `PipelineLog` entries, output `DatasetVersion`, and automatic `LineageNode`/`LineageEdge` updates.
- Arbitrary uploaded code and unrestricted SQL strings are strictly prohibited.
