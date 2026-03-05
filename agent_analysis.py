#!/usr/bin/env python3
"""
Agent Intelligence Analyzer
A Flask web app that analyzes Zendesk agent performance using Claude AI.
Only processes agent-authored comments — no customer data is sent to the API.

Usage:
  python3 agent_analysis.py

Then open http://<<your ip>>:5001 in your browser.
"""

from flask import Flask, render_template_string, jsonify, request
import psycopg2
import psycopg2.extras
import anthropic
import json

from zendesk_sync import ZENDESK_SUBDOMAIN

app = Flask(__name__)

# ──────────────────────────────────────────────
# CONFIGURATION — edit these values
# ──────────────────────────────────────────────
DB_HOST          = "localhost"
DB_PORT          = 5432
DB_NAME          = "zendesk_dashboard"
DB_USER          = "zendesk"
DB_PASSWORD      = "<<your db password>>"
ANTHROPIC_API_KEY = "<<your Anthropic API key>>"
# ──────────────────────────────────────────────

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>Agent Intelligence</title>
  <link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Syne:wght@400;600;700;800&display=swap" rel="stylesheet"/>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    :root {
      --bg:        #0a0a0f;
      --surface:   #111118;
      --border:    #1e1e2e;
      --accent:    #7c6af7;
      --accent2:   #f76a8c;
      --accent3:   #6af7c8;
      --text:      #e8e8f0;
      --muted:     #6b6b80;
      --font-head: 'Syne', sans-serif;
      --font-mono: 'DM Mono', monospace;
    }

    body {
      background: var(--bg);
      color: var(--text);
      font-family: var(--font-mono);
      min-height: 100vh;
      padding: 40px 24px;
    }

    .grain {
      position: fixed; inset: 0; pointer-events: none; z-index: 100;
      opacity: 0.035;
      background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)'/%3E%3C/svg%3E");
    }

    .container { max-width: 960px; margin: 0 auto; }

    header {
      margin-bottom: 48px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 32px;
    }

    .logo {
      font-family: var(--font-head);
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.25em;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 12px;
    }

    h1 {
      font-family: var(--font-head);
      font-size: clamp(28px, 5vw, 48px);
      font-weight: 800;
      line-height: 1.1;
      background: linear-gradient(135deg, var(--text) 0%, var(--accent) 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }

    .subtitle {
      margin-top: 8px;
      color: var(--muted);
      font-size: 13px;
    }

    .privacy-badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      margin-top: 16px;
      padding: 6px 12px;
      background: rgba(106, 247, 200, 0.08);
      border: 1px solid rgba(106, 247, 200, 0.2);
      border-radius: 4px;
      font-size: 11px;
      color: var(--accent3);
      letter-spacing: 0.05em;
    }

    .privacy-badge::before { content: '🔒'; }

    .agent-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
      gap: 12px;
      margin-bottom: 40px;
    }

    .agent-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 16px 20px;
      cursor: pointer;
      transition: border-color 0.15s, transform 0.15s;
      position: relative;
      overflow: hidden;
    }

    .agent-card::before {
      content: '';
      position: absolute;
      top: 0; left: 0; right: 0;
      height: 2px;
      background: linear-gradient(90deg, var(--accent), var(--accent2));
      opacity: 0;
      transition: opacity 0.15s;
    }

    .agent-card:hover {
      border-color: var(--accent);
      transform: translateY(-2px);
    }

    .agent-card:hover::before { opacity: 1; }

    .agent-card.selected {
      border-color: var(--accent);
      background: rgba(124, 106, 247, 0.08);
    }

    .agent-card.selected::before { opacity: 1; }

    .agent-name {
      font-family: var(--font-head);
      font-weight: 700;
      font-size: 15px;
      margin-bottom: 4px;
    }

    .agent-stats {
      font-size: 11px;
      color: var(--muted);
    }

    .agent-stats span {
      color: var(--accent3);
      font-weight: 500;
    }

    .analyze-btn {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      background: var(--accent);
      color: white;
      border: none;
      padding: 14px 32px;
      font-family: var(--font-head);
      font-size: 14px;
      font-weight: 700;
      letter-spacing: 0.05em;
      border-radius: 6px;
      cursor: pointer;
      transition: opacity 0.15s, transform 0.15s;
      margin-bottom: 40px;
    }

    .analyze-btn:hover:not(:disabled) {
      opacity: 0.85;
      transform: translateY(-1px);
    }

    .analyze-btn:disabled {
      opacity: 0.4;
      cursor: not-allowed;
    }

    .section-label {
      font-size: 10px;
      letter-spacing: 0.2em;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 16px;
    }

    .results-area { display: none; }
    .results-area.visible { display: block; }

    .result-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      margin-bottom: 24px;
      overflow: hidden;
      animation: fadeUp 0.3s ease forwards;
      opacity: 0;
    }

    @keyframes fadeUp {
      from { opacity: 0; transform: translateY(12px); }
      to   { opacity: 1; transform: translateY(0); }
    }

    .result-header {
      padding: 20px 24px;
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .result-agent-name {
      font-family: var(--font-head);
      font-size: 20px;
      font-weight: 800;
    }

    .result-meta {
      font-size: 11px;
      color: var(--muted);
    }

    .result-body { padding: 24px; }

    .scores-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
      gap: 12px;
      margin-bottom: 24px;
    }

    .score-item {
      background: rgba(255,255,255,0.03);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 12px 16px;
    }

    .score-label {
      font-size: 10px;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 6px;
    }

    .score-value {
      font-family: var(--font-head);
      font-size: 28px;
      font-weight: 800;
    }

    .score-value.high   { color: var(--accent3); }
    .score-value.medium { color: #f7c26a; }
    .score-value.low    { color: var(--accent2); }

    .score-bar {
      height: 3px;
      background: var(--border);
      border-radius: 2px;
      margin-top: 8px;
      overflow: hidden;
    }

    .score-bar-fill {
      height: 100%;
      border-radius: 2px;
      background: linear-gradient(90deg, var(--accent), var(--accent3));
      transition: width 0.6s ease;
    }

    .analysis-section { margin-bottom: 20px; }

    .analysis-section h3 {
      font-family: var(--font-head);
      font-size: 13px;
      font-weight: 700;
      color: var(--accent);
      margin-bottom: 8px;
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .analysis-section p {
      font-size: 13px;
      line-height: 1.7;
      color: #b0b0c8;
    }

    .tags {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }

    .tag {
      padding: 3px 10px;
      border-radius: 3px;
      font-size: 11px;
      font-weight: 500;
    }

    .tag.strength {
      background: rgba(106, 247, 200, 0.1);
      color: var(--accent3);
      border: 1px solid rgba(106, 247, 200, 0.2);
    }

    .tag.training {
      background: rgba(247, 106, 140, 0.1);
      color: var(--accent2);
      border: 1px solid rgba(247, 106, 140, 0.2);
    }

    .tag.neutral {
      background: rgba(124, 106, 247, 0.1);
      color: var(--accent);
      border: 1px solid rgba(124, 106, 247, 0.2);
    }

    .loading {
      display: none;
      align-items: center;
      gap: 12px;
      padding: 20px 0;
      color: var(--muted);
      font-size: 13px;
    }

    .loading.visible { display: flex; }

    .spinner {
      width: 20px; height: 20px;
      border: 2px solid var(--border);
      border-top-color: var(--accent);
      border-radius: 50%;
      animation: spin 0.7s linear infinite;
    }

    @keyframes spin { to { transform: rotate(360deg); } }

    .error {
      padding: 16px 20px;
      background: rgba(247, 106, 140, 0.08);
      border: 1px solid rgba(247, 106, 140, 0.2);
      border-radius: 6px;
      color: var(--accent2);
      font-size: 13px;
      margin-bottom: 16px;
      display: none;
    }

    .error.visible { display: block; }

    .select-hint {
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 16px;
    }
  </style>
</head>
<body>
  <div class="grain"></div>
  <div class="container">
    <header>
      <div class="logo">Intelligence Layer</div>
      <h1>Agent Analysis</h1>
      <p class="subtitle">AI-powered insights from Zendesk support data</p>
      <div class="privacy-badge">Only agent-authored replies are analysed — no customer data is sent to the API</div>
    </header>

    <div class="section-label">Select agents to analyse</div>
    <p class="select-hint">Click one or more agents, then hit Analyse.</p>

    <div class="agent-grid" id="agentGrid">
      <div style="color: var(--muted); font-size: 13px;">Loading agents...</div>
    </div>

    <button class="analyze-btn" id="analyzeBtn" disabled onclick="runAnalysis()">
      ▶ Analyse Selected Agents
    </button>

    <div class="loading" id="loading">
      <div class="spinner"></div>
      <span id="loadingText">Analysing agents...</span>
    </div>

    <div class="error" id="errorBox"></div>

    <div class="results-area" id="results">
      <div class="section-label">Analysis Results</div>
      <div id="resultCards"></div>
    </div>
  </div>

  <script>
    let agents = [];
    let selected = new Set();

    async function loadAgents() {
      const res = await fetch('/api/agents');
      agents = await res.json();
      const grid = document.getElementById('agentGrid');
      grid.innerHTML = '';
      agents.forEach(a => {
        const card = document.createElement('div');
        card.className = 'agent-card';
        card.dataset.id = a.id;
        card.innerHTML = `
          <div class="agent-name">${a.name}</div>
          <div class="agent-stats"><span>${a.comment_count}</span> agent replies · <span>${a.ticket_count}</span> tickets</div>
        `;
        card.onclick = () => toggleAgent(a.id, card);
        grid.appendChild(card);
      });
    }

    function toggleAgent(id, card) {
      if (selected.has(id)) {
        selected.delete(id);
        card.classList.remove('selected');
      } else {
        selected.add(id);
        card.classList.add('selected');
      }
      document.getElementById('analyzeBtn').disabled = selected.size === 0;
    }

    async function runAnalysis() {
      if (selected.size === 0) return;

      document.getElementById('analyzeBtn').disabled = true;
      document.getElementById('loading').classList.add('visible');
      document.getElementById('errorBox').classList.remove('visible');
      document.getElementById('results').classList.remove('visible');
      document.getElementById('resultCards').innerHTML = '';

      const selectedNames = agents.filter(a => selected.has(a.id)).map(a => a.name).join(', ');
      document.getElementById('loadingText').textContent = `Analysing ${selectedNames}...`;

      try {
        const res = await fetch('/api/analyse', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ agent_ids: Array.from(selected) })
        });

        const data = await res.json();
        if (data.error) throw new Error(data.error);

        renderResults(data.results);
      } catch (e) {
        const box = document.getElementById('errorBox');
        box.textContent = 'Error: ' + e.message;
        box.classList.add('visible');
      } finally {
        document.getElementById('loading').classList.remove('visible');
        document.getElementById('analyzeBtn').disabled = false;
      }
    }

    function scoreClass(score) {
      if (score >= 7) return 'high';
      if (score >= 4) return 'medium';
      return 'low';
    }

    function renderResults(results) {
      const container = document.getElementById('resultCards');
      container.innerHTML = '';

      results.forEach((r, i) => {
        const card = document.createElement('div');
        card.className = 'result-card';
        card.style.animationDelay = (i * 0.1) + 's';

        const scores = r.scores || {};
        const scoresHTML = Object.entries(scores).map(([label, val]) => `
          <div class="score-item">
            <div class="score-label">${label}</div>
            <div class="score-value ${scoreClass(val)}">${val}<span style="font-size:14px;color:var(--muted)">/10</span></div>
            <div class="score-bar"><div class="score-bar-fill" style="width:${val*10}%"></div></div>
          </div>
        `).join('');

        const strengthTags = (r.strengths || []).map(s => `<span class="tag strength">${s}</span>`).join('');
        const trainingTags = (r.training_areas || []).map(t => `<span class="tag training">${t}</span>`).join('');
        const styleTags = (r.communication_style || []).map(s => `<span class="tag neutral">${s}</span>`).join('');

        card.innerHTML = `
          <div class="result-header">
            <div class="result-agent-name">${r.agent_name}</div>
            <div class="result-meta">${r.comments_analysed} replies analysed</div>
          </div>
          <div class="result-body">
            <div class="scores-grid">${scoresHTML}</div>

            <div class="analysis-section">
              <h3>📋 Summary</h3>
              <p>${r.summary}</p>
            </div>

            <div class="analysis-section">
              <h3>✅ Strengths</h3>
              <div class="tags">${strengthTags}</div>
            </div>

            <div class="analysis-section">
              <h3>🎯 Training Opportunities</h3>
              <div class="tags">${trainingTags}</div>
            </div>

            <div class="analysis-section">
              <h3>💬 Communication Style</h3>
              <div class="tags">${styleTags}</div>
            </div>

            <div class="analysis-section">
              <h3>💡 Recommendation</h3>
              <p>${r.recommendation}</p>
            </div>
          </div>
        `;
        container.appendChild(card);
      });

      document.getElementById('results').classList.add('visible');
    }

    loadAgents();
  </script>
