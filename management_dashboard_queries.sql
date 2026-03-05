-- ══════════════════════════════════════════════════════════════
-- Management Dashboard SQL Queries
-- All queries pull from the agent_analysis table
-- Run agent_analysis.py weekly to build up trend data
-- ══════════════════════════════════════════════════════════════


-- ──────────────────────────────────────────────
-- PANEL 1: Agent Scores Overview (latest run)
-- Visualization: Bar chart, Horizontal
-- Shows all agents side by side across all 5 scores
-- ──────────────────────────────────────────────
SELECT
    agent_name                      AS "Agent",
    score_technical_depth           AS "Technical Depth",
    score_communication_clarity     AS "Communication Clarity",
    score_empathy_tone              AS "Empathy & Tone",
    score_original_responses        AS "Original Responses",
    score_first_contact_resolution  AS "First Contact Resolution"
FROM agent_analysis
WHERE analysed_at = (
    SELECT MAX(analysed_at)
    FROM agent_analysis a2
    WHERE a2.agent_id = agent_analysis.agent_id
)
ORDER BY (
    score_technical_depth +
    score_communication_clarity +
    score_empathy_tone +
    score_original_responses +
    score_first_contact_resolution
) / 5.0 DESC;


-- ──────────────────────────────────────────────
-- PANEL 2: Overall Team Average Score
-- Visualization: Stat
-- Single number — team health at a glance
-- ──────────────────────────────────────────────
SELECT
    ROUND(AVG(
        (score_technical_depth +
         score_communication_clarity +
         score_empathy_tone +
         score_original_responses +
         score_first_contact_resolution) / 5.0
    ), 1) AS "Team Avg Score"
FROM agent_analysis
WHERE analysed_at = (
    SELECT MAX(analysed_at)
    FROM agent_analysis a2
    WHERE a2.agent_id = agent_analysis.agent_id
);


-- ──────────────────────────────────────────────
-- PANEL 3: Team Weakest Areas
-- Visualization: Bar chart
-- Shows average score per category across the whole team
-- Immediately shows where the team needs training
-- ──────────────────────────────────────────────
SELECT
    'Technical Depth'          AS "Category",
    ROUND(AVG(score_technical_depth), 1) AS "Team Average"
FROM agent_analysis
WHERE analysed_at = (SELECT MAX(analysed_at) FROM agent_analysis a2 WHERE a2.agent_id = agent_analysis.agent_id)
UNION ALL
SELECT
    'Communication Clarity',
    ROUND(AVG(score_communication_clarity), 1)
FROM agent_analysis
WHERE analysed_at = (SELECT MAX(analysed_at) FROM agent_analysis a2 WHERE a2.agent_id = agent_analysis.agent_id)
UNION ALL
SELECT
    'Empathy & Tone',
    ROUND(AVG(score_empathy_tone), 1)
FROM agent_analysis
WHERE analysed_at = (SELECT MAX(analysed_at) FROM agent_analysis a2 WHERE a2.agent_id = agent_analysis.agent_id)
UNION ALL
SELECT
    'Original Responses',
    ROUND(AVG(score_original_responses), 1)
FROM agent_analysis
WHERE analysed_at = (SELECT MAX(analysed_at) FROM agent_analysis a2 WHERE a2.agent_id = agent_analysis.agent_id)
UNION ALL
SELECT
    'First Contact Resolution',
    ROUND(AVG(score_first_contact_resolution), 1)
FROM agent_analysis
WHERE analysed_at = (SELECT MAX(analysed_at) FROM agent_analysis a2 WHERE a2.agent_id = agent_analysis.agent_id)
ORDER BY "Team Average" ASC;


-- ──────────────────────────────────────────────
-- PANEL 4: Agents Needing Most Attention
-- Visualization: Table
-- Agents with lowest overall average score
-- ──────────────────────────────────────────────
SELECT
    agent_name AS "Agent",
    ROUND((
        score_technical_depth +
        score_communication_clarity +
        score_empathy_tone +
        score_original_responses +
        score_first_contact_resolution
    ) / 5.0, 1) AS "Overall Score",
    score_technical_depth           AS "Tech",
    score_communication_clarity     AS "Clarity",
    score_empathy_tone              AS "Empathy",
    score_original_responses        AS "Original",
    score_first_contact_resolution  AS "FCR"
FROM agent_analysis
WHERE analysed_at = (
    SELECT MAX(analysed_at)
    FROM agent_analysis a2
    WHERE a2.agent_id = agent_analysis.agent_id
)
ORDER BY "Overall Score" ASC
LIMIT 10;


-- ──────────────────────────────────────────────
-- PANEL 5: Score Trends Over Time (per agent)
-- Visualization: Time series / Line chart
-- Format: Time series
-- Gets more useful after several weekly runs
-- ──────────────────────────────────────────────
SELECT
    DATE_TRUNC('day', analysed_at) AS time,
    agent_name AS metric,
    ROUND((
        score_technical_depth +
        score_communication_clarity +
        score_empathy_tone +
        score_original_responses +
        score_first_contact_resolution
    ) / 5.0, 1) AS "Overall Score"
FROM agent_analysis
ORDER BY time ASC;


-- ──────────────────────────────────────────────
-- PANEL 6: Team Score Trend Over Time
-- Visualization: Time series / Line chart
-- Format: Time series
-- Shows if the team is improving overall week on week
-- ──────────────────────────────────────────────
SELECT
    DATE_TRUNC('day', analysed_at) AS time,
    ROUND(AVG((
        score_technical_depth +
        score_communication_clarity +
        score_empathy_tone +
        score_original_responses +
        score_first_contact_resolution
    ) / 5.0), 1) AS "Team Average Score"
FROM agent_analysis
GROUP BY DATE_TRUNC('day', analysed_at)
ORDER BY time ASC;


-- ──────────────────────────────────────────────
-- PANEL 7: Top Performers
-- Visualization: Table
-- Agents with highest overall score — celebrate the best!
-- ──────────────────────────────────────────────
SELECT
    agent_name AS "Agent",
    ROUND((
        score_technical_depth +
        score_communication_clarity +
        score_empathy_tone +
        score_original_responses +
        score_first_contact_resolution
    ) / 5.0, 1) AS "Overall Score",
    comments_analysed AS "Replies Analysed"
FROM agent_analysis
WHERE analysed_at = (
    SELECT MAX(analysed_at)
    FROM agent_analysis a2
    WHERE a2.agent_id = agent_analysis.agent_id
)
ORDER BY "Overall Score" DESC
LIMIT 5;


-- ──────────────────────────────────────────────
-- PANEL 8: Most Improved Agents
-- Visualization: Table
-- Compares latest run vs previous run per agent
-- Requires at least 2 analysis runs
-- ──────────────────────────────────────────────
WITH runs AS (
    SELECT
        agent_id,
        agent_name,
        analysed_at,
        ROUND((
            score_technical_depth +
            score_communication_clarity +
            score_empathy_tone +
            score_original_responses +
            score_first_contact_resolution
        ) / 5.0, 1) AS overall_score,
        ROW_NUMBER() OVER (PARTITION BY agent_id ORDER BY analysed_at DESC) AS rn
    FROM agent_analysis
)
SELECT
    latest.agent_name       AS "Agent",
    latest.overall_score    AS "Latest Score",
    previous.overall_score  AS "Previous Score",
    (latest.overall_score - previous.overall_score) AS "Improvement"
FROM runs latest
JOIN runs previous ON latest.agent_id = previous.agent_id AND previous.rn = 2
WHERE latest.rn = 1
ORDER BY "Improvement" DESC;
