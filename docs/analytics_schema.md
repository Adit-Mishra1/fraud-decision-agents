# Analytics schema

Source database: `/mnt/c/Users/Tushar Gupta/Desktop/Project/Fraud Detection/data/analytics.duckdb`. Generated read-only by `scripts/document_schema.py`.

## Tables

- `features` — 6362620 rows
- `partitions` — 6362620 rows
- `transactions` — 6362620 rows

### `features`

| column | type |
|---|---|
| `txn_id` | `BIGINT` |
| `step` | `BIGINT` |
| `type` | `VARCHAR` |
| `amount` | `DOUBLE` |
| `nameOrig` | `VARCHAR` |
| `oldbalanceOrg` | `DOUBLE` |
| `newbalanceOrig` | `DOUBLE` |
| `nameDest` | `VARCHAR` |
| `oldbalanceDest` | `DOUBLE` |
| `newbalanceDest` | `DOUBLE` |
| `amount_log1p` | `DOUBLE` |
| `is_transfer` | `BOOLEAN` |
| `is_cash_out` | `BOOLEAN` |
| `is_payment` | `BOOLEAN` |
| `is_debit` | `BOOLEAN` |
| `is_cash_in` | `BOOLEAN` |
| `step_mod_24` | `BIGINT` |
| `step_div_24` | `BIGINT` |
| `amount_to_oldbalance_org` | `DOUBLE` |
| `orig_balance_zero_before` | `BOOLEAN` |
| `dest_balance_zero_before` | `BOOLEAN` |
| `orig_balance_drained` | `BOOLEAN` |
| `dest_balance_zero_after` | `BOOLEAN` |
| `dest_is_merchant` | `BOOLEAN` |
| `orig_balance_mismatch` | `BOOLEAN` |
| `dest_balance_mismatch` | `BOOLEAN` |
| `orig_prior_txn_count` | `BIGINT` |
| `orig_prior_amount_sum` | `DOUBLE` |
| `orig_prior_amount_mean` | `DOUBLE` |
| `orig_prior_amount_max` | `DOUBLE` |
| `orig_prior_amount_min` | `DOUBLE` |
| `orig_prior_step_last` | `BIGINT` |
| `orig_steps_since_last` | `BIGINT` |
| `dest_prior_txn_count` | `BIGINT` |
| `dest_prior_amount_sum` | `DOUBLE` |
| `dest_prior_amount_mean` | `DOUBLE` |
| `dest_prior_amount_max` | `DOUBLE` |
| `dest_prior_amount_min` | `DOUBLE` |
| `dest_prior_step_last` | `BIGINT` |
| `dest_steps_since_last` | `BIGINT` |
| `orig_seen_before` | `BOOLEAN` |
| `orig_has_prior_amount` | `BOOLEAN` |
| `orig_amount_vs_prior_mean` | `DOUBLE` |
| `new_destination_indicator` | `BOOLEAN` |
| `dest_amount_vs_prior_mean` | `DOUBLE` |

### `partitions`

| column | type |
|---|---|
| `txn_id` | `BIGINT` |
| `step` | `BIGINT` |
| `split` | `VARCHAR` |

### `transactions`

| column | type |
|---|---|
| `txn_id` | `BIGINT` |
| `step` | `BIGINT` |
| `type` | `VARCHAR` |
| `amount` | `DOUBLE` |
| `nameOrig` | `VARCHAR` |
| `oldbalanceOrg` | `DOUBLE` |
| `newbalanceOrig` | `DOUBLE` |
| `nameDest` | `VARCHAR` |
| `oldbalanceDest` | `DOUBLE` |
| `newbalanceDest` | `DOUBLE` |

## Agent-visible views

### `duckdb_columns`

| column | type |
|---|---|
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `schema_name` | `VARCHAR` |
| `schema_oid` | `BIGINT` |
| `table_name` | `VARCHAR` |
| `table_oid` | `BIGINT` |
| `column_name` | `VARCHAR` |
| `column_index` | `INTEGER` |
| `comment` | `VARCHAR` |
| `internal` | `BOOLEAN` |
| `column_default` | `VARCHAR` |
| `is_nullable` | `BOOLEAN` |
| `data_type` | `VARCHAR` |
| `data_type_id` | `BIGINT` |
| `character_maximum_length` | `INTEGER` |
| `numeric_precision` | `INTEGER` |
| `numeric_precision_radix` | `INTEGER` |
| `numeric_scale` | `INTEGER` |
| `tags` | `MAP(VARCHAR, VARCHAR)` |
| `is_generated` | `BOOLEAN` |
| `generation_expression` | `VARCHAR` |

