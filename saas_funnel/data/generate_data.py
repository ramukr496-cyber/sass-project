"""
generate_data.py
----------------
Creates a small synthetic SaaS dataset to practice product analytics on.

Why synthetic? Real product event data is private. To learn the workflow
(SQL pipeline -> funnel analysis -> A/B test) we generate data that has
the same shape as what a real product team would see.

Outputs four CSV files in the same folder:
  users.csv          5,000 users who signed up over the past 12 months
  events.csv         in-product events (verify, create_project, etc.)
  subscriptions.csv  users who upgraded to a paid plan
  experiments.csv    A/B test assignment for an onboarding test

Run:
  python generate_data.py
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)  # reproducible runs
OUT = Path(__file__).parent

# -------- Config --------
N_USERS = 5000
START = datetime(2025, 5, 1)
END   = datetime(2026, 5, 1)
EXP_START = datetime(2026, 2, 1)  # A/B test ran the last 3 months

SOURCES = ["organic_search", "paid_ads", "github", "referral", "docs", "direct"]
SOURCE_W = [30, 18, 22, 12, 12, 6]
COUNTRIES = ["US", "IN", "GB", "DE", "BR", "JP"]
COUNTRY_W = [35, 25, 10, 10, 10, 10]

# Funnel: each step's base probability (conditional on reaching the previous step)
FUNNEL = [
    ("verify_email",   0.80),
    ("create_project", 0.65),
    ("first_run",      0.60),  # "activation" — user got value from the product
    ("invite_team",    0.30),
    ("upgrade_paid",   0.15),
]

# Per-source multipliers — github & docs users convert better
SRC_MULT = {
    "github": 1.15, "docs": 1.10, "organic_search": 1.00,
    "referral": 1.05, "paid_ads": 0.85, "direct": 0.95,
}

# -------- Helpers --------
def pick(items, weights):
    return random.choices(items, weights=weights, k=1)[0]

def rand_dt(start, end):
    sec = (end - start).total_seconds()
    return start + timedelta(seconds=random.uniform(0, sec))

# -------- USERS --------
print("Generating users...")
users = []
for i in range(N_USERS):
    signup = rand_dt(START, END - timedelta(days=14))
    users.append({
        "user_id": f"u_{i:05d}",
        "signup_at": signup.isoformat(timespec="seconds"),
        "country": pick(COUNTRIES, COUNTRY_W),
        "signup_source": pick(SOURCES, SOURCE_W),
    })

with (OUT / "users.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=users[0].keys())
    w.writeheader(); w.writerows(users)
print(f"  -> users.csv ({len(users):,} rows)")

# -------- A/B TEST ASSIGNMENT --------
# Onboarding A/B test: users who signed up after EXP_START get assigned
# 50/50 to control or guided_onboarding.
print("Generating A/B test assignments...")
experiments = []
exp_variant = {}
for u in users:
    s = datetime.fromisoformat(u["signup_at"])
    if s >= EXP_START:
        v = random.choice(["control", "guided_onboarding"])
        exp_variant[u["user_id"]] = v
        experiments.append({
            "user_id": u["user_id"],
            "experiment_key": "onboarding_v2",
            "variant": v,
            "assigned_at": u["signup_at"],
        })
with (OUT / "experiments.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=experiments[0].keys())
    w.writeheader(); w.writerows(experiments)
print(f"  -> experiments.csv ({len(experiments):,} rows)")

# -------- EVENTS & SUBSCRIPTIONS --------
# For each user, walk the funnel. At each step, check a random number against
# the per-step probability (adjusted for source and for the A/B test lift).
# If they pass, emit the event. If they fail, they drop out of the funnel.
print("Generating events...")
events = []
subs = []
ev_id = 0

for u in users:
    uid = u["user_id"]
    src = u["signup_source"]
    variant = exp_variant.get(uid)
    src_mult = SRC_MULT[src]

    t = datetime.fromisoformat(u["signup_at"])

    for step_name, base_prob in FUNNEL:
        # A/B test lift: guided_onboarding helps the early funnel
        lift = 1.0
        if variant == "guided_onboarding":
            if step_name == "create_project": lift = 1.10
            if step_name == "first_run":      lift = 1.08

        prob = min(0.99, base_prob * src_mult * lift)
        if random.random() > prob:
            break  # user dropped out at this step

        # time between funnel steps: roughly an exponential, mean ~6 hours
        t = t + timedelta(hours=random.expovariate(1 / 6))
        if t > END:
            break

        ev_id += 1
        events.append({
            "event_id": f"e_{ev_id:07d}",
            "user_id": uid,
            "event_name": step_name,
            "event_at": t.isoformat(timespec="seconds"),
        })

        if step_name == "upgrade_paid":
            plan = random.choices(["starter", "pro"], weights=[70, 30])[0]
            mrr = 49 if plan == "starter" else 199
            subs.append({
                "user_id": uid,
                "plan": plan,
                "mrr_usd": mrr,
                "started_at": t.isoformat(timespec="seconds"),
            })

# Sort events by time so the CSV reads naturally
events.sort(key=lambda r: r["event_at"])

with (OUT / "events.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=events[0].keys())
    w.writeheader(); w.writerows(events)
print(f"  -> events.csv ({len(events):,} rows)")

with (OUT / "subscriptions.csv").open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=subs[0].keys())
    w.writeheader(); w.writerows(subs)
print(f"  -> subscriptions.csv ({len(subs):,} rows)")

print("\nDone.")
