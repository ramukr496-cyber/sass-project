"""
make_charts.py
--------------
Produces three charts saved as PNGs:
  funnel.png         - the overall signup -> paid funnel
  by_source.png      - activation rate by acquisition source
  ab_test.png        - A/B test result with confidence intervals

Run after run_analysis.py works.
"""
from pathlib import Path
import duckdb
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT  = ROOT / "analysis" / "charts"
OUT.mkdir(exist_ok=True)

con = duckdb.connect(":memory:")
con.execute((ROOT / "sql" / "01_schema.sql").read_text())
for t in ["users", "events", "subscriptions", "experiments"]:
    con.execute(f"COPY {t} FROM '{DATA / f'{t}.csv'}' (HEADER, AUTO_DETECT TRUE);")

con.execute("""
CREATE OR REPLACE VIEW user_funnel AS
SELECT
    u.user_id, u.signup_at, u.signup_source,
    MIN(CASE WHEN e.event_name = 'verify_email'   THEN e.event_at END) AS verified_at,
    MIN(CASE WHEN e.event_name = 'create_project' THEN e.event_at END) AS project_at,
    MIN(CASE WHEN e.event_name = 'first_run'      THEN e.event_at END) AS activated_at,
    MIN(CASE WHEN e.event_name = 'invite_team'    THEN e.event_at END) AS invited_at,
    MIN(CASE WHEN e.event_name = 'upgrade_paid'   THEN e.event_at END) AS upgraded_at
FROM users u
LEFT JOIN events e ON e.user_id = u.user_id
GROUP BY u.user_id, u.signup_at, u.signup_source;
""")

# ---------- Funnel ----------
row = con.execute("""
SELECT COUNT(*) signups,
       COUNT(verified_at) verified,
       COUNT(project_at) created_project,
       COUNT(activated_at) activated,
       COUNT(invited_at) invited,
       COUNT(upgraded_at) paid
FROM user_funnel
""").fetchone()
labels = ["Signup", "Verified email", "Created project", "Activated", "Invited team", "Paid"]
values = list(row)

fig, ax = plt.subplots(figsize=(8, 4.5))
bars = ax.barh(labels[::-1], values[::-1], color="#2E75B6")
for bar, v, total in zip(bars, values[::-1], [values[0]] * len(values)):
    ax.text(bar.get_width() + max(values) * 0.01,
            bar.get_y() + bar.get_height() / 2,
            f"{v:,}  ({100*v/total:.1f}%)",
            va="center", fontsize=9)
ax.set_title("SaaS signup funnel — 5,000 users")
ax.set_xlabel("Users")
ax.set_xlim(0, max(values) * 1.20)
plt.tight_layout()
plt.savefig(OUT / "funnel.png", dpi=150)
plt.close()
print(f"  wrote {OUT / 'funnel.png'}")

# ---------- By source ----------
src = con.execute("""
SELECT signup_source,
       ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1) AS pct_activated
FROM user_funnel
GROUP BY signup_source
ORDER BY pct_activated DESC
""").fetchall()

names = [r[0] for r in src]
pcts  = [r[1] for r in src]
fig, ax = plt.subplots(figsize=(8, 4))
bars = ax.bar(names, pcts, color="#2E75B6")
for bar, p in zip(bars, pcts):
    ax.text(bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.5,
            f"{p}%", ha="center", fontsize=9)
ax.set_title("Activation rate by acquisition source")
ax.set_ylabel("% of signups who activated")
ax.set_ylim(0, max(pcts) * 1.18)
plt.xticks(rotation=15)
plt.tight_layout()
plt.savefig(OUT / "by_source.png", dpi=150)
plt.close()
print(f"  wrote {OUT / 'by_source.png'}")

# ---------- A/B test ----------
ab = con.execute("""
SELECT x.variant,
       COUNT(*) n,
       COUNT(f.activated_at) activated,
       100.0 * COUNT(f.activated_at) / COUNT(*) AS pct
FROM experiments x
JOIN user_funnel f ON f.user_id = x.user_id
WHERE x.experiment_key = 'onboarding_v2'
GROUP BY x.variant
ORDER BY x.variant
""").fetchall()

variants = [r[0] for r in ab]
ns       = [r[1] for r in ab]
xs       = [r[2] for r in ab]
ps       = [r[3] for r in ab]

# 95% CIs on each proportion
import math
def ci(x, n):
    p = x / n
    se = math.sqrt(p * (1 - p) / n)
    return 1.96 * se * 100

errs = [ci(x, n) for x, n in zip(xs, ns)]

fig, ax = plt.subplots(figsize=(7, 4))
bars = ax.bar(variants, ps, yerr=errs, capsize=8, color=["#888888", "#2E75B6"])
for bar, p in zip(bars, ps):
    ax.text(bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.5,
            f"{p:.1f}%", ha="center", fontsize=10, fontweight="bold")
ax.set_title("A/B test: onboarding_v2 — activation rate (95% CI)")
ax.set_ylabel("% of users who activated")
ax.set_ylim(0, max(ps) * 1.30)
plt.tight_layout()
plt.savefig(OUT / "ab_test.png", dpi=150)
plt.close()
print(f"  wrote {OUT / 'ab_test.png'}")
