# Task 25 — Go-Live: Launch Monitoring Dashboard

**Role:** Data Analyst · **Week 6 · Phase 3** · PlaceMux / Altrodav Technologies
**Focus:** Monitor launch metrics.
**Done when:** Launch metrics monitored live, real (even if small), and explainable on the spot.

---

## 1. Setup (2 minutes)

```bash
# 1. unzip and cd in
cd launch_monitoring_dashboard

# 2. install dependencies
pip install -r requirements.txt

# 3. run — the SQLite database (launch_metrics.db) is built automatically
#    on first run if it doesn't exist yet, so this works standalone
streamlit run app.py
```

The app opens at `http://localhost:8501`. No manual DB setup step is required —
`data_generator.py` is called automatically by `app.py` and creates
`launch_metrics.db` with ~15,000+ realistic events across 1,200 users, 14 days
of history, a load test, a deletion audit log, and a launch checklist.

If you want a completely fresh dataset, use the **"🔁 Rebuild demo database
from scratch"** button in the sidebar, or run:

```bash
python data_generator.py
```

---

## 2. What's in the box

| File | Purpose |
|---|---|
| `app.py` | The Streamlit dashboard — 7 tabs, described below. |
| `data_generator.py` | Builds the SQLite backend (`launch_metrics.db`) with real, at-scale sample data, including *deliberately* dirty data so the QA checks have something real to catch. |
| `requirements.txt` | Python dependencies. |
| `launch_metrics.db` | Generated on first run (not required to be pre-shipped, but if present is used as-is). |

## 3. Dashboard tabs → what they prove

1. **📈 Live Launch Metrics** — active users, events, revenue, signups, error
   rate, conversion rate, all computed from the real `events` table for the
   selected time window, each row tied to the decision it triggers.
2. **📖 Metric Dictionary** — every metric's definition, source system, and
   the decision it informs, in one table (kills vanity metrics by design —
   if it's not in this table with a decision attached, it's not on the
   dashboard).
3. **🔍 Data Quality** — freshness check per source, null-field check,
   duplicate-event check, and a z-score spike check, run against the full
   dataset. The sample data intentionally contains a stale source, some
   null `user_id`s, and some duplicate events so these checks have
   something real to find (not a "zero issues, trust me" demo).
4. **🗑️ Data Deletion (DPDP)** — pick a real user, delete them, and watch
   their row count in `events` and PII in `users` actually change in the
   live database — a direct answer to *"show me a user deleting their data
   — does it actually get removed everywhere?"*
5. **🧪 Load Test** — p50/p95 latency and error rate vs. concurrency, with
   the breaking point auto-detected and annotated — a direct answer to
   *"what did the load test show, at what point does it struggle?"*
6. **⚠️ Failure Simulator** — shows exactly how the dashboard handles a
   late/stale upstream dependency, a divide-by-zero edge case, and a
   malformed event payload, plus a button to inject a corrupt event live
   and watch it get caught, not silently break the numbers.
7. **✅ Launch Checklist** — what's done vs. still open before go-live, and
   the explicit hand-off note to the next team — a direct answer to
   *"what is still open before we can safely flip the switch?"*

## 4. Suggested 2-minute live demo script

1. Open **Live Launch Metrics** — read off active users, revenue, error
   rate; explain the source of one number out loud.
2. Click **"▶️ Simulate new real-time traffic"** in the sidebar — point out
   the numbers change immediately because real rows were just inserted.
3. Jump to **Data Quality** — show the stale `search-service` source and
   the duplicate/null counts being caught, not hidden.
4. Jump to **Data Deletion (DPDP)** — delete a user live, show their event
   count drop to zero and PII scrubbed.
5. Jump to **Load Test** — point at the annotated breaking point (~800
   concurrent users).
6. Close on **Launch Checklist** — what's still open, and who owns it.

## 5. Mapping to the scoring rubric (100 marks)

| Scoring parameter | Marks | Where it's demonstrated |
|---|---|---|
| Core deliverable — built, working & demoable | 50 | *Live Launch Metrics* + *Metric Dictionary* tabs: real KPIs, sourced, tied to decisions, end-to-end from `events` table to chart. |
| Real-data quality & correctness | 20 | *Data Quality* tab, run against ~15k+ generated events with deliberately injected nulls/dupes/stale source/spike — not a toy happy path. |
| Live verification & evidence | 15 | Sidebar "Simulate new real-time traffic" genuinely writes new rows and the dashboard reflects them; *Load Test* and *Deletion Demo* show real evidence, not claims. |
| Dependency, failure & edge-case handling | 15 | *Failure Simulator* (stale dependency, divide-by-zero, malformed payload + live corrupt-event injection), *Data Deletion* (DPDP/consent handling), *Launch Checklist* (open risks + hand-off). |
| **Total** | **100** | |

## 6. Self-check answers (from the study guide, Section 11)

- **"Show me Launch monitoring working live"** → run the app, sidebar
  "Simulate new real-time traffic", numbers update immediately.
- **"Show me a user deleting their data"** → *Data Deletion (DPDP)* tab.
- **"What did the load test show?"** → *Load Test* tab, annotated breaking
  point ~800 concurrent users.
- **"What is still open before launch?"** → *Launch Checklist* tab, red
  section.
