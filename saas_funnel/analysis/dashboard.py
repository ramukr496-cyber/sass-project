"""
dashboard.py
------------
Interactive web dashboard for the SaaS funnel project.
Runs in your browser locally.

Install once:
    pip install streamlit plotly

Run:
    streamlit run dashboard.py

Then open the URL it prints (usually http://localhost:8501).
"""
import math
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# -------------------------------------------------------------
# Page config
# -------------------------------------------------------------
st.set_page_config(
    page_title="SaaS Funnel Analytics",
    page_icon="📊",
    layout="wide",
)

# -------------------------------------------------------------
# Load data into DuckDB (cached so it only runs once)
# -------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


@st.cache_resource
def load_db():
    con = duckdb.connect(":memory:")
    con.execute((ROOT / "sql" / "01_schema.sql").read_text())
    for table in ["users", "events", "subscriptions", "experiments"]:
        con.execute(
            f"COPY {table} FROM '{DATA / f'{table}.csv'}' (HEADER, AUTO_DETECT TRUE);"
        )
    con.execute("""
        CREATE OR REPLACE VIEW user_funnel AS
        SELECT
            u.user_id, u.signup_at, u.signup_source, u.country,
            MIN(CASE WHEN e.event_name = 'verify_email'   THEN e.event_at END) AS verified_at,
            MIN(CASE WHEN e.event_name = 'create_project' THEN e.event_at END) AS project_at,
            MIN(CASE WHEN e.event_name = 'first_run'      THEN e.event_at END) AS activated_at,
            MIN(CASE WHEN e.event_name = 'invite_team'    THEN e.event_at END) AS invited_at,
            MIN(CASE WHEN e.event_name = 'upgrade_paid'   THEN e.event_at END) AS upgraded_at
        FROM users u
        LEFT JOIN events e ON e.user_id = u.user_id
        GROUP BY u.user_id, u.signup_at, u.signup_source, u.country;
    """)
    return con


con = load_db()

def q(sql: str) -> pd.DataFrame:
    return con.execute(sql).fetchdf()


# -------------------------------------------------------------
# HEADER
# -------------------------------------------------------------
st.title("📊 SaaS Funnel Analytics Dashboard")
st.markdown(
    "End-to-end product analytics on a simulated SaaS dataset — "
    "**5,000 users**, **9,200 events**, full funnel + A/B test results."
)
st.markdown("---")


# -------------------------------------------------------------
# KPI ROW
# -------------------------------------------------------------
kpis = q("""
SELECT
    COUNT(*)                                           AS signups,
    COUNT(verified_at)                                 AS verified,
    COUNT(activated_at)                                AS activated,
    COUNT(upgraded_at)                                 AS paid,
    ROUND(100.0 * COUNT(verified_at)  / COUNT(*), 1)   AS pct_verified,
    ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1)   AS pct_activated,
    ROUND(100.0 * COUNT(upgraded_at)  / COUNT(*), 2)   AS pct_paid
FROM user_funnel
""").iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Signups",     f"{int(kpis.signups):,}")
c2.metric("Verified",          f"{int(kpis.verified):,}",   f"{kpis.pct_verified}%")
c3.metric("Activated",         f"{int(kpis.activated):,}",  f"{kpis.pct_activated}%")
c4.metric("Paid Customers",    f"{int(kpis.paid):,}",       f"{kpis.pct_paid}%")

st.markdown("---")


# -------------------------------------------------------------
# SECTION 1 — Funnel chart
# -------------------------------------------------------------
st.header("Signup → Paid Funnel")
st.caption("How users drop off at each step of the product journey.")

funnel_df = q("""
SELECT 'Signup'          AS step, COUNT(*)            AS users, 1 AS ord FROM user_funnel
UNION ALL
SELECT 'Verified email',           COUNT(verified_at),       2 FROM user_funnel
UNION ALL
SELECT 'Created project',          COUNT(project_at),        3 FROM user_funnel
UNION ALL
SELECT 'Activated (first run)',    COUNT(activated_at),      4 FROM user_funnel
UNION ALL
SELECT 'Invited team',             COUNT(invited_at),        5 FROM user_funnel
UNION ALL
SELECT 'Paid',                     COUNT(upgraded_at),       6 FROM user_funnel
ORDER BY ord
""")

