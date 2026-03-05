#!/usr/bin/env python3
"""
Zendesk → PostgreSQL Sync Script

Pulls tickets, ticket metrics, organizations, agents, and comments
from Zendesk and syncs them into the local Postgres database.

Usage:
  python3 zendesk_sync.py              # Sync last 90 days (first run)
  python3 zendesk_sync.py --days 30    # Sync last N days
  python3 zendesk_sync.py --full       # Full sync (all data)
"""

import psycopg2
import requests
import base64
import time
import argparse
import sys
from datetime import datetime, timezone, timedelta
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ──────────────────────────────────────────────
# CONFIGURATION — edit these values
# ──────────────────────────────────────────────
ZENDESK_EMAIL     = "<<your Zendesk email>>"
ZENDESK_API_TOKEN = "<<your Zendesk API token>>"
ZENDESK_SUBDOMAIN = "<<your Zendesk subdomain>>"

DB_HOST     = "localhost"
DB_PORT     = 5432
DB_NAME     = "zendesk_dashboard"
DB_USER     = "zendesk"
DB_PASSWORD = "<<your db password>>"
# ──────────────────────────────────────────────

BASE_URL = f"https://{ZENDESK_SUBDOMAIN}.zendesk.com/api/v2"

def get_auth_headers():
    credentials = base64.b64encode(
        f"{ZENDESK_EMAIL}/token:{ZENDESK_API_TOKEN}".encode()
    ).decode()
    return {
        "Authorization": f"Basic {credentials}",
        "Content-Type": "application/json",
    }