### `duckdb_constraints`

| column | type |
|---|---|
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `schema_name` | `VARCHAR` |
| `schema_oid` | `BIGINT` |
| `table_name` | `VARCHAR` |
| `table_oid` | `BIGINT` |
| `constraint_index` | `BIGINT` |
| `constraint_type` | `VARCHAR` |
| `constraint_text` | `VARCHAR` |
| `expression` | `VARCHAR` |
| `constraint_column_indexes` | `BIGINT[]` |
| `constraint_column_names` | `VARCHAR[]` |
| `constraint_name` | `VARCHAR` |
| `referenced_table` | `VARCHAR` |
| `referenced_column_names` | `VARCHAR[]` |

### `duckdb_databases`

| column | type |
|---|---|
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `path` | `VARCHAR` |
| `comment` | `VARCHAR` |
| `tags` | `MAP(VARCHAR, VARCHAR)` |
| `internal` | `BOOLEAN` |
| `type` | `VARCHAR` |
| `readonly` | `BOOLEAN` |
| `encrypted` | `BOOLEAN` |
| `cipher` | `VARCHAR` |
| `options` | `MAP(VARCHAR, VARCHAR)` |

### `duckdb_indexes`

| column | type |
|---|---|
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `schema_name` | `VARCHAR` |
| `schema_oid` | `BIGINT` |
| `index_name` | `VARCHAR` |
| `index_oid` | `BIGINT` |
| `table_name` | `VARCHAR` |
| `table_oid` | `BIGINT` |
| `comment` | `VARCHAR` |
| `tags` | `MAP(VARCHAR, VARCHAR)` |
| `is_unique` | `BOOLEAN` |
| `is_primary` | `BOOLEAN` |
| `expressions` | `VARCHAR` |
| `sql` | `VARCHAR` |

### `duckdb_logs`

| column | type |
|---|---|
| `context_id` | `UBIGINT` |
| `scope` | `VARCHAR` |
| `connection_id` | `UBIGINT` |
| `transaction_id` | `UBIGINT` |
| `query_id` | `UBIGINT` |
| `thread_id` | `UBIGINT` |
| `timestamp` | `TIMESTAMP WITH TIME ZONE` |
| `type` | `VARCHAR` |
| `log_level` | `VARCHAR` |
| `message` | `VARCHAR` |

### `duckdb_schemas`

| column | type |
|---|---|
| `oid` | `BIGINT` |
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `schema_name` | `VARCHAR` |
| `comment` | `VARCHAR` |
| `tags` | `MAP(VARCHAR, VARCHAR)` |
| `internal` | `BOOLEAN` |
| `sql` | `VARCHAR` |
| `parent_schema` | `VARCHAR` |
| `parent_schema_oid` | `BIGINT` |

### `duckdb_tables`

| column | type |
|---|---|
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `schema_name` | `VARCHAR` |
| `schema_oid` | `BIGINT` |
| `table_name` | `VARCHAR` |
| `table_oid` | `BIGINT` |
| `comment` | `VARCHAR` |
| `tags` | `MAP(VARCHAR, VARCHAR)` |
| `internal` | `BOOLEAN` |
| `temporary` | `BOOLEAN` |
| `has_primary_key` | `BOOLEAN` |
| `estimated_size` | `BIGINT` |
| `column_count` | `BIGINT` |
| `index_count` | `BIGINT` |
| `check_constraint_count` | `BIGINT` |
| `sql` | `VARCHAR` |

### `duckdb_types`

| column | type |
|---|---|
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `schema_name` | `VARCHAR` |
| `schema_oid` | `BIGINT` |
| `type_oid` | `BIGINT` |
| `type_name` | `VARCHAR` |
| `type_size` | `BIGINT` |
| `logical_type` | `VARCHAR` |
| `type_category` | `VARCHAR` |
| `comment` | `VARCHAR` |
| `tags` | `MAP(VARCHAR, VARCHAR)` |
| `internal` | `BOOLEAN` |
| `extension_name` | `VARCHAR` |
| `labels` | `VARCHAR[]` |
| `parameters` | `VARCHAR[]` |
| `parameter_types` | `VARCHAR[]` |
| `varargs` | `VARCHAR` |