</body>
</html>
"""

def get_db():
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT,
        dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD,
        cursor_factory=psycopg2.extras.RealDictCursor
    )

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/agents')
def get_agents():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT
            a.id,
            a.name,
            COUNT(DISTINCT tc.id) AS comment_count,
            COUNT(DISTINCT t.id)  AS ticket_count
        FROM agents a
        JOIN ticket_comments tc ON tc.author_id = a.id
        JOIN tickets t ON tc.ticket_id = t.id
        WHERE EXTRACT(ISOYEAR FROM t.created_at) = 2026
          AND tc.public = true
        GROUP BY a.id, a.name
        HAVING COUNT(DISTINCT tc.id) >= 10
        ORDER BY a.name ASC
    """)
    agents = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(agents)

@app.route('/api/analyse', methods=['POST'])
def analyse():
    data = request.json
    agent_ids = data.get('agent_ids', [])
    if not agent_ids:
        return jsonify({'error': 'No agents selected'}), 400

    conn = get_db()
    cursor = conn.cursor()
    results = []

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    for agent_id in agent_ids:
        # Get agent name
        cursor.execute("SELECT name FROM agents WHERE id = %s", (agent_id,))
        agent = cursor.fetchone()
        if not agent:
            continue

        # Get agent's own replies only — no customer data
        cursor.execute("""
            SELECT tc.body, tc.created_at, t.status, t.tags
            FROM ticket_comments tc
            JOIN tickets t ON tc.ticket_id = t.id
            WHERE tc.author_id = %s
              AND tc.public = true
              AND EXTRACT(ISOYEAR FROM t.created_at) = 2026
              AND tc.body IS NOT NULL
              AND LENGTH(tc.body) > 30
            ORDER BY tc.created_at DESC
            LIMIT 80
        """, (agent_id,))
        comments = cursor.fetchall()

        if not comments:
            continue

        # Build the prompt
        comments_text = "\n\n---\n\n".join([
            f"[Ticket status: {c['status']}]\n{c['body'][:500]}"
            for c in comments
        ])

        prompt = f"""You are analysing the support replies written by a helpdesk agent named {agent['name']}.

Below are up to 80 of their recent public replies to customers. Analyse their communication style, technical depth, use of canned/template replies, tone, and areas for improvement.

Respond ONLY with a JSON object in this exact format, no preamble or markdown:
{{
  "agent_name": "{agent['name']}",
  "comments_analysed": {len(comments)},
  "summary": "2-3 sentence overall summary of this agent",
  "scores": {{
    "Technical Depth": <1-10>,
    "Communication Clarity": <1-10>,
    "Empathy & Tone": <1-10>,
    "Original Responses": <1-10>,
    "First Contact Resolution": <1-10>
  }},
  "strengths": ["strength1", "strength2", "strength3"],
  "training_areas": ["area1", "area2"],
  "communication_style": ["trait1", "trait2", "trait3"],
  "recommendation": "One specific, actionable recommendation for this agent's development"
}}

Agent replies to analyse:

{comments_text}"""

        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}]
        )

        raw = response.content[0].text.strip()
        raw = raw.replace('```json', '').replace('```', '').strip()
        result = json.loads(raw)

        # Save to DB
        scores = result.get('scores', {})
        cursor.execute("""
            INSERT INTO agent_analysis (
                agent_id, agent_name, comments_analysed,
                score_technical_depth, score_communication_clarity,
                score_empathy_tone, score_original_responses,
                score_first_contact_resolution,
                summary, strengths, training_areas,
                communication_style, recommendation
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            agent_id,
            result.get('agent_name'),
            result.get('comments_analysed'),
            scores.get('Technical Depth'),
            scores.get('Communication Clarity'),
            scores.get('Empathy & Tone'),
            scores.get('Original Responses'),
            scores.get('First Contact Resolution'),
            result.get('summary'),
            json.dumps(result.get('strengths', [])),
            json.dumps(result.get('training_areas', [])),
            json.dumps(result.get('communication_style', [])),
            result.get('recommendation')
        ))
        conn.commit()

        results.append(result)

    conn.close()
    return jsonify({'results': results})

@app.route('/report')
def report():
    conn = get_db()
    cursor = conn.cursor()

    # Get latest analysis per agent
    cursor.execute("""
        SELECT DISTINCT ON (agent_id)
            agent_id, agent_name, analysed_at, comments_analysed,
            score_technical_depth, score_communication_clarity,
            score_empathy_tone, score_original_responses,
            score_first_contact_resolution,
            summary, strengths, training_areas,
            communication_style, recommendation
        FROM agent_analysis
        ORDER BY agent_id, analysed_at DESC
    """)
    agents = cursor.fetchall()

    # Get previous overall score per agent for comparison
    cursor.execute("""
        SELECT DISTINCT ON (agent_id)
            agent_id,
            ROUND((
                score_technical_depth + score_communication_clarity +
                score_empathy_tone + score_original_responses +
                score_first_contact_resolution
            ) / 5.0, 1) AS prev_score
        FROM agent_analysis a
        WHERE analysed_at < (
            SELECT MAX(analysed_at) FROM agent_analysis a2 WHERE a2.agent_id = a.agent_id
        )
        ORDER BY agent_id, analysed_at DESC
    """)
    prev_scores = {r['agent_id']: r['prev_score'] for r in cursor.fetchall()}
    conn.close()

    from datetime import datetime
    report_date = datetime.now().strftime("%B %d, %Y")
    report_week = datetime.now().strftime("W%V %Y")

    def score_color(score):
        if score is None: return '#6b6b80'
        if float(score) >= 7.5: return '#1a7a5a'
        if float(score) >= 5.5: return '#a07020'
        return '#9a2040'

    def score_bar(score):
        if score is None: return 0
        return int(float(score) * 10)

    agents_html = ""
    for agent in agents:
        scores = {
            'Technical Depth':          agent['score_technical_depth'],
            'Communication Clarity':    agent['score_communication_clarity'],
            'Empathy & Tone':           agent['score_empathy_tone'],
            'Original Responses':       agent['score_original_responses'],
            'First Contact Resolution': agent['score_first_contact_resolution'],
        }

        overall = round(sum(float(s) for s in scores.values() if s) / len([s for s in scores.values() if s]), 1)
        prev = prev_scores.get(agent['agent_id'])
        if prev:
            diff = round(float(overall) - float(prev), 1)
            color = '#1a7a5a' if diff >= 0 else '#9a2040'
            arrow = '&#9650;' if diff >= 0 else '&#9660;'
            trend = f'<span style="color:{color}">{arrow} {abs(diff)} vs previous</span>'
        else:
            trend = '<span style="color:#6b6b80">First analysis</span>'

        initials = ''.join([n[0] for n in agent['agent_name'].split()[:2]]).upper()

        scores_html = ""
        for label, val in scores.items():
            color = score_color(val)
            bar = score_bar(val)
            scores_html += f"""
            <div class="score-item">
                <div class="score-label">{label}</div>
                <div class="score-row">
                    <div class="score-bar-bg">
                        <div class="score-bar-fill" style="width:{bar}%; background:{color}"></div>
                    </div>
                    <div class="score-num" style="color:{color}">{val}</div>
                </div>
            </div>"""

        strengths = json.loads(agent['strengths']) if agent['strengths'] else []
        training  = json.loads(agent['training_areas']) if agent['training_areas'] else []
        style     = json.loads(agent['communication_style']) if agent['communication_style'] else []

        strengths_html = ''.join([f'<span class="tag green">{s}</span>' for s in strengths])
        training_html  = ''.join([f'<span class="tag red">{t}</span>' for t in training])
        style_html     = ''.join([f'<span class="tag blue">{s}</span>' for s in style])

        agents_html += f"""
        <div class="agent-page">
            <div class="agent-header">
                <div class="avatar">{initials}</div>
                <div class="agent-info">
                    <div class="agent-name">{agent['agent_name']}</div>
                    <div class="agent-meta">{agent['comments_analysed']} replies analysed &middot; {agent['analysed_at'].strftime('%B %d, %Y')} &middot; {trend}</div>
                </div>
                <div class="overall-score" style="color:{score_color(overall)}">
                    <div class="overall-num">{overall}</div>
                    <div class="overall-label">Overall</div>
                </div>
            </div>

            <div class="section">
                <div class="section-title">Summary</div>
                <p class="summary-text">{agent['summary']}</p>
            </div>

            <div class="scores-grid">{scores_html}</div>

            <div class="tags-grid">
                <div class="tags-section">
                    <div class="section-title">Strengths</div>
                    <div class="tags">{strengths_html}</div>
                </div>
                <div class="tags-section">
                    <div class="section-title">Training Areas</div>
                    <div class="tags">{training_html}</div>
                </div>
                <div class="tags-section">
                    <div class="section-title">Communication Style</div>
                    <div class="tags">{style_html}</div>
                </div>
            </div>

            <div class="recommendation">
                <div class="section-title">Recommendation</div>
                <p>{agent['recommendation']}</p>
            </div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <title>Agent Report - {report_date}</title>
  <link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Syne:wght@400;600;700;800&display=swap" rel="stylesheet"/>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'DM Mono', monospace;
      color: #1a1a2e;
      background: white;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    @page {{ size: A4; margin: 0; }}
    .cover {{
      width: 210mm; height: 297mm;
      display: flex; flex-direction: column;
      justify-content: center; align-items: flex-start;
      padding: 60mm 20mm;
      background: #0a0a0f; color: white;
      page-break-after: always;
      position: relative; overflow: hidden;
    }}
    .cover::before {{
      content: ''; position: absolute;
      top: -100px; right: -100px;
      width: 500px; height: 500px;
      background: radial-gradient(circle, rgba(124,106,247,0.3) 0%, transparent 70%);
    }}
    .cover-logo {{
      font-family: 'Syne', sans-serif;
      font-size: 11px; font-weight: 700;
      letter-spacing: 0.3em; text-transform: uppercase;
      color: #7c6af7; margin-bottom: 24px;
    }}
    .cover h1 {{
      font-family: 'Syne', sans-serif;
      font-size: 52px; font-weight: 800;
      line-height: 1.1; color: white; margin-bottom: 16px;
    }}
    .cover-sub {{ font-size: 16px; color: rgba(255,255,255,0.5); margin-bottom: 60px; }}
    .cover-meta {{ font-size: 13px; color: rgba(255,255,255,0.3); line-height: 2; }}
    .cover-meta strong {{ color: rgba(255,255,255,0.7); }}
    .cover-date {{
      position: absolute; bottom: 20mm; right: 20mm;
      font-size: 11px; color: rgba(255,255,255,0.2);
      font-family: 'Syne', sans-serif; letter-spacing: 0.1em;
    }}
    .agent-page {{
      width: 210mm; min-height: 297mm;
      padding: 16mm; page-break-after: always;
      display: flex; flex-direction: column; gap: 14px;
      background: white;
    }}
    .agent-header {{
      display: flex; align-items: center; gap: 16px;
      padding-bottom: 14px; border-bottom: 2px solid #0a0a0f;
    }}
    .avatar {{
      width: 52px; height: 52px; border-radius: 50%;
      background: linear-gradient(135deg, #7c6af7, #f76a8c);
      display: flex; align-items: center; justify-content: center;
      font-family: 'Syne', sans-serif; font-size: 18px; font-weight: 800;
      color: white; flex-shrink: 0;
    }}
    .agent-info {{ flex: 1; }}
    .agent-name {{ font-family: 'Syne', sans-serif; font-size: 24px; font-weight: 800; }}
    .agent-meta {{ font-size: 10px; color: #6b6b80; margin-top: 3px; }}
    .overall-score {{ text-align: center; }}
    .overall-num {{ font-family: 'Syne', sans-serif; font-size: 36px; font-weight: 800; line-height: 1; }}
    .overall-label {{ font-size: 9px; letter-spacing: 0.15em; text-transform: uppercase; color: #6b6b80; margin-top: 2px; }}
    .section-title {{
      font-family: 'Syne', sans-serif; font-size: 10px; font-weight: 700;
      letter-spacing: 0.15em; text-transform: uppercase;
      color: #7c6af7; margin-bottom: 6px;
    }}
    .summary-text {{ font-size: 11px; line-height: 1.7; color: #444; }}
    .scores-grid {{
      display: flex; flex-direction: column; gap: 8px;
      background: #f8f8fc; border: 1px solid #e0e0f0;
      border-radius: 8px; padding: 14px 16px;
    }}
    .score-label {{ font-size: 9px; letter-spacing: 0.1em; text-transform: uppercase; color: #6b6b80; margin-bottom: 4px; }}
    .score-row {{ display: flex; align-items: center; gap: 10px; }}
    .score-bar-bg {{ flex: 1; height: 6px; background: #e0e0f0; border-radius: 3px; overflow: hidden; }}
    .score-bar-fill {{ height: 100%; border-radius: 3px; }}
    .score-num {{ font-family: 'Syne', sans-serif; font-size: 13px; font-weight: 700; width: 24px; text-align: right; }}
    .tags-grid {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }}
    .tags {{ display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }}
    .tag {{ padding: 3px 8px; border-radius: 3px; font-size: 9px; font-weight: 500; }}
    .tag.green {{ background: rgba(106,247,200,0.15); color: #1a7a5a; border: 1px solid rgba(106,247,200,0.4); }}
    .tag.red {{ background: rgba(247,106,140,0.12); color: #9a2040; border: 1px solid rgba(247,106,140,0.3); }}
    .tag.blue {{ background: rgba(124,106,247,0.12); color: #3a2a9a; border: 1px solid rgba(124,106,247,0.3); }}
    .recommendation {{
      background: #0a0a0f; color: white;
      border-radius: 8px; padding: 14px 16px; margin-top: auto;
    }}
    .recommendation .section-title {{ color: #7c6af7; }}
    .recommendation p {{ font-size: 11px; line-height: 1.7; color: rgba(255,255,255,0.7); margin-top: 4px; }}
    .print-btn {{
      position: fixed; bottom: 24px; right: 24px;
      background: #7c6af7; color: white; border: none;
      padding: 12px 24px; font-family: 'Syne', sans-serif;
      font-size: 14px; font-weight: 700; border-radius: 6px;
      cursor: pointer; box-shadow: 0 4px 20px rgba(124,106,247,0.4); z-index: 1000;
    }}
    @media print {{ .print-btn {{ display: none; }} }}
  </style>
</head>
<body>
  <button class="print-btn" onclick="window.print()">Print / Save PDF</button>
  <div class="cover">
    <div class="cover-logo">Intelligence Layer</div>
    <h1>Agent Performance Report</h1>
    <p class="cover-sub">AI-powered analysis of helpdesk agent performance</p>
    <div class="cover-meta">
      <div><strong>Report date:</strong> {report_date}</div>
      <div><strong>Period:</strong> {report_week}</div>
      <div><strong>Agents included:</strong> {len(agents)}</div>
      <div><strong>Data source:</strong> Zendesk · {ZENDESK_SUBDOMAIN}</div>
      <div style="margin-top:16px; font-size:10px; color:rgba(255,255,255,0.2)">Only agent-authored replies were analysed — no customer data was processed.</div>
    </div>
    <div class="cover-date">CONFIDENTIAL</div>
  </div>
  {agents_html}
</body>
</html>"""

    return html


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=False)