def get_session():
    """Create a requests session with retry logic."""
    session = requests.Session()
    retry = Retry(
        total=5,
        backoff_factor=2,
        status_forcelist=[500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.headers.update(get_auth_headers())
    return session

def zendesk_get(session, url, params=None):
    """Make a GET request to Zendesk with rate limit handling."""
    while True:
        response = session.get(url, params=params)

        if response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", 60))
            print(f"  ⚠ Rate limited. Waiting {retry_after}s...")
            time.sleep(retry_after)
            continue

        if response.status_code != 200:
            print(f"  ✗ Error {response.status_code}: {response.text[:200]}")
            response.raise_for_status()

        # Warn if running low on rate limit
        remaining = response.headers.get("ratelimit-remaining")
        if remaining and int(remaining) < 50:
            print(f"  ⚠ Rate limit low: {remaining} remaining, sleeping 2s...")
            time.sleep(2)

        return response.json()

def get_db_connection():
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )

# ──────────────────────────────────────────────
# SYNC: Organizations
# ──────────────────────────────────────────────
def sync_organizations(session, conn):
    print("\n📦 Syncing organizations...")
    cursor = conn.cursor()
    url = f"{BASE_URL}/organizations.json?page[size]=100"
    count = 0

    while url:
        data = zendesk_get(session, url)
        for org in data.get("organizations", []):
            cursor.execute("""
                INSERT INTO organizations (id, name, created_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name
            """, (org["id"], org["name"], org["created_at"]))
            count += 1

        url = data["links"].get("next") if data.get("meta", {}).get("has_more") else None
        conn.commit()

    print(f"  ✓ {count} organizations synced")

# ──────────────────────────────────────────────
# SYNC: Agents
# ──────────────────────────────────────────────
def sync_agents(session, conn):
    print("\n👤 Syncing agents...")
    cursor = conn.cursor()
    url = f"{BASE_URL}/users.json?role[]=agent&role[]=admin&page[size]=100"
    count = 0

    while url:
        data = zendesk_get(session, url)
        for user in data.get("users", []):
            cursor.execute("""
                INSERT INTO agents (id, name, email)
                VALUES (%s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    email = EXCLUDED.email
            """, (user["id"], user["name"], user["email"]))
            count += 1

        url = data["links"].get("next") if data.get("meta", {}).get("has_more") else None
        conn.commit()

    print(f"  ✓ {count} agents synced")

# ──────────────────────────────────────────────
# SYNC: Tickets (incremental by start_time)
# ──────────────────────────────────────────────
def sync_tickets(session, conn, start_timestamp):
    print(f"\n🎫 Syncing tickets since {datetime.fromtimestamp(start_timestamp, tz=timezone.utc).strftime('%Y-%m-%d')}...")
    cursor = conn.cursor()
    url = f"{BASE_URL}/incremental/tickets/cursor.json?start_time={start_timestamp}"
    count = 0

    while url:
        data = zendesk_get(session, url)
        tickets = data.get("tickets", [])

        for ticket in tickets:
            cursor.execute("""
                INSERT INTO tickets (
                    id, subject, status, priority,
                    created_at, updated_at, solved_at,
                    assignee_id, requester_id, organization_id, tags
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    subject         = EXCLUDED.subject,
                    status          = EXCLUDED.status,
                    priority        = EXCLUDED.priority,
                    updated_at      = EXCLUDED.updated_at,
                    solved_at       = EXCLUDED.solved_at,
                    assignee_id     = EXCLUDED.assignee_id,
                    requester_id    = EXCLUDED.requester_id,
                    organization_id = EXCLUDED.organization_id,
                    tags            = EXCLUDED.tags
            """, (
                ticket["id"],
                ticket.get("subject"),
                ticket.get("status"),
                ticket.get("priority"),
                ticket.get("created_at"),
                ticket.get("updated_at"),
                ticket.get("solved_at"),
                ticket.get("assignee_id"),
                ticket.get("requester_id"),
                ticket.get("organization_id"),
                ticket.get("tags", []),
            ))
            count += 1

        conn.commit()
        print(f"  → {count} tickets processed...")

        if data.get("end_of_stream"):
            break
        url = data.get("after_url")

    print(f"  ✓ {count} tickets synced")

# ──────────────────────────────────────────────
# SYNC: Ticket Metrics
# ──────────────────────────────────────────────
def sync_ticket_metrics(session, conn):
    print("\n📊 Syncing ticket metrics...")
    cursor = conn.cursor()

    # Get all ticket IDs we have
    cursor.execute("SELECT id FROM tickets")
    ticket_ids = [row[0] for row in cursor.fetchall()]

    count = 0
    for ticket_id in ticket_ids:
        try:
            data = zendesk_get(session, f"{BASE_URL}/tickets/{ticket_id}/metrics.json")
            m = data.get("ticket_metric", {})

            reply_time   = m.get("reply_time_in_minutes", {})
            first_res    = m.get("first_resolution_time_in_minutes", {})
            full_res     = m.get("full_resolution_time_in_minutes", {})

            cursor.execute("""
                INSERT INTO ticket_metrics (
                    ticket_id, reply_time_minutes, first_resolution_minutes,
                    full_resolution_minutes, reopens, replies
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (ticket_id) DO UPDATE SET
                    reply_time_minutes        = EXCLUDED.reply_time_minutes,
                    first_resolution_minutes  = EXCLUDED.first_resolution_minutes,
                    full_resolution_minutes   = EXCLUDED.full_resolution_minutes,
                    reopens                   = EXCLUDED.reopens,
                    replies                   = EXCLUDED.replies
            """, (
                ticket_id,
                reply_time.get("business"),
                first_res.get("business"),
                full_res.get("business"),
                m.get("reopens", 0),
                m.get("replies", 0),
            ))
            count += 1

            if count % 50 == 0:
                conn.commit()
                print(f"  → {count} metrics processed...")

        except Exception as e:
            print(f"  ⚠ Skipping metrics for ticket {ticket_id}: {e}")
            continue

    conn.commit()
    print(f"  ✓ {count} ticket metrics synced")

# ──────────────────────────────────────────────
# SYNC: Ticket Comments (for agent analysis)
# ──────────────────────────────────────────────
def sync_comments(session, conn):
    print("\n💬 Syncing ticket comments (for agent analysis)...")
    cursor = conn.cursor()

    # Only fetch comments for tickets we don't have comments for yet
    cursor.execute("""
        SELECT DISTINCT t.id FROM tickets t
        LEFT JOIN ticket_comments tc ON tc.ticket_id = t.id
        WHERE tc.ticket_id IS NULL
    """)
    ticket_ids = [row[0] for row in cursor.fetchall()]

    print(f"  → Fetching comments for {len(ticket_ids)} tickets...")
    count = 0

    for ticket_id in ticket_ids:
        try:
            data = zendesk_get(session, f"{BASE_URL}/tickets/{ticket_id}/comments.json")
            for comment in data.get("comments", []):
                cursor.execute("""
                    INSERT INTO ticket_comments (id, ticket_id, author_id, body, public, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                """, (
                    comment["id"],
                    ticket_id,
                    comment.get("author_id"),
                    comment.get("plain_body") or comment.get("body"),
                    comment.get("public", True),
                    comment.get("created_at"),
                ))
                count += 1

            if count % 200 == 0:
                conn.commit()
                print(f"  → {count} comments processed...")

        except Exception as e:
            print(f"  ⚠ Skipping comments for ticket {ticket_id}: {e}")
            continue

    conn.commit()
    print(f"  ✓ {count} comments synced")

# ──────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Zendesk → Postgres sync")
    parser.add_argument("--days",  type=int, default=90, help="Sync last N days (default: 90)")
    parser.add_argument("--full",  action="store_true",  help="Full sync (all time)")
    parser.add_argument("--no-comments", action="store_true", help="Skip comment sync (faster)")
    args = parser.parse_args()

    print("🚀 Zendesk → Postgres Sync")
    print("=" * 40)

    if args.full:
        # Unix epoch — get everything
        start_timestamp = 0
        print("Mode: FULL sync")
    else:
        start_dt = datetime.now(timezone.utc) - timedelta(days=args.days)
        start_timestamp = int(start_dt.timestamp())
        print(f"Mode: Last {args.days} days")

    session = get_session()
    conn    = get_db_connection()

    try:
        sync_organizations(session, conn)
        sync_agents(session, conn)
        sync_tickets(session, conn, start_timestamp)
        sync_ticket_metrics(session, conn)
        if not args.no_comments:
            sync_comments(session, conn)
    except KeyboardInterrupt:
        print("\n⚠ Interrupted by user")
        conn.rollback()
    except Exception as e:
        print(f"\n✗ Fatal error: {e}")
        conn.rollback()
        sys.exit(1)
    finally:
        conn.close()

    print("\n✅ Sync complete!")

if __name__ == "__main__":
    main()
