# Data Lineage

Lineage graphs (`lineage_nodes`, `lineage_edges`) track source-to-target and transformation relationships across datasets and pipelines.

- Pipeline executions automatically link `source_dataset -> consumed_by -> pipeline -> produced -> target_dataset` with `run_id` and `version_id` metadata.
- `/api/v1/datasets/{dataset_id}/lineage` performs a cycle-safe, depth-bounded (5 hops) BFS inside the caller's tenant.
- `/api/v1/lineage/graph` supplies the full tenant graph for the React SVG lineage explorer.
