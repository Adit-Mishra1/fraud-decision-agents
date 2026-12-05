import duckdb

con = duckdb.connect()
path = "data/raw/PS_20174392719_1491204439457_log.csv"

print("OVERALL TIME RANGE:")
print(con.execute(f"""
    SELECT
        MIN(step) AS first_step,
        MAX(step) AS last_step,
        COUNT(DISTINCT step) AS distinct_steps
    FROM read_csv_auto('{path}')
""").df().to_string(index=False))

print("\nTIME DISTRIBUTION BY 10% INTERVALS:")
print(con.execute(f"""
    WITH ranked AS (
        SELECT
            step,
            isFraud,
            NTILE(10) OVER (ORDER BY step) AS time_bucket
        FROM read_csv_auto('{path}')
    )
    SELECT
        time_bucket,
        MIN(step) AS first_step,
        MAX(step) AS last_step,
        COUNT(*) AS transactions,
        SUM(isFraud) AS fraud,
        ROUND(100.0 * SUM(isFraud) / COUNT(*), 4) AS fraud_percentage
    FROM ranked
    GROUP BY time_bucket
    ORDER BY time_bucket
""").df().to_string(index=False))

print("\nBALANCE MISMATCHES WITH ONE-CENT TOLERANCE:")
print(con.execute(f"""
    SELECT
        SUM(CASE
            WHEN ABS(oldbalanceOrg - amount - newbalanceOrig) > 0.01
            THEN 1 ELSE 0
        END) AS origin_mismatches,
        SUM(CASE
            WHEN ABS(oldbalanceDest + amount - newbalanceDest) > 0.01
            THEN 1 ELSE 0
        END) AS destination_mismatches
    FROM read_csv_auto('{path}')
""").df().to_string(index=False))

con.close()
