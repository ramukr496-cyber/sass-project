# Looker Studio Dashboard Guide

Step-by-step instructions to build a Looker Studio dashboard for this project. Looker Studio is **free** (it's a Google product) and dashboards can be made public — meaning you can put a real link on your resume.

---

## Why use Looker Studio (in addition to Streamlit)?

| | Streamlit | Looker Studio |
|---|---|---|
| Lives | Locally on your laptop | Online (Google) |
| Cost | Free | Free |
| Best for | Interactive demos in interviews | Public link on resume |
| Skill it proves | Python + dashboard building | Industry-standard BI tool (what real PMs use) |

You should do **both**. The resume line says "Streamlit and Looker Studio" — and both will be true.

---

## Step 1: Prepare the data file

If you haven't yet, run:

```bash
python analysis/prepare_looker_data.py
```

This creates `data/looker_user_funnel.csv` — a single flat table with 5,000 rows, one per user. Looker Studio works best with flat tables.

---

## Step 2: Open Looker Studio

1. Go to **https://lookerstudio.google.com**
2. Sign in with any Google account (Gmail works)
3. Click **"+ Create"** → **"Report"**

---

## Step 3: Connect your data

1. In the data source picker, choose **"File Upload"**
2. Click **"Select a file from your computer"**
3. Upload `data/looker_user_funnel.csv`
4. Click **"Upload"** then **"Add to report"**

Your data is now in Looker Studio.

---

## Step 4: Build the 4 charts

Looker Studio shows a blank page. You'll add charts one at a time using the **"Add a chart"** menu in the toolbar.

### Chart 1: Scorecards (the KPI row at the top)

These are the big numbers that go at the top of the dashboard.

1. **Add a chart → Scorecard**
2. Drag it to the top-left
3. In the right panel:
   - **Metric:** `Record Count` → rename to "Total Signups"
4. Repeat 3 more times for:
   - "Activated" — Metric: `reached_activated` (sum), or `Record Count` filtered to `reached_activated = true`
   - "Paid" — `reached_paid` (sum)
   - "Activation Rate %" — `reached_activated` set as `% of total`

### Chart 2: Funnel as horizontal bar chart

Looker Studio doesn't have a built-in funnel chart, but a horizontal bar chart works perfectly.

1. **Add a chart → Bar chart → Horizontal**
2. **Dimension:** create a calculated field (see below) — leave blank for now
3. Or simpler: use **5 scorecards in a row** showing each funnel step's count and percentage

**Easiest approach:** Use a **table** instead.
1. **Add a chart → Table**
2. Drag fields into "Metrics":
   - Record Count (label: Signups)
   - reached_verify (Sum, label: Verified)
   - reached_project (Sum, label: Created Project)
   - reached_activated (Sum, label: Activated)
   - reached_invite (Sum, label: Invited Team)
   - reached_paid (Sum, label: Paid)

### Chart 3: Conversion by acquisition source

1. **Add a chart → Bar chart**
2. **Dimension:** `signup_source`
3. **Metric:** `reached_activated` (Sum) → set to "Percent of max" in display options
4. **Sort:** by metric, descending
5. In the **Style** tab, change colors to a blue gradient

### Chart 4: Weekly signup trend

1. **Add a chart → Time series chart**
2. **Date range dimension:** `signup_at`
3. **Dimension (breakdown):** `signup_source`
4. **Metric:** Record Count

### Chart 5: A/B test results

1. **Add a chart → Bar chart**
2. **Dimension:** `ab_variant`
3. **Metric:** `reached_activated` set to "Percent of max"
4. Add a **Filter** in the right panel: `ab_variant` IS NOT NULL
5. This will show two bars: control vs guided_onboarding

---

## Step 5: Style it

In the toolbar:

1. **Theme and Layout** → pick the "Simple Light" theme
2. **Add a Text element** at the top → title: "SaaS Funnel Analytics — by Ramalingaiah K R"
3. Resize charts so they fit nicely on the page
4. Add a second text element below the title with a 1-line description

---

## Step 6: Make it public (this is what goes on your resume)

1. Click **"Share"** in the top-right
2. Click **"Manage access"**
3. Under "General access", change from "Restricted" to **"Anyone with the link → Viewer"**
4. Copy the link
5. Add it to your resume and GitHub README

---

## Step 7: Add to your resume and GitHub

In your resume, the project bullet becomes:

> *"Built a **Looker Studio dashboard** ([live link](your-link-here)) with funnel, weekly trend, source-breakdown, and A/B test tiles."*

In the GitHub README, add a screenshot of the dashboard and the live link near the top:

```markdown
## Live Dashboard
[View on Looker Studio](your-link-here)

![Dashboard screenshot](docs/looker_screenshot.png)
```

To get the screenshot: open your dashboard, press the Windows Snipping Tool (Win+Shift+S), capture the dashboard, save as PNG.

---

## Troubleshooting

**"My CSV upload failed"** — Looker Studio has a 100MB file limit. Our CSV is ~600KB, so this shouldn't happen unless the upload was interrupted.

**"Dates aren't being recognized"** — In the data source panel, click the data type icon next to `signup_at` and change it from "Text" to "Date & Time".

**"Booleans are showing as 0/1"** — That's fine for percentage calculations. Just rename the metric label.

---

## What this gets you

By the end:

1. A live, public Looker Studio dashboard with your name on it
2. A real URL you can put on your resume
3. Honest experience with the BI tool Yugabyte's job description mentions by name
4. A screenshot in your GitHub README that makes the project look polished

Total time: about 60-90 minutes once you have the CSV ready.