fig_funnel = go.Figure(go.Funnel(
    y=funnel_df["step"],
    x=funnel_df["users"],
    textinfo="value+percent initial",
    marker={"color": ["#2E75B6"] * 6},
))
fig_funnel.update_layout(height=420, margin=dict(l=20, r=20, t=20, b=20))

col_funnel, col_insight = st.columns([2, 1])
with col_funnel:
    st.plotly_chart(fig_funnel, use_container_width=True)
with col_insight:
    st.markdown("### Key insight")
    st.info(
        "**Biggest leak:** signup → verified email (18% drop). "
        "Only **1.9% of signups become paying customers** — typical for "
        "self-serve SaaS, but the verify → project step (33% drop) is "
        "where a PM should focus first."
    )

st.markdown("---")


# -------------------------------------------------------------
# SECTION 2 — Step-over-step conversion
# -------------------------------------------------------------
st.header("Step-Over-Step Conversion")
st.caption("Of users who reached step N, what % made it to step N+1?")

step_df = q("""
SELECT 'Signup → Verify'         AS step, ROUND(100.0 * COUNT(verified_at)  / COUNT(*),                          1) AS rate, 1 AS ord FROM user_funnel
UNION ALL
SELECT 'Verify → Project',                ROUND(100.0 * COUNT(project_at)   / NULLIF(COUNT(verified_at), 0),     1),    2 FROM user_funnel
UNION ALL
SELECT 'Project → Activate',              ROUND(100.0 * COUNT(activated_at) / NULLIF(COUNT(project_at), 0),      1),    3 FROM user_funnel
UNION ALL
SELECT 'Activate → Invite',               ROUND(100.0 * COUNT(invited_at)   / NULLIF(COUNT(activated_at), 0),    1),    4 FROM user_funnel
UNION ALL
SELECT 'Invite → Paid',                   ROUND(100.0 * COUNT(upgraded_at)  / NULLIF(COUNT(invited_at), 0),      1),    5 FROM user_funnel
ORDER BY ord
""")

fig_step = px.bar(
    step_df, x="step", y="rate",
    text="rate", color="rate", color_continuous_scale="Blues",
    labels={"rate": "Conversion %", "step": ""},
)
fig_step.update_traces(texttemplate="%{text}%", textposition="outside")
fig_step.update_layout(height=380, showlegend=False, coloraxis_showscale=False)
st.plotly_chart(fig_step, use_container_width=True)

st.markdown("---")


# -------------------------------------------------------------
# SECTION 3 — Acquisition source breakdown
# -------------------------------------------------------------
st.header("Conversion by Acquisition Source")
st.caption("Which channels bring users who actually activate and pay.")

src_df = q("""
SELECT
    signup_source                                            AS source,
    COUNT(*)                                                 AS signups,
    COUNT(activated_at)                                      AS activated,
    COUNT(upgraded_at)                                       AS paid,
    ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1)         AS pct_activated,
    ROUND(100.0 * COUNT(upgraded_at)  / COUNT(*), 2)         AS pct_paid
FROM user_funnel
GROUP BY signup_source
ORDER BY pct_activated DESC
""")

col_chart, col_table = st.columns([2, 1])
with col_chart:
    fig_src = px.bar(
        src_df, x="source", y="pct_activated",
        text="pct_activated", color="pct_activated",
        color_continuous_scale="Blues",
        labels={"pct_activated": "Activation %", "source": ""},
    )
    fig_src.update_traces(texttemplate="%{text}%", textposition="outside")
    fig_src.update_layout(height=380, showlegend=False, coloraxis_showscale=False)
    st.plotly_chart(fig_src, use_container_width=True)
