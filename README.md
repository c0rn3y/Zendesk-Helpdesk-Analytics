# Zendesk Helpdesk Analytics

An open-source analytics stack for Zendesk helpdesk data. Syncs your Zendesk data into PostgreSQL, visualizes it in Grafana, and uses AI to analyse agent performance — all self-hosted on your own infrastructure.

![Dashboard Preview](screenshots/dashboard.png)

---

## What's included

- **`zendesk_sync.py`** — Pulls tickets, agents, organizations, comments and metrics from the Zendesk API into a local PostgreSQL database. Supports incremental syncs so you can run it as often as you want without duplicates.
- **`agent_analysis.py`** — A Flask web app that uses Claude AI to analyse each agent's support replies and score them on Technical Depth, Communication Clarity, Empathy & Tone, Original Responses, and First Contact Resolution. Results are stored in the database and a printable PDF report can be generated at `/report`.
- **`anonymize_db.py`** — Replaces all real names, emails, organizations and ticket content with realistic fake data. Useful for creating a safe demo dataset.
- **`management_dashboard_queries.sql`** — SQL queries for a Grafana management dashboard covering agent scores, team trends, top performers, most improved, and training opportunities.
- **`zendesk_dashboard_demo.sql`** — A fully anonymized demo dataset you can import to get started immediately without needing real Zendesk data.

---

## Architecture

```
Zendesk API
    │
    ▼
zendesk_sync.py
    │
    ▼
PostgreSQL (zendesk_dashboard)
    │
    ├──▶ Grafana (port 3000)     — Live helpdesk dashboards
    └──▶ Flask / Claude AI (port 5001) — Agent analysis & PDF reports
```

---

## Requirements

- Ubuntu 22.04 or 24.04
- Python 3.10+
- PostgreSQL 16
- Grafana (latest)
- A Zendesk account with API access
- An Anthropic API key (for agent analysis)

---

## Setup

### 1. Install system dependencies

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-pip postgresql postgresql-contrib curl wget git
```

### 2. Start PostgreSQL

```bash
sudo systemctl enable postgresql
sudo systemctl start postgresql
```

### 3. Create the database and user

```bash
sudo -u postgres psql
```

```sql
CREATE USER zendesk WITH PASSWORD 'choose_a_password';
CREATE DATABASE zendesk_dashboard OWNER zendesk;
\q
```

### 4. Create the schema

```bash
sudo -u postgres psql -d zendesk_dashboard
```

```sql
CREATE TABLE tickets (
    id BIGINT PRIMARY KEY,
    subject TEXT,
    status VARCHAR(20),
    priority VARCHAR(20),
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ,
    solved_at TIMESTAMPTZ,
    assignee_id BIGINT,
    requester_id BIGINT,
    organization_id BIGINT,
    tags TEXT[]
);

CREATE TABLE ticket_metrics (
    ticket_id BIGINT PRIMARY KEY REFERENCES tickets(id),
    reply_time_minutes INT,
    first_resolution_minutes INT,
    full_resolution_minutes INT,
    reopens INT,
    replies INT
);

CREATE TABLE organizations (
    id BIGINT PRIMARY KEY,
    name TEXT,
    created_at TIMESTAMPTZ
);

CREATE TABLE agents (
    id BIGINT PRIMARY KEY,
    name TEXT,
    email TEXT
);

CREATE TABLE ticket_comments (
    id BIGINT PRIMARY KEY,
    ticket_id BIGINT REFERENCES tickets(id),
    author_id BIGINT,
    body TEXT,
    public BOOLEAN,
    created_at TIMESTAMPTZ
);

CREATE TABLE agent_analysis (
    id SERIAL PRIMARY KEY,
    agent_id BIGINT REFERENCES agents(id),
    agent_name TEXT,
    analysed_at TIMESTAMPTZ DEFAULT NOW(),
    comments_analysed INT,
    score_technical_depth NUMERIC(3,1),
    score_communication_clarity NUMERIC(3,1),
    score_empathy_tone NUMERIC(3,1),
    score_original_responses NUMERIC(3,1),
    score_first_contact_resolution NUMERIC(3,1),
    summary TEXT,
    strengths JSONB,
    training_areas JSONB,
    communication_style JSONB,
    recommendation TEXT
);

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO zendesk;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO zendesk;
\q
```

### 5. (Optional) Load the demo dataset instead

If you want to explore the dashboards without connecting to a real Zendesk account, import the included anonymized demo dataset:

```bash
sudo -u postgres psql -d zendesk_dashboard < zendesk_dashboard_demo.sql
```

### 6. Install Python dependencies

```bash
pip3 install requests flask anthropic psycopg2-binary --break-system-packages
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

### 7. Install Grafana

```bash
sudo mkdir -p /etc/apt/keyrings
wget -q -O - https://apt.grafana.com/gpg.key | gpg --dearmor | sudo tee /etc/apt/keyrings/grafana.gpg > /dev/null
echo "deb [signed-by=/etc/apt/keyrings/grafana.gpg] https://apt.grafana.com stable main" | sudo tee /etc/apt/sources.list.d/grafana.list
sudo apt update && sudo apt install -y grafana
sudo systemctl enable grafana-server
sudo systemctl start grafana-server
```

---

## Configuration

Edit the config block at the top of both `zendesk_sync.py` and `agent_analysis.py`:

```python
DB_HOST           = "localhost"
DB_PORT           = 5432
DB_NAME           = "zendesk_dashboard"
DB_USER           = "zendesk"
DB_PASSWORD       = "your_db_password"

# zendesk_sync.py only
ZENDESK_SUBDOMAIN = "yourcompany"        # e.g. yourcompany.zendesk.com
ZENDESK_EMAIL     = "you@yourcompany.com"
ZENDESK_API_TOKEN = "your_zendesk_api_token"

# agent_analysis.py only
ANTHROPIC_API_KEY = "your_anthropic_api_key"
```

---

## Usage

### Sync Zendesk data

```bash
# Initial sync — pull last 90 days
python3 zendesk_sync.py --days 90

# Incremental sync — pull last 24 hours
python3 zendesk_sync.py --days 1

# Full sync — pull all available data
python3 zendesk_sync.py --full
```

The sync script uses `ON CONFLICT DO UPDATE` so it is completely safe to run repeatedly — no duplicate data will be created.

### Run the agent analysis app

```bash
python3 agent_analysis.py
```

Then open `http://YOUR_SERVER_IP:5001` in your browser.

- Select one or more agents and click **Analyse Selected Agents**
- Results are displayed in the browser and saved to the database automatically
- Go to `http://YOUR_SERVER_IP:5001/report` to generate a printable PDF report

> **Privacy note:** Only agent-authored replies are sent to the Claude API. Customer messages are never processed.

### Set up Grafana

1. Open `http://YOUR_SERVER_IP:3000` (default login: `admin` / `admin`)
2. Go to **Connections → Data Sources → Add data source → PostgreSQL**
3. Configure:
   - Host: `localhost:5432`
   - Database: `zendesk_dashboard`
   - User: `zendesk`
   - Password: your DB password
   - TLS/SSL Mode: disable
   - PostgreSQL version: 16
4. Go to **Dashboards → New → Import**
5. Import the dashboard JSON files from the `/grafana` folder in this repo

### Set up automatic syncing (cron)

```bash
crontab -e
```

Add:
```bash
# Hourly sync — keeps the dashboard fresh
0 * * * * python3 /home/YOUR_USER/zendesk_sync.py --days 1

# Weekly deep sync — catches updates to older tickets (Sunday 03:00)
0 3 * * 0 python3 /home/YOUR_USER/zendesk_sync.py --days 90
```

---

## Agent Analysis

The agent analysis tool reads each agent's public replies from the database and sends them to Claude AI for analysis. Each agent is scored on five dimensions:

| Score | Description |
|-------|-------------|
| **Technical Depth** | Quality and accuracy of technical explanations |
| **Communication Clarity** | How clearly the agent communicates solutions |
| **Empathy & Tone** | Warmth, patience and professionalism |
| **Original Responses** | How often the agent writes original replies vs. using templates |
| **First Contact Resolution** | Evidence of resolving issues in a single interaction |

Results are stored in the `agent_analysis` table with a timestamp, enabling trend tracking over time. Running the analysis weekly builds up a history that powers the "Most Improved" and "Score Trends Over Time" Grafana panels.

**Cost:** Analysing a full team of ~20 agents on 90 days of data costs approximately $0.75 using Claude Sonnet. Weekly incremental runs are significantly cheaper.

---

## Management Dashboard Panels

The `management_dashboard_queries.sql` file contains SQL queries for 8 Grafana panels:

1. **Agent Scores Overview** — All agents side by side across all 5 scores
2. **Team Average Score** — Single stat tile showing overall team health
3. **Team Weakest Areas** — Which category needs the most training across the team
4. **Agents Needing Attention** — Lowest scorers with full breakdown
5. **Score Trends Over Time** — Per-agent line chart (improves with weekly runs)
6. **Team Score Trend** — Is the team improving overall?
7. **Top Performers** — Celebrate the best agents
8. **Most Improved** — Who has levelled up since the last run *(requires 2+ analysis runs)*

---

## Kiosk Mode (TV Display)

To display a dashboard fullscreen on a TV without the Grafana UI, append `?kiosk` to the dashboard URL:

```
http://YOUR_SERVER_IP:3000/d/DASHBOARD_ID/dashboard-name?kiosk
```

To enable anonymous viewer access (no login required for the TV):

```bash
sudo nano /etc/grafana/grafana.ini
```

```ini
[auth.anonymous]
enabled = true
org_name = Main Org.
org_role = Viewer
```

```bash
sudo systemctl restart grafana-server
```

---

## Anonymizing Your Data

If you want to create a safe demo dataset from your own Zendesk data:

```bash
# Run the anonymizer on your database
python3 anonymize_db.py

# Export the anonymized dataset
sudo -u postgres pg_dump zendesk_dashboard > zendesk_dashboard_demo.sql
```

The anonymizer replaces all agent names, emails, organization names and ticket content with realistic fake data while preserving the structure, timestamps and metrics.

---

## Tech Stack

| Component | Technology |
|-----------|------------|
| Database | PostgreSQL 16 |
| Sync script | Python 3 / Requests |
| Web app | Python 3 / Flask |
| AI analysis | Anthropic Claude (claude-sonnet-4-20250514) |
| Dashboards | Grafana |
| Infrastructure | Ubuntu 24.04 / Azure |

---

## License

MIT License — feel free to use, modify and share.