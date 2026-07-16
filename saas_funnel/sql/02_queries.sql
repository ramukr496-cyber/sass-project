-- =====================================================================
-- 02_queries.sql
-- The 8 analysis queries this project answers.
-- Each one is the answer to a question a product manager would ask.
-- =====================================================================


-- ---------------------------------------------------------------------
-- Q1. How many users signed up each week, and where did they come from?
-- ---------------------------------------------------------------------
-- A weekly trend with source breakdown is usually the first thing a
-- product team wants. DATE_TRUNC bucket the signup timestamp into weeks.
SELECT
    DATE_TRUNC('week', signup_at) AS signup_week,
    signup_source,
    COUNT(*)                      AS signups
FROM users
GROUP BY 1, 2
ORDER BY 1, 2;


-- ---------------------------------------------------------------------
-- Q2. Build a "user funnel" table: one row per user with the timestamp
--     of each step they reached (NULL if they didn't reach it).
-- ---------------------------------------------------------------------
-- This is the foundational query. Everything downstream reads from this.
--
-- Pattern: GROUP BY user_id, then use MIN(...) FILTER (WHERE ...) to
-- pull the earliest timestamp of each event type into its own column.
-- This is much cleaner than joining the events table to itself 5 times.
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
-- Note: used CASE WHEN instead of FILTER (WHERE ...) so this also
-- runs on MySQL, which doesn't support the FILTER syntax.


-- ---------------------------------------------------------------------
-- Q3. Overall funnel: how many users reached each step, and what
--     percent of signups is that?
-- ---------------------------------------------------------------------
SELECT
    COUNT(*)                                                          AS signups,
    COUNT(verified_at)                                                AS verified,
    COUNT(project_at)                                                 AS created_project,
    COUNT(activated_at)                                               AS activated,
    COUNT(invited_at)                                                 AS invited_team,
    COUNT(upgraded_at)                                                AS upgraded,
    ROUND(100.0 * COUNT(verified_at)    / COUNT(*), 1)                AS pct_verified,
    ROUND(100.0 * COUNT(project_at)     / COUNT(*), 1)                AS pct_project,
    ROUND(100.0 * COUNT(activated_at)   / COUNT(*), 1)                AS pct_activated,
    ROUND(100.0 * COUNT(invited_at)     / COUNT(*), 1)                AS pct_invited,
    ROUND(100.0 * COUNT(upgraded_at)    / COUNT(*), 1)                AS pct_upgraded
FROM user_funnel;


-- ---------------------------------------------------------------------
-- Q4. Step-over-step drop-off — what % of users who reached step N
--     went on to reach step N+1?
-- ---------------------------------------------------------------------
-- More useful than absolute conversion from signup, because it shows
-- *which step* leaks users worst.
SELECT
    ROUND(100.0 * COUNT(verified_at)  / COUNT(*), 1)                          AS signup_to_verify,
    ROUND(100.0 * COUNT(project_at)   / NULLIF(COUNT(verified_at), 0),  1)    AS verify_to_project,
    ROUND(100.0 * COUNT(activated_at) / NULLIF(COUNT(project_at), 0),   1)    AS project_to_activate,
    ROUND(100.0 * COUNT(invited_at)   / NULLIF(COUNT(activated_at), 0), 1)    AS activate_to_invite,
    ROUND(100.0 * COUNT(upgraded_at)  / NULLIF(COUNT(invited_at), 0),   1)    AS invite_to_paid
FROM user_funnel;


-- ---------------------------------------------------------------------
-- Q5. Conversion by acquisition source — which channel brings the
--     best users, not just the most users?
-- ---------------------------------------------------------------------
SELECT
    signup_source,
    COUNT(*)                                                  AS signups,
    COUNT(activated_at)                                       AS activated,
    COUNT(upgraded_at)                                        AS paid,
    ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1)          AS pct_activated,
    ROUND(100.0 * COUNT(upgraded_at)  / COUNT(*), 1)          AS pct_paid
FROM user_funnel
GROUP BY signup_source
ORDER BY pct_paid DESC;


-- ---------------------------------------------------------------------
-- Q6. Time-to-activate distribution — how long does it take a user
--     to reach activation, measured in hours from signup?
-- ---------------------------------------------------------------------
SELECT
    user_id,
    signup_source,
    EXTRACT(EPOCH FROM (activated_at - signup_at)) / 3600.0  AS hours_to_activate
FROM user_funnel
WHERE activated_at IS NOT NULL
ORDER BY hours_to_activate;


-- ---------------------------------------------------------------------
-- Q7. Weekly cohort activation — for each week of signups, what %
--     reached activation? Shows whether activation is improving.
-- ---------------------------------------------------------------------
SELECT
    DATE_TRUNC('week', signup_at)                            AS cohort_week,
    COUNT(*)                                                 AS cohort_size,
    COUNT(activated_at)                                      AS activated,
    ROUND(100.0 * COUNT(activated_at) / COUNT(*), 1)         AS pct_activated
FROM user_funnel
GROUP BY 1
ORDER BY 1;


-- ---------------------------------------------------------------------
-- Q8. A/B test results — did the guided_onboarding variant lift
--     activation compared to control?
-- ---------------------------------------------------------------------
-- This is the SQL part; the statistical test happens in Python.
SELECT
    x.variant,
    COUNT(*)                                                 AS users,
    COUNT(f.activated_at)                                    AS activated,
    ROUND(100.0 * COUNT(f.activated_at) / COUNT(*), 1)       AS pct_activated
FROM experiments x
JOIN user_funnel f ON f.user_id = x.user_id
WHERE x.experiment_key = 'onboarding_v2'
GROUP BY x.variant;