with col_table:
    st.markdown("### Source details")
    st.dataframe(src_df, hide_index=True, use_container_width=True)

st.warning(
    "**📌 Business recommendation:** GitHub users activate at **47.5%** "
    "vs **18.6%** for paid ads — a 2.5× difference. Shift marketing budget "
    "from paid ads toward GitHub presence (open-source contributions, dev tools)."
)
st.markdown("---")


# -------------------------------------------------------------
# SECTION 4 — Weekly trends
# -------------------------------------------------------------
st.header("Weekly Signup Trend")

weekly_df = q("""
SELECT
    DATE_TRUNC('week', signup_at)::DATE AS week,
    signup_source,
    COUNT(*)                            AS signups
FROM users
GROUP BY 1, 2
ORDER BY 1
""")

fig_week = px.area(
    weekly_df, x="week", y="signups", color="signup_source",
    labels={"signups": "Signups", "week": "Week", "signup_source": "Source"},
)
fig_week.update_layout(height=360)
st.plotly_chart(fig_week, use_container_width=True)

st.markdown("---")


# -------------------------------------------------------------
# SECTION 5 — Cohort activation
# -------------------------------------------------------------
st.header("Cohort Activation Rate")
st.caption("For each weekly signup cohort, what % activated? Is the product getting better over time?")

cohort_df = q("""
SELECT
    DATE_TRUNC('week', signup_at)::DATE              AS cohort_week,
    COUNT(*)                                         AS cohort_size,
    COUNT(activated_at)                              AS activated,
    ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1) AS pct_activated
FROM user_funnel
GROUP BY 1
ORDER BY 1
""")

fig_cohort = px.line(
    cohort_df, x="cohort_week", y="pct_activated",
    markers=True,
    labels={"pct_activated": "% Activated", "cohort_week": "Cohort week"},
)
fig_cohort.update_traces(line=dict(color="#2E75B6", width=3))
fig_cohort.update_layout(height=340)
st.plotly_chart(fig_cohort, use_container_width=True)

st.markdown("---")


# -------------------------------------------------------------
# SECTION 6 — Time-to-activate
# -------------------------------------------------------------
st.header("Time-to-Activate Distribution")
st.caption("How long does it take a new user to reach activation (first_run)?")

tta_df = q("""
SELECT EXTRACT(EPOCH FROM (activated_at - signup_at)) / 3600.0 AS hours
FROM user_funnel
WHERE activated_at IS NOT NULL
""")

c1, c2 = st.columns([2, 1])
with c1:
    fig_tta = px.histogram(
        tta_df, x="hours", nbins=40,
        labels={"hours": "Hours to activate"},
    )
    fig_tta.update_traces(marker_color="#2E75B6")
    fig_tta.update_layout(height=340, showlegend=False)
    st.plotly_chart(fig_tta, use_container_width=True)
with c2:
    quantiles = q("""
        SELECT
            ROUND(QUANTILE_CONT(hours, 0.25), 1) AS p25,
            ROUND(QUANTILE_CONT(hours, 0.50), 1) AS median,
            ROUND(QUANTILE_CONT(hours, 0.75), 1) AS p75
        FROM (
            SELECT EXTRACT(EPOCH FROM (activated_at - signup_at)) / 3600.0 AS hours
            FROM user_funnel
            WHERE activated_at IS NOT NULL
        )
    """).iloc[0]
    st.markdown("### Quantiles (hours)")
    st.metric("25th percentile", f"{quantiles.p25}")
    st.metric("Median",          f"{quantiles['median']}")
    st.metric("75th percentile", f"{quantiles.p75}")
    st.caption("Most users who activate do so within their first day.")

st.markdown("---")


# -------------------------------------------------------------
# SECTION 7 — A/B test
# -------------------------------------------------------------
st.header("🧪 A/B Test: New Onboarding Flow")
st.caption("Does the guided onboarding lift activation vs the current control?")