### `duckdb_views`

| column | type |
|---|---|
| `database_name` | `VARCHAR` |
| `database_oid` | `BIGINT` |
| `schema_name` | `VARCHAR` |
| `schema_oid` | `BIGINT` |
| `view_name` | `VARCHAR` |
| `view_oid` | `BIGINT` |
| `comment` | `VARCHAR` |
| `tags` | `MAP(VARCHAR, VARCHAR)` |
| `internal` | `BOOLEAN` |
| `temporary` | `BOOLEAN` |
| `column_count` | `BIGINT` |
| `sql` | `VARCHAR` |
| `is_bound` | `BOOLEAN` |

### `pragma_database_list`

| column | type |
|---|---|
| `seq` | `BIGINT` |
| `name` | `VARCHAR` |
| `file` | `VARCHAR` |

### `sqlite_master`

| column | type |
|---|---|
| `type` | `VARCHAR` |
| `name` | `VARCHAR` |
| `tbl_name` | `VARCHAR` |
| `rootpage` | `INTEGER` |
| `sql` | `VARCHAR` |

### `sqlite_schema`

| column | type |
|---|---|
| `type` | `VARCHAR` |
| `name` | `VARCHAR` |
| `tbl_name` | `VARCHAR` |
| `rootpage` | `INTEGER` |
| `sql` | `VARCHAR` |

### `sqlite_temp_master`

| column | type |
|---|---|
| `type` | `VARCHAR` |
| `name` | `VARCHAR` |
| `tbl_name` | `VARCHAR` |
| `rootpage` | `INTEGER` |
| `sql` | `VARCHAR` |

### `sqlite_temp_schema`

| column | type |
|---|---|
| `type` | `VARCHAR` |
| `name` | `VARCHAR` |
| `tbl_name` | `VARCHAR` |
| `rootpage` | `INTEGER` |
| `sql` | `VARCHAR` |

### `v_account_history`

| column | type |
|---|---|
| `txn_id` | `BIGINT` |
| `nameOrig` | `VARCHAR` |
| `step` | `BIGINT` |
| `orig_prior_txn_count` | `BIGINT` |
| `orig_prior_amount_sum` | `DOUBLE` |
| `orig_prior_amount_mean` | `DOUBLE` |
| `orig_prior_amount_max` | `DOUBLE` |
| `orig_prior_amount_min` | `DOUBLE` |
| `orig_prior_step_last` | `BIGINT` |
| `orig_steps_since_last` | `BIGINT` |
| `orig_seen_before` | `BOOLEAN` |
| `orig_amount_vs_prior_mean` | `DOUBLE` |

### `v_destination_profile`

| column | type |
|---|---|
| `txn_id` | `BIGINT` |
| `nameDest` | `VARCHAR` |
| `step` | `BIGINT` |
| `dest_prior_txn_count` | `BIGINT` |
| `dest_prior_amount_sum` | `DOUBLE` |
| `dest_prior_amount_mean` | `DOUBLE` |
| `dest_prior_amount_max` | `DOUBLE` |
| `dest_prior_amount_min` | `DOUBLE` |
| `dest_prior_step_last` | `BIGINT` |
| `dest_steps_since_last` | `BIGINT` |
| `new_destination_indicator` | `BOOLEAN` |
| `dest_is_merchant` | `BOOLEAN` |
| `dest_amount_vs_prior_mean` | `DOUBLE` |

### `v_transactions`

| column | type |
|---|---|
| `txn_id` | `BIGINT` |
| `step` | `BIGINT` |
| `type` | `VARCHAR` |
| `amount` | `DOUBLE` |
| `nameOrig` | `VARCHAR` |
| `oldbalanceOrg` | `DOUBLE` |
| `nameDest` | `VARCHAR` |
| `oldbalanceDest` | `DOUBLE` |

## Safety

- agent-visible views: ['v_account_history', 'v_destination_profile', 'v_transactions']
- no `isFraud` / `isFlaggedFraud` in any table or view agent-facing output; labels are protected (`data/protected/labels.parquet`, `data/protected/training.parquet`).
- agent views expose no post-transaction `newbalance*`.
- `txn_id` is a stable transaction identifier; `split` is chronological whole-step.
