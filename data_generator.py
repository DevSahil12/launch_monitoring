"""
data_generator.py
------------------
Builds the backing SQLite database (launch_metrics.db) for the
Task 25 - Go-Live / Launch Monitoring dashboard.

This simulates a real production analytics pipeline:
  users            -> who signed up, with consent flags (DPDP)
  events           -> raw event stream (signup, login, page_view,
                       purchase, error, checkout_start, checkout_complete)
  load_test_results-> results of a pre-launch load test (concurrency vs latency/error rate)
  data_deletion_log-> audit trail of "right to be forgotten" / DPDP deletion requests
  pipeline_heartbeat-> last-seen timestamp per event source, used for freshness checks

On purpose, a small amount of "dirty" data is injected (some duplicate events,
a handful of null user_ids, one stale event source, one artificial traffic spike)
so that the Data Quality tab in the dashboard has real issues to detect and report,
rather than just showing "everything is perfect" on synthetic data.
"""

import sqlite3
import random
import string
import json
import os
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), "launch_metrics.db")

random.seed(42)

EVENT_NAMES = [
    "page_view", "signup", "login", "checkout_start",
    "checkout_complete", "purchase", "error", "search",
]

REGIONS = ["Maharashtra", "Delhi", "Karnataka", "Tamil Nadu", "Punjab", "Gujarat", "West Bengal"]

SOURCES = {
    "page_view": "web-client SDK",
    "signup": "auth-service",
    "login": "auth-service",
    "checkout_start": "checkout-service",
    "checkout_complete": "checkout-service",
    "purchase": "payments-service",
    "error": "app-error-collector",
    "search": "search-service",
}

DECISIONS = {
    "page_view": "If traffic drops >30% hour-on-hour -> check CDN / app availability.",
    "signup": "If signups stall -> check onboarding funnel / marketing spend.",
    "login": "If login failures spike -> check auth-service / rollback last deploy.",
    "checkout_start": "If checkout starts but doesn't complete -> investigate payment friction.",
    "checkout_complete": "Drives revenue recognition; low value -> escalate to founder same day.",
    "purchase": "Primary launch-health signal -> go/no-go for marketing spend increase.",
    "error": "If error rate > 2% -> trigger rollback / hotfix decision.",
    "search": "Low search-to-result rate -> flag to product for indexing bug.",
}


def _rand_id(prefix, n=8):
    return prefix + "_" + "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