ab_df = q("""
SELECT
    x.variant,
    COUNT(*)                                                 AS n,
    COUNT(f.activated_at)                                    AS activated,
    100.0 * COUNT(f.activated_at) / COUNT(*)                 AS pct
FROM experiments x
JOIN user_funnel f ON f.user_id = x.user_id
WHERE x.experiment_key = 'onboarding_v2'
GROUP BY x.variant
ORDER BY x.variant
""")

# Two-proportion z-test
c = ab_df[ab_df["variant"] == "control"].iloc[0]
g = ab_df[ab_df["variant"] == "guided_onboarding"].iloc[0]
p_c = c["activated"] / c["n"]
p_g = g["activated"] / g["n"]
diff_pp = (p_g - p_c) * 100
pooled = (c["activated"] + g["activated"]) / (c["n"] + g["n"])
se = math.sqrt(pooled * (1 - pooled) * (1 / c["n"] + 1 / g["n"]))
z = (p_g - p_c) / se
p_value = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
se_diff = math.sqrt(p_c * (1 - p_c) / c["n"] + p_g * (1 - p_g) / g["n"])
ci_lo = (p_g - p_c) - 1.96 * se_diff
ci_hi = (p_g - p_c) + 1.96 * se_diff

# Chart with error bars
errs = [1.96 * math.sqrt(p * (1 - p) / n) * 100
        for p, n in zip([p_c, p_g], [c["n"], g["n"]])]

fig_ab = go.Figure()
fig_ab.add_trace(go.Bar(
    x=["Control", "Guided onboarding"],
    y=[p_c * 100, p_g * 100],
    error_y=dict(type="data", array=errs, visible=True, thickness=2),
    marker_color=["#888888", "#2E75B6"],
    text=[f"{p_c*100:.1f}%", f"{p_g*100:.1f}%"],
    textposition="outside",
    textfont=dict(size=14, color="black"),
))
fig_ab.update_layout(
    height=380,
    yaxis_title="% Activated",
    yaxis_range=[0, max(p_c, p_g) * 130],
    showlegend=False,
    margin=dict(t=20),
)

col_chart, col_stats = st.columns([2, 1])
with col_chart:
    st.plotly_chart(fig_ab, use_container_width=True)
with col_stats:
    st.markdown("### Statistical results")
    st.metric("Observed lift",      f"+{diff_pp:.2f} pp")
    st.metric("95% CI",             f"[+{ci_lo*100:.1f}, +{ci_hi*100:.1f}] pp")
    st.metric("z-statistic",        f"{z:.3f}")
    st.metric("p-value (2-sided)",  f"{p_value:.4f}")

    if p_value < 0.05:
        st.success(
            "**Statistically significant** at α = 0.05.\n\n"
            "**Recommendation:** roll out guided onboarding to all new "
            "users; monitor paid conversion and retention downstream."
        )
    else:
        st.error("Not statistically significant — do not roll out yet.")

with st.expander("How was this calculated?"):
    st.markdown(f"""
**Two-proportion z-test**

- **Null hypothesis (H₀):** both variants have the same true activation rate
- **Alternative (H₁):** the rates are different (two-sided test)

**Steps:**
1. Pool the data: `p_pooled = (x₁ + x₂) / (n₁ + n₂) = {pooled:.4f}`
2. Standard error: `SE = √(p_pooled × (1 - p_pooled) × (1/n₁ + 1/n₂)) = {se:.4f}`
3. Z-score: `z = (p_g - p_c) / SE = {z:.3f}`
4. P-value: `2 × (1 - Φ(|z|)) = {p_value:.4f}`

Since p = {p_value:.4f} < 0.05, we reject H₀ and conclude the lift is real.
""")

st.markdown("---")


# -------------------------------------------------------------
# FOOTER
# -------------------------------------------------------------
st.caption(
    "Built with Python, SQL (DuckDB / PostgreSQL-compatible), Streamlit, and Plotly. "
    "Source code and SQL queries on GitHub."
)
