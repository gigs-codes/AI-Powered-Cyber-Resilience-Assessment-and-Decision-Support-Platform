"""
AI-Powered Cyber Resilience Assessment and Decision Support Platform
Backend (Flask + SQLite)

Run:
    pip install -r requirements.txt
    python app.py
Then open http://localhost:5000
"""

import json
import os
import sqlite3
from datetime import datetime

from flask import Flask, jsonify, request, g, send_from_directory

import decision_engine as engine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database.db")
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")

app = Flask(__name__, static_folder=None)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS organizations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            sector TEXT,
            size TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            org_id INTEGER NOT NULL,
            answers_json TEXT NOT NULL,
            domain_scores_json TEXT NOT NULL,
            overall_score REAL NOT NULL,
            maturity_level INTEGER NOT NULL,
            maturity_label TEXT NOT NULL,
            recommendations_json TEXT NOT NULL,
            compliance_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (org_id) REFERENCES organizations (id)
        );
        """
    )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Static frontend serving (single-origin, no CORS hassle for the "fast" setup)
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    full_path = os.path.join(FRONTEND_DIR, path)
    if os.path.isfile(full_path):
        return send_from_directory(FRONTEND_DIR, path)
    return send_from_directory(FRONTEND_DIR, "index.html")


# ---------------------------------------------------------------------------
# API: questionnaire
# ---------------------------------------------------------------------------

@app.route("/api/questions")
def api_questions():
    return jsonify({
        "domains": engine.DOMAINS,
        "options": engine.LIKERT_OPTIONS,
    })


# ---------------------------------------------------------------------------
# API: organizations (lightweight, name-based "collaborative" workspace)
# ---------------------------------------------------------------------------

@app.route("/api/organizations", methods=["POST"])
def api_create_or_get_org():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    sector = (data.get("sector") or "").strip()
    size = (data.get("size") or "").strip()

    if not name:
        return jsonify({"error": "Organization name is required."}), 400

    db = get_db()
    row = db.execute(
        "SELECT * FROM organizations WHERE name = ? COLLATE NOCASE", (name,)
    ).fetchone()

    if row is None:
        db.execute(
            "INSERT INTO organizations (name, sector, size, created_at) VALUES (?, ?, ?, ?)",
            (name, sector, size, datetime.utcnow().isoformat() + "Z"),
        )
        db.commit()
        row = db.execute(
            "SELECT * FROM organizations WHERE name = ? COLLATE NOCASE", (name,)
        ).fetchone()
    else:
        # keep profile fresh if user re-entered sector/size
        if sector or size:
            db.execute(
                "UPDATE organizations SET sector = COALESCE(?, sector), size = COALESCE(?, size) WHERE id = ?",
                (sector or row["sector"], size or row["size"], row["id"]),
            )
            db.commit()
            row = db.execute("SELECT * FROM organizations WHERE id = ?", (row["id"],)).fetchone()

    return jsonify(dict(row))


@app.route("/api/organizations/<int:org_id>")
def api_get_org(org_id):
    db = get_db()
    row = db.execute("SELECT * FROM organizations WHERE id = ?", (org_id,)).fetchone()
    if row is None:
        return jsonify({"error": "Organization not found."}), 404
    return jsonify(dict(row))


# ---------------------------------------------------------------------------
# API: assessments
# ---------------------------------------------------------------------------

@app.route("/api/assessments", methods=["POST"])
def api_submit_assessment():
    data = request.get_json(force=True) or {}
    org_id = data.get("org_id")
    answers = data.get("answers") or {}

    if not org_id:
        return jsonify({"error": "org_id is required."}), 400
    if not answers:
        return jsonify({"error": "answers are required."}), 400

    db = get_db()
    org_row = db.execute("SELECT * FROM organizations WHERE id = ?", (org_id,)).fetchone()
    if org_row is None:
        return jsonify({"error": "Organization not found."}), 404

    profile = {"sector": org_row["sector"], "size": org_row["size"]}
    result = engine.run_assessment(answers, profile)

    db.execute(
        """
        INSERT INTO assessments
            (org_id, answers_json, domain_scores_json, overall_score,
             maturity_level, maturity_label, recommendations_json, compliance_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            org_id,
            json.dumps(answers),
            json.dumps(result["domain_scores"]),
            result["overall_score"],
            result["maturity"]["level"],
            result["maturity"]["label"],
            json.dumps(result["recommendations"]),
            json.dumps(result["compliance"]),
            result["generated_at"],
        ),
    )
    db.commit()
    new_id = db.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    result["assessment_id"] = new_id
    result["org"] = dict(org_row)
    return jsonify(result)