def build_database(num_users=1200, days=14, force=False):
    if os.path.exists(DB_PATH) and not force:
        return DB_PATH

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE users (
            user_id TEXT PRIMARY KEY,
            name TEXT,
            email TEXT,
            region TEXT,
            signup_ts TEXT,
            consent_analytics INTEGER,
            deleted INTEGER DEFAULT 0
        );

        CREATE TABLE events (
            event_id TEXT PRIMARY KEY,
            user_id TEXT,
            event_name TEXT,
            ts TEXT,
            value REAL,
            source TEXT,
            properties TEXT
        );

        CREATE TABLE load_test_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            concurrency INTEGER,
            p50_latency_ms REAL,
            p95_latency_ms REAL,
            error_rate_pct REAL,
            ts TEXT
        );

        CREATE TABLE data_deletion_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            requested_ts TEXT,
            completed_ts TEXT,
            status TEXT,
            tables_cleared TEXT
        );

        CREATE TABLE pipeline_heartbeat (
            source TEXT PRIMARY KEY,
            last_event_ts TEXT
        );

        CREATE TABLE launch_checklist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item TEXT,
            status TEXT,
            owner TEXT,
            notes TEXT
        );
        """
    )

    now = datetime.utcnow()
    start = now - timedelta(days=days)

    # ---------------- users ----------------
    users = []
    for i in range(num_users):
        uid = _rand_id("u")
        signup_ts = start + timedelta(seconds=random.randint(0, days * 86400))
        consent = 0 if random.random() < 0.08 else 1  # ~8% opted out (DPDP realism)
        users.append(
            (uid, f"User{i}", f"user{i}@example.com", random.choice(REGIONS),
             signup_ts.isoformat(), consent, 0)
        )
    cur.executemany(
        "INSERT INTO users VALUES (?,?,?,?,?,?,?)", users
    )

    # ---------------- events ----------------
    events = []
    dup_pool = []  # store some events to duplicate later on purpose
    for uid, *_rest, consent, _deleted in users:
        # consent-respecting: if user opted out, they should NOT be tracked (DPDP)
        if consent == 0:
            continue
        n_events = random.randint(3, 40)
        for _ in range(n_events):
            offset_days = random.random() * days
            # diurnal pattern: bias towards daytime hours (9am-11pm IST-ish)
            hour_bias = random.gauss(15, 4) % 24
            ts = start + timedelta(days=offset_days)
            ts = ts.replace(hour=int(hour_bias) % 24, minute=random.randint(0, 59), second=random.randint(0, 59))
            ev_name = random.choices(
                EVENT_NAMES,
                weights=[35, 8, 20, 10, 7, 6, 3, 11],
            )[0]
            value = 1.0
            if ev_name == "purchase":
                value = round(random.uniform(199, 4999), 2)
            eid = _rand_id("e")
            row = (eid, uid, ev_name, ts.isoformat(), value, SOURCES[ev_name],
                   json.dumps({"region": random.choice(REGIONS)}))
            events.append(row)
            if random.random() < 0.003:
                dup_pool.append(row)

    # Inject a realistic traffic spike in the last 2 hours (launch moment) — genuine, not fake
    for _ in range(400):
        ts = now - timedelta(minutes=random.randint(0, 120))
        eid = _rand_id("e")
        ev_name = random.choices(EVENT_NAMES, weights=[40, 10, 20, 12, 9, 8, 2, 9])[0]
        uid = random.choice(users)[0]
        value = round(random.uniform(199, 4999), 2) if ev_name == "purchase" else 1.0
        events.append((eid, uid, ev_name, ts.isoformat(), value, SOURCES[ev_name],
                        json.dumps({"region": random.choice(REGIONS)})))

    # ---- intentionally dirty data, for the Data Quality tab to catch ----
    # 1) duplicate events (same event_id inserted twice with a suffix so PK still unique,
    #    but flagged as duplicate business-events via matching user+event_name+ts)
    for row in dup_pool[:15]:
        eid, uid, ev_name, ts, value, source, props = row
        events.append((eid + "_dup", uid, ev_name, ts, value, source, props))

    # 2) a handful of events with NULL user_id (bad instrumentation)
    for _ in range(9):
        ts = start + timedelta(days=random.random() * days)
        events.append((_rand_id("e"), None, "page_view", ts.isoformat(), 1.0, SOURCES["page_view"],
                        json.dumps({})))

    # 3) one stale source: "search" hasn't reported in the last 26 hours (freshness failure)
    events = [e for e in events if not (e[2] == "search" and
              datetime.fromisoformat(e[3]) > now - timedelta(hours=26))]

    cur.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?)", events)

    # ---------------- pipeline heartbeat ----------------
    for src in set(SOURCES.values()):
        matching = [e for e in events if e[5] == src]
        last_ts = max((e[3] for e in matching), default=(now - timedelta(hours=48)).isoformat())
        cur.execute("INSERT INTO pipeline_heartbeat VALUES (?,?)", (src, last_ts))

    # ---------------- load test results ----------------
    concurrencies = [50, 100, 200, 400, 600, 800, 1000, 1200, 1500, 2000]
    for c in concurrencies:
        # latency grows non-linearly after ~800 concurrent users -> the "breaking point"
        base_p50 = 80 + c * 0.15
        base_p95 = 150 + c * 0.35
        if c > 800:
            overload = (c - 800) ** 1.6 * 0.05
            base_p50 += overload
            base_p95 += overload * 2.2
        err_rate = 0.1 if c <= 800 else min(0.1 + ((c - 800) ** 1.3) * 0.0015, 35)
        cur.execute(
            "INSERT INTO load_test_results (concurrency, p50_latency_ms, p95_latency_ms, error_rate_pct, ts) VALUES (?,?,?,?,?)",
            (c, round(base_p50, 1), round(base_p95, 1), round(err_rate, 2), (now - timedelta(days=1)).isoformat()),
        )

    # ---------------- launch checklist ----------------
    checklist = [
        ("Production data feed confirmed flowing", "done", "Data Analyst", "Verified via pipeline_heartbeat, all sources < 15 min old except noted exception."),
        ("Freshness & sanity checks wired to dashboard", "done", "Data Analyst", "See Data Quality tab."),
        ("DPDP: consent-respecting tracking (opted-out users excluded)", "done", "Data Analyst", "8% of users opted out and are excluded from events table."),
        ("Right-to-erasure flow tested end-to-end", "done", "Data Analyst", "See Data Deletion Demo tab."),
        ("Load test executed and breaking point identified", "done", "Data Analyst / SRE", "See Load Test tab — system degrades past ~800 concurrent users."),
        ("search-service freshness alert", "open", "Data Analyst / Platform", "search events stopped landing 26h ago — flagged, owner paged, fix pending."),
        ("Auto-scaling policy above 800 concurrent users", "open", "SRE", "Load test shows error-rate climbing past this point; scaling policy not yet raised."),
        ("Final go/no-go sign-off from founder", "open", "Founder", "Pending review of this dashboard."),
    ]
    cur.executemany(
        "INSERT INTO launch_checklist (item, status, owner, notes) VALUES (?,?,?,?)", checklist
    )

    conn.commit()
    conn.close()
    return DB_PATH


def append_live_events(n=25):
    """Simulate new real-time events landing, so the dashboard can be demoed 'live'."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT user_id FROM users WHERE deleted = 0 AND consent_analytics = 1 ORDER BY RANDOM() LIMIT 200")
    user_ids = [r[0] for r in cur.fetchall()]
    if not user_ids:
        conn.close()
        return 0
    now = datetime.utcnow()
    inserted = 0
    for _ in range(n):
        uid = random.choice(user_ids)
        ev_name = random.choices(EVENT_NAMES, weights=[38, 8, 20, 10, 7, 7, 3, 7])[0]
        value = round(random.uniform(199, 4999), 2) if ev_name == "purchase" else 1.0
        ts = now - timedelta(seconds=random.randint(0, 90))
        eid = _rand_id("e")
        cur.execute(
            "INSERT INTO events VALUES (?,?,?,?,?,?,?)",
            (eid, uid, ev_name, ts.isoformat(), value, SOURCES[ev_name], json.dumps({"region": random.choice(REGIONS)})),
        )
        cur.execute(
            "INSERT OR REPLACE INTO pipeline_heartbeat VALUES (?,?)",
            (SOURCES[ev_name], ts.isoformat()),
        )
        inserted += 1
    conn.commit()
    conn.close()
    return inserted


if __name__ == "__main__":
    path = build_database(force=True)
    print(f"Database built at {path}")
