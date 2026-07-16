"""
run_analysis.py
---------------
Loads the CSVs into an in-memory SQL database (DuckDB), runs the queries
from sql/02_queries.sql, prints the results, and runs the A/B test.

Why DuckDB?
  It speaks standard SQL (very close to Postgres) and runs from a single
  pip install, so anyone can clone the repo and reproduce the analysis.
  In production, the same queries would run against Postgres / YugabyteDB.

Run:
  python run_analysis.py
"""

from pathlib import Path
import duckdb
import math

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

print("Loading data into DuckDB...")
con = duckdb.connect(":memory:")

# Schema
con.execute((ROOT / "sql" / "01_schema.sql").read_text())

# Load each CSV into its table
for table in ["users", "events", "subscriptions", "experiments"]:
    csv_path = DATA / f"{table}.csv"
    con.execute(f"COPY {table} FROM '{csv_path}' (HEADER, AUTO_DETECT TRUE);")
    n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"  {table:14s} {n:>7,} rows")


def show(title, sql):
    """Run a query and pretty-print the result."""
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)
    print(con.execute(sql).fetchdf().to_string(index=False))


# ---------- Q2: build the user_funnel view ----------
con.execute("""
CREATE OR REPLACE VIEW user_funnel AS
SELECT
    u.user_id,
    u.signup_at,
    u.signup_source,
    u.country,
    MIN(CASE WHEN e.event_name = 'verify_email'   THEN e.event_at END) AS verified_at,
    MIN(CASE WHEN e.event_name = 'create_project' THEN e.event_at END) AS project_at,
    MIN(CASE WHEN e.event_name = 'first_run'      THEN e.event_at END) AS activated_at,
    MIN(CASE WHEN e.event_name = 'invite_team'    THEN e.event_at END) AS invited_at,
    MIN(CASE WHEN e.event_name = 'upgrade_paid'   THEN e.event_at END) AS upgraded_at
FROM users u
LEFT JOIN events e ON e.user_id = u.user_id
GROUP BY u.user_id, u.signup_at, u.signup_source, u.country;
""")

# ---------- Q1: weekly signups by source ----------
show("Q1. Weekly signups by source (last 8 weeks shown)", """
SELECT
    DATE_TRUNC('week', signup_at)::DATE AS signup_week,
    signup_source,
    COUNT(*) AS signups
FROM users
GROUP BY 1, 2
ORDER BY 1 DESC, 2
LIMIT 24;
""")

# ---------- Q3: overall funnel ----------
show("Q3. Overall funnel — counts and percent of signups", """
SELECT
    COUNT(*)                                              AS signups,
    COUNT(verified_at)                                    AS verified,
    COUNT(project_at)                                     AS created_project,
    COUNT(activated_at)                                   AS activated,
    COUNT(invited_at)                                     AS invited_team,
    COUNT(upgraded_at)                                    AS upgraded,
    ROUND(100.0 * COUNT(verified_at)   / COUNT(*), 1)     AS pct_verified,
    ROUND(100.0 * COUNT(project_at)    / COUNT(*), 1)     AS pct_project,
    ROUND(100.0 * COUNT(activated_at)  / COUNT(*), 1)     AS pct_activated,
    ROUND(100.0 * COUNT(invited_at)    / COUNT(*), 1)     AS pct_invited,
    ROUND(100.0 * COUNT(upgraded_at)   / COUNT(*), 1)     AS pct_upgraded
FROM user_funnel;
""")

# ---------- Q4: step-over-step drop-off ----------
show("Q4. Step-over-step conversion (where users leak the most)", """
SELECT
    ROUND(100.0 * COUNT(verified_at)  / COUNT(*),                          1) AS signup_to_verify,
    ROUND(100.0 * COUNT(project_at)   / NULLIF(COUNT(verified_at), 0),     1) AS verify_to_project,
    ROUND(100.0 * COUNT(activated_at) / NULLIF(COUNT(project_at), 0),      1) AS project_to_activate,
    ROUND(100.0 * COUNT(invited_at)   / NULLIF(COUNT(activated_at), 0),    1) AS activate_to_invite,
    ROUND(100.0 * COUNT(upgraded_at)  / NULLIF(COUNT(invited_at), 0),      1) AS invite_to_paid
FROM user_funnel;
""")

# ---------- Q5: by source ----------
show("Q5. Conversion by acquisition source", """
SELECT
    signup_source,
    COUNT(*)                                              AS signups,
    COUNT(activated_at)                                   AS activated,
    COUNT(upgraded_at)                                    AS paid,
    ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1)      AS pct_activated,
    ROUND(100.0 * COUNT(upgraded_at)  / COUNT(*), 1)      AS pct_paid
FROM user_funnel
GROUP BY signup_source
ORDER BY pct_paid DESC;
""")

