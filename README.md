# Aegis &mdash; AI-Powered Cyber Resilience Assessment and Decision Support Platform

A prototype collaborative platform that helps SMEs self-assess their cyber
resilience maturity, get a prioritized, decision-tree&ndash;generated
remediation plan, and monitor compliance against common control families.

## Features

- **Collaborative workspaces** &mdash; teams share results by entering the same
  organization name; profile (sector/size) is reused across sessions.
- **Self-assessment workflow** &mdash; a guided, 6-domain / 24-question wizard
  aligned to the NIST Cybersecurity Framework (Identify, Protect, Detect,
  Respond, Recover, Govern).
- **Decision-tree recommendation engine** (`backend/decision_engine.py`) &mdash;
  fully rule-based and explainable: per-domain leaf rules, cross-domain
  compound rules (e.g. weak Protect + weak Detect &rarr; escalated risk), and
  organization-profile rules (size/sector).
- **Compliance monitoring** &mdash; maps domain scores to ISO/IEC 27001 control
  families with Compliant / Partial / Non-compliant status.
- **Reporting** &mdash; printable/exportable HTML report per assessment
  (browser "Print to PDF" supported).
- **Resilience trend tracking** &mdash; history chart across repeated
  assessments for the same organization.

## Tech stack

- **Backend:** Python, Flask, SQLite (zero external services to install)
- **Frontend:** Vanilla HTML/CSS/JS single-page app, Chart.js (via CDN) for
  the radar/trend visualizations

## Getting started

```bash
cd backend
pip install -r requirements.txt
python app.py
```

Then open **http://localhost:5000** in your browser. The Flask app serves
both the API and the frontend, so there's nothing else to configure.

The SQLite database file (`backend/database.db`) is created automatically
on first run.

## Project structure

```
cyber-resilience-platform/
├── backend/
│   ├── app.py                # Flask app: routes, SQLite persistence, report HTML
│   ├── decision_engine.py    # Scoring, maturity levels, decision-tree recommendations,
│   │                         # compliance mapping, question bank
│   ├── requirements.txt
│   └── database.db           # created at runtime
└── frontend/
    ├── index.html             # SPA shell (setup / dashboard / wizard / results views)
    ├── css/style.css
    └── js/app.js              # view logic, API calls, Chart.js rendering
```

## API reference

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/questions` | Domain/question bank + Likert scale options |
| POST | `/api/organizations` | Create or fetch a workspace by name |
| GET | `/api/organizations/<id>` | Fetch a workspace |
| GET | `/api/organizations/<id>/assessments` | List an org's assessment history |
| POST | `/api/assessments` | Submit answers, get scored + scored result |
| GET | `/api/assessments/<id>` | Fetch a stored assessment result |
| GET | `/api/assessments/<id>/report.html` | Printable compliance/recommendation report |

## Extending the prototype

- Swap SQLite for Postgres by changing `get_db()` in `app.py`.
- Add real authentication (the current "collaborative" model is name-based,
  intentionally lightweight for a prototype).
- Add more domains/questions or re-weight scoring in `decision_engine.py`
  without touching the frontend &mdash; the question bank drives the UI.
- Plug in an LLM to turn `recommendations` into a generated narrative report,
  or to auto-suggest a domain weighting based on a free-text company
  description.