@app.route("/api/organizations/<int:org_id>/assessments")
def api_list_assessments(org_id):
    db = get_db()
    rows = db.execute(
        "SELECT id, overall_score, maturity_level, maturity_label, created_at "
        "FROM assessments WHERE org_id = ? ORDER BY created_at ASC",
        (org_id,),
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/assessments/<int:assessment_id>")
def api_get_assessment(assessment_id):
    db = get_db()
    row = db.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    if row is None:
        return jsonify({"error": "Assessment not found."}), 404

    org = db.execute("SELECT * FROM organizations WHERE id = ?", (row["org_id"],)).fetchone()

    return jsonify({
        "assessment_id": row["id"],
        "org": dict(org) if org else None,
        "domain_scores": json.loads(row["domain_scores_json"]),
        "overall_score": row["overall_score"],
        "maturity": {"level": row["maturity_level"], "label": row["maturity_label"]},
        "recommendations": json.loads(row["recommendations_json"]),
        "compliance": json.loads(row["compliance_json"]),
        "generated_at": row["created_at"],
    })


@app.route("/api/assessments/<int:assessment_id>/report.html")
def api_report_html(assessment_id):
    db = get_db()
    row = db.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
    if row is None:
        return "Assessment not found", 404
    org = db.execute("SELECT * FROM organizations WHERE id = ?", (row["org_id"],)).fetchone()

    domain_scores = json.loads(row["domain_scores_json"])
    recommendations = json.loads(row["recommendations_json"])
    compliance = json.loads(row["compliance_json"])

    domain_rows = "".join(
        f"<tr><td>{engine.DOMAIN_LOOKUP[d]['name']}</td><td>{s}</td></tr>"
        for d, s in domain_scores.items()
    )
    rec_rows = "".join(
        f"<tr><td class='pr-{r['priority']}'>{r['priority'].upper()}</td>"
        f"<td>{r['domain']}</td><td>{r['title']}</td><td>{r['description']}</td></tr>"
        for r in recommendations
    )
    comp_rows = "".join(
        f"<tr><td>{c['domain']}</td><td>{c['control_family']}</td>"
        f"<td>{c['score']}</td><td class='st-{c['status'].lower().replace('-', '')}'>{c['status']}</td></tr>"
        for c in compliance
    )

    html = f"""
    <html><head><title>Cyber Resilience Report - {org['name'] if org else ''}</title>
    <style>
        body {{ font-family: -apple-system, Segoe UI, Arial, sans-serif; margin: 40px; color:#1a1f2b; }}
        h1 {{ margin-bottom: 0; }}
        .sub {{ color:#5b6472; margin-top:4px; }}
        table {{ width:100%; border-collapse: collapse; margin: 20px 0 36px; }}
        th, td {{ border: 1px solid #d8dde3; padding: 8px 10px; text-align:left; font-size: 14px; }}
        th {{ background:#f4f6f8; }}
        .pr-critical {{ color:#b3261e; font-weight:700; }}
        .pr-high {{ color:#b35a00; font-weight:700; }}
        .pr-medium {{ color:#8a7300; font-weight:700; }}
        .pr-low {{ color:#1c7c54; font-weight:700; }}
        .st-compliant {{ color:#1c7c54; font-weight:700; }}
        .st-partial {{ color:#8a7300; font-weight:700; }}
        .st-noncompliant {{ color:#b3261e; font-weight:700; }}
        .score-badge {{ display:inline-block; padding:6px 14px; border-radius:20px; background:#0f5e5a; color:#fff; font-weight:700; }}
        @media print {{ button {{ display:none; }} }}
    </style></head>
    <body>
        <button onclick="window.print()">Print / Save as PDF</button>
        <h1>Cyber Resilience Assessment Report</h1>
        <p class="sub">{org['name'] if org else 'Unknown organization'} &middot; Generated {row['created_at']}</p>
        <p>Overall maturity score: <span class="score-badge">{row['overall_score']} / 100 &mdash; Level {row['maturity_level']}: {row['maturity_label']}</span></p>

        <h2>Domain Scores</h2>
        <table><tr><th>Domain</th><th>Score (0-100)</th></tr>{domain_rows}</table>

        <h2>Compliance Status</h2>
        <table><tr><th>Domain</th><th>Control Family</th><th>Score</th><th>Status</th></tr>{comp_rows}</table>

        <h2>Prioritized Recommendations</h2>
        <table><tr><th>Priority</th><th>Domain</th><th>Recommendation</th><th>Details</th></tr>{rec_rows}</table>
    </body></html>
    """
    return html


if __name__ == "__main__":
    init_db()
    app.run(debug=True, host="0.0.0.0", port=5000)
else:
    init_db()
