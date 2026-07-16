"""
prepare_looker_data.py
----------------------
Looker Studio works best with a single wide table (one row per user,
all attributes flattened). This script joins our tables into one CSV
that you can upload directly to Looker Studio.

Run:
    python prepare_looker_data.py

Output:
    data/looker_user_funnel.csv  — one row per user, ready for Looker
"""
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

con = duckdb.connect(":memory:")
con.execute((ROOT / "sql" / "01_schema.sql").read_text())
for t in ["users", "events", "subscriptions", "experiments"]:
    con.execute(f"COPY {t} FROM '{DATA / f'{t}.csv'}' (HEADER, AUTO_DETECT TRUE);")

# Build a wide user-level table that has everything Looker needs in one place
print("Building flat user table for Looker...")
con.execute("""
CREATE TABLE looker_user_funnel AS
WITH funnel AS (
    SELECT
        u.user_id,
        u.signup_at,
        u.country,
        u.signup_source,
        DATE_TRUNC('week', u.signup_at)::DATE AS signup_week,
        MIN(CASE WHEN e.event_name = 'verify_email'   THEN e.event_at END) AS verified_at,
        MIN(CASE WHEN e.event_name = 'create_project' THEN e.event_at END) AS project_at,
        MIN(CASE WHEN e.event_name = 'first_run'      THEN e.event_at END) AS activated_at,
        MIN(CASE WHEN e.event_name = 'invite_team'    THEN e.event_at END) AS invited_at,
        MIN(CASE WHEN e.event_name = 'upgrade_paid'   THEN e.event_at END) AS upgraded_at
    FROM users u
    LEFT JOIN events e ON e.user_id = u.user_id
    GROUP BY u.user_id, u.signup_at, u.country, u.signup_source
)
SELECT
    f.user_id,
    f.signup_at,
    f.signup_week,
    f.country,
    f.signup_source,

    -- Boolean step flags — easier for Looker to chart than NULLs
    (f.verified_at  IS NOT NULL) AS reached_verify,
    (f.project_at   IS NOT NULL) AS reached_project,
    (f.activated_at IS NOT NULL) AS reached_activated,
    (f.invited_at   IS NOT NULL) AS reached_invite,
    (f.upgraded_at  IS NOT NULL) AS reached_paid,

    -- Timestamps
    f.verified_at,
    f.activated_at,
    f.upgraded_at,

    -- Time-to-activate in hours (NULL if not activated)
    CASE WHEN f.activated_at IS NOT NULL
         THEN EXTRACT(EPOCH FROM (f.activated_at - f.signup_at)) / 3600.0
    END AS hours_to_activate,

    -- Subscription details
    s.plan,
    COALESCE(s.mrr_usd, 0) AS mrr_usd,

    -- A/B test variant (NULL if user not in test)
    x.variant AS ab_variant
FROM funnel f
LEFT JOIN subscriptions s ON s.user_id = f.user_id
LEFT JOIN experiments   x ON x.user_id = f.user_id AND x.experiment_key = 'onboarding_v2';
""")

# Export
out = DATA / "looker_user_funnel.csv"
con.execute(f"COPY looker_user_funnel TO '{out}' (HEADER, DELIMITER ',');")
rows = con.execute("SELECT COUNT(*) FROM looker_user_funnel").fetchone()[0]
print(f"  -> {out} ({rows:,} rows)")
print("\nUpload this CSV to Looker Studio as your data source.")