# ---------- Q6: time to activate ----------
show("Q6. Time-to-activate (median and quartiles, in hours)", """
SELECT
    ROUND(QUANTILE_CONT(hours, 0.25), 1) AS p25_hours,
    ROUND(QUANTILE_CONT(hours, 0.50), 1) AS median_hours,
    ROUND(QUANTILE_CONT(hours, 0.75), 1) AS p75_hours
FROM (
    SELECT EXTRACT(EPOCH FROM (activated_at - signup_at)) / 3600.0 AS hours
    FROM user_funnel
    WHERE activated_at IS NOT NULL
);
""")

# ---------- Q7: cohort activation by signup week ----------
show("Q7. Cohort activation by signup week (last 8 weeks)", """
SELECT
    DATE_TRUNC('week', signup_at)::DATE             AS cohort_week,
    COUNT(*)                                        AS cohort_size,
    COUNT(activated_at)                             AS activated,
    ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1) AS pct_activated
FROM user_funnel
GROUP BY 1
ORDER BY 1 DESC
LIMIT 8;
""")

# ---------- Q8: A/B test cell counts ----------
show("Q8. A/B test: onboarding_v2 — activation rate by variant", """
SELECT
    x.variant,
    COUNT(*)                                                  AS users,
    COUNT(f.activated_at)                                     AS activated,
    ROUND(100.0 * COUNT(f.activated_at) / COUNT(*), 1)        AS pct_activated
FROM experiments x
JOIN user_funnel f ON f.user_id = x.user_id
WHERE x.experiment_key = 'onboarding_v2'
GROUP BY x.variant
ORDER BY x.variant;
""")


# =====================================================================
# A/B test: two-proportion z-test
# =====================================================================
# We want to know: is the activation rate in 'guided_onboarding' really
# higher than in 'control', or could the difference be due to chance?
#
# H0 (null):     The two variants have the same true activation rate.
# H1 (alt):      The variants have different activation rates (two-sided).
#
# We use a two-proportion z-test because:
#   - The outcome is binary (activated yes/no)
#   - We have two independent groups
#   - Sample sizes per group are large enough (> 30) that the normal
#     approximation is reasonable
#
# Formula:
#   pooled_p = (x1 + x2) / (n1 + n2)
#   SE       = sqrt(pooled_p * (1 - pooled_p) * (1/n1 + 1/n2))
#   z        = (p1 - p2) / SE
#   p-value  = 2 * (1 - Phi(|z|))    (two-sided)
# =====================================================================
print("\n" + "=" * 72)
print("A/B test — two-proportion z-test")
print("=" * 72)

ab = con.execute("""
SELECT
    x.variant,
    COUNT(*)                  AS n,
    COUNT(f.activated_at)     AS activated
FROM experiments x
JOIN user_funnel f ON f.user_id = x.user_id
WHERE x.experiment_key = 'onboarding_v2'
GROUP BY x.variant
""").fetchall()

cells = {row[0]: {"n": row[1], "activated": row[2]} for row in ab}
c = cells["control"]
g = cells["guided_onboarding"]

p_c = c["activated"] / c["n"]
p_g = g["activated"] / g["n"]
diff_pp = (p_g - p_c) * 100

pooled = (c["activated"] + g["activated"]) / (c["n"] + g["n"])
se = math.sqrt(pooled * (1 - pooled) * (1 / c["n"] + 1 / g["n"]))
z = (p_g - p_c) / se if se > 0 else 0.0

# Approximation of the two-sided p-value from a z-score.
# We use math.erf rather than importing scipy to keep the dependency list short.
p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))

# 95% confidence interval on the difference in proportions
se_diff = math.sqrt(p_c * (1 - p_c) / c["n"] + p_g * (1 - p_g) / g["n"])
ci_lo = (p_g - p_c) - 1.96 * se_diff
ci_hi = (p_g - p_c) + 1.96 * se_diff

print(f"  Control:            {c['activated']:>4} / {c['n']:<4}  =  {p_c*100:5.1f}%")
print(f"  Guided onboarding:  {g['activated']:>4} / {g['n']:<4}  =  {p_g*100:5.1f}%")
print(f"  Observed lift:      {diff_pp:+.2f} percentage points")
print(f"  95% CI on lift:     [{ci_lo*100:+.2f} pp, {ci_hi*100:+.2f} pp]")
print(f"  z-statistic:        {z:.3f}")
print(f"  p-value (2-sided):  {p_value:.4f}")
print()
if p_value < 0.05:
    print("  Result: statistically significant at alpha = 0.05.")
    print("  Recommendation: roll out guided_onboarding to all new users,")
    print("  then monitor downstream metrics (paid conversion, retention).")
else:
    print("  Result: not statistically significant at alpha = 0.05.")
    print("  Recommendation: do not roll out yet. Either run the test")
    print("  longer to gather more data, or revisit the variant design.")

print()
