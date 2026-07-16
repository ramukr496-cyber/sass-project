-- =====================================================================
-- 01_schema.sql
-- Tables for the SaaS funnel project.
-- Dialect: standard SQL, works on PostgreSQL, MySQL 8+, and SQLite.
-- =====================================================================

DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS subscriptions;
DROP TABLE IF EXISTS experiments;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    user_id        VARCHAR(20) PRIMARY KEY,
    signup_at      TIMESTAMP NOT NULL,
    country        VARCHAR(2) NOT NULL,
    signup_source  VARCHAR(20) NOT NULL
);

CREATE TABLE events (
    event_id    VARCHAR(20) PRIMARY KEY,
    user_id     VARCHAR(20) NOT NULL,
    event_name  VARCHAR(40) NOT NULL,
    event_at    TIMESTAMP NOT NULL
);

CREATE TABLE subscriptions (
    user_id     VARCHAR(20) NOT NULL,
    plan        VARCHAR(20) NOT NULL,
    mrr_usd     INTEGER NOT NULL,
    started_at  TIMESTAMP NOT NULL
);

CREATE TABLE experiments (
    user_id         VARCHAR(20) NOT NULL,
    experiment_key  VARCHAR(40) NOT NULL,
    variant         VARCHAR(40) NOT NULL,
    assigned_at     TIMESTAMP NOT NULL
);

-- Indexes for the join patterns we use the most.
-- (user_id, event_at) is a composite index — useful when the planner
-- walks events for one user in time order, which the funnel query does.
CREATE INDEX idx_events_user_time ON events(user_id, event_at);
CREATE INDEX idx_events_name      ON events(event_name);
