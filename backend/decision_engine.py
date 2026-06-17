"""
Decision-tree based scoring and recommendation engine for the
AI-Powered Cyber Resilience Assessment Platform.

The engine walks a rule-based decision tree (no ML black box - fully
explainable, which matters for compliance/audit use cases) to:
  1. Score each NIST-CSF-aligned domain from 0-100
  2. Derive an overall maturity level (1-5)
  3. Prioritise remediation recommendations (Critical/High/Medium/Low)
  4. Produce a compliance status map against common control families
"""

from datetime import datetime

# ---------------------------------------------------------------------------
# Question bank (domains aligned to NIST CSF functions)
# ---------------------------------------------------------------------------

DOMAINS = [
    {
        "id": "identify",
        "name": "Identify",
        "framework_ref": "NIST CSF: Identify / ISO 27001 A.5, A.8",
        "description": "Asset, data and third-party risk visibility.",
        "questions": [
            {"id": "asset_inventory", "text": "We maintain an up-to-date inventory of all critical IT assets (hardware, software, data)."},
            {"id": "risk_assessment", "text": "We conduct periodic cyber risk assessments to identify threats and vulnerabilities."},
            {"id": "data_classification", "text": "Sensitive data is classified and its storage locations are documented."},
            {"id": "third_party_risk", "text": "We assess the cyber risk posed by vendors and third-party suppliers."},
        ],
    },
    {
        "id": "protect",
        "name": "Protect",
        "framework_ref": "NIST CSF: Protect / ISO 27001 A.9, A.10",
        "description": "Access control, hardening and data protection.",
        "questions": [
            {"id": "access_control", "text": "Access to systems and data is restricted using least-privilege and role-based rules."},
            {"id": "mfa", "text": "Multi-factor authentication (MFA) is enforced for critical systems and remote access."},
            {"id": "patch_management", "text": "Software and systems are patched/updated on a regular, defined schedule."},
            {"id": "data_encryption", "text": "Sensitive data is encrypted at rest and in transit."},
        ],
    },
    {
        "id": "detect",
        "name": "Detect",
        "framework_ref": "NIST CSF: Detect / ISO 27001 A.12",
        "description": "Monitoring and early threat detection.",
        "questions": [
            {"id": "monitoring", "text": "We actively monitor networks and systems for suspicious activity."},
            {"id": "logging", "text": "Security event logs are centrally collected and retained."},
            {"id": "threat_intel", "text": "We use threat intelligence or vendor alerts to track emerging threats."},
            {"id": "vuln_scanning", "text": "We perform regular vulnerability scans across our systems."},
        ],
    },
    {
        "id": "respond",
        "name": "Respond",
        "framework_ref": "NIST CSF: Respond / ISO 27001 A.5.24-26",
        "description": "Incident response readiness.",
        "questions": [
            {"id": "ir_plan", "text": "We have a documented and tested incident response plan."},
            {"id": "ir_roles", "text": "Roles and responsibilities for incident response are clearly defined."},
            {"id": "breach_notification", "text": "We have a process for timely breach notification to regulators/customers."},
            {"id": "tabletop", "text": "We run tabletop exercises or drills to test our response plan."},
        ],
    },
    {
        "id": "recover",
        "name": "Recover",
        "framework_ref": "NIST CSF: Recover / ISO 27001 A.5.29-30",
        "description": "Business continuity and resilience.",
        "questions": [
            {"id": "backup", "text": "Critical data is backed up regularly and restoration is tested."},
            {"id": "bcp", "text": "We have a documented business continuity / disaster recovery plan."},
            {"id": "recovery_time", "text": "We have defined recovery time objectives (RTO) for critical systems."},
            {"id": "lessons_learned", "text": "After incidents, we document lessons learned and update plans accordingly."},
        ],
    },
    {
        "id": "govern",
        "name": "Govern",
        "framework_ref": "NIST CSF: Govern / ISO 27001 A.5.1-4",
        "description": "Policy, training, ownership and compliance tracking.",
        "questions": [
            {"id": "policy", "text": "We have written, management-approved cybersecurity policies."},
            {"id": "training", "text": "Employees receive regular cybersecurity awareness training."},
            {"id": "compliance_mapping", "text": "We track compliance against a recognised framework (ISO 27001, NIST CSF, GDPR, etc.)."},
            {"id": "budget", "text": "Cybersecurity has dedicated budget and clear management ownership."},
        ],
    },
]

LIKERT_OPTIONS = [
    {"value": 0, "label": "Not in place"},
    {"value": 1, "label": "Ad hoc / informal"},
    {"value": 2, "label": "Defined but inconsistent"},
    {"value": 3, "label": "Consistently applied"},
    {"value": 4, "label": "Optimized & reviewed regularly"},
]

MATURITY_LEVELS = [
    (0, 20, 1, "Initial", "Cyber resilience practices are largely absent or reactive."),
    (20, 40, 2, "Developing", "Basic practices exist but are inconsistent and undocumented."),
    (40, 60, 3, "Defined", "Practices are documented and applied, but not consistently measured."),
    (60, 80, 4, "Managed", "Practices are consistently applied, monitored and measured."),
    (80, 101, 5, "Optimized", "Practices are mature, continuously improved and risk-driven."),
]

DOMAIN_LOOKUP = {d["id"]: d for d in DOMAINS}
QUESTION_TO_DOMAIN = {
    q["id"]: d["id"] for d in DOMAINS for q in d["questions"]
}


# ---------------------------------------------------------------------------
# Step 1: Scoring
# ---------------------------------------------------------------------------

def compute_domain_scores(answers: dict) -> dict:
    """answers: {question_id: int(0-4)} -> {domain_id: score(0-100)}"""
    totals = {d["id"]: [] for d in DOMAINS}
    for qid, value in answers.items():
        domain_id = QUESTION_TO_DOMAIN.get(qid)
        if domain_id is None:
            continue
        try:
            v = max(0, min(4, int(value)))
        except (TypeError, ValueError):
            v = 0
        totals[domain_id].append(v)

    scores = {}
    for domain_id, values in totals.items():
        if not values:
            scores[domain_id] = 0
        else:
            scores[domain_id] = round((sum(values) / (len(values) * 4)) * 100, 1)
    return scores


def overall_score(domain_scores: dict) -> float:
    if not domain_scores:
        return 0.0
    return round(sum(domain_scores.values()) / len(domain_scores), 1)


def maturity_level(score: float) -> dict:
    for low, high, level, label, desc in MATURITY_LEVELS:
        if low <= score < high:
            return {"level": level, "label": label, "description": desc}
    return {"level": 5, "label": "Optimized", "description": MATURITY_LEVELS[-1][4]}


def domain_severity(score: float) -> str:
    """Decision-tree leaf: classify a domain score into a severity bucket."""
    if score < 40:
        return "high"
    if score < 70:
        return "medium"
    return "low"


# ---------------------------------------------------------------------------
# Step 2: Decision-tree recommendation engine
# ---------------------------------------------------------------------------

_DOMAIN_RECOMMENDATIONS = {
    "identify": {
        "high": ("Build a baseline asset & risk register",
                 "Start with a simple spreadsheet inventory of devices, software and data stores, then run a lightweight risk assessment against it within 30 days."),
        "medium": ("Formalise risk assessment cadence",
                   "Move from ad-hoc reviews to a scheduled quarterly risk assessment, and extend the inventory to cover third-party/vendor systems."),
        "low": ("Maintain asset & risk visibility",
                "Keep the asset inventory and risk register current as systems and vendors change; review annually."),
    },
    "protect": {
        "high": ("Close basic access & patching gaps",
                 "Enforce MFA on email, remote access and admin accounts, and put critical systems on a monthly patch cycle immediately - these are the most exploited gaps for SMEs."),
        "medium": ("Tighten access control and encryption",
                   "Move to role-based least-privilege access and ensure sensitive data is encrypted at rest and in transit."),
        "low": ("Sustain protective controls",
                "Continue periodic access reviews and patch compliance audits."),
    },
    "detect": {
        "high": ("Stand up basic monitoring",
                 "Enable centralized logging (even a free SIEM/log aggregator) and turn on built-in alerts from cloud/email providers as a first step."),
        "medium": ("Expand detection coverage",
                   "Add regular vulnerability scanning and subscribe to a threat-intelligence feed relevant to your sector."),
        "low": ("Tune detection capability",
                "Continue refining alert thresholds and reduce false positives through regular tuning."),
    },
    "respond": {
        "high": ("Create an incident response plan",
                 "Draft a one-page incident response plan defining who does what during an incident, and identify an external IR contact in case of a major breach."),
        "medium": ("Test the response plan",
                   "Run a tabletop exercise simulating a ransomware or phishing incident, and document a breach-notification procedure."),
        "low": ("Keep response plans current",
                "Review and update the incident response plan after every drill or real incident."),
    },
    "recover": {
        "high": ("Implement tested backups",
                 "Set up automated backups for critical data with at least one offline/immutable copy, and test restoration this month."),
        "medium": ("Define recovery objectives",
                   "Document recovery time objectives (RTO) per critical system and formalise a business continuity plan."),
        "low": ("Validate continuity readiness",
                "Continue periodic restoration tests and update the continuity plan as systems change."),
    },
    "govern": {
        "high": ("Establish baseline governance",
                 "Approve a short cybersecurity policy and run a single awareness session for all staff covering phishing and password hygiene."),
        "medium": ("Operationalise governance",
                   "Map current practices against a recognised framework (e.g., NIST CSF) and assign a named budget/owner for security."),
        "low": ("Continue governance maturity",
                "Keep policies and training current, and report compliance status to leadership periodically."),
    },
}

_PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def generate_recommendations(domain_scores: dict, profile: dict | None = None) -> list:
    """
    Walks a decision tree over domain scores (+ org profile) to produce
    a prioritised list of recommendations. Pure rule-based logic so every
    recommendation is explainable and auditable.
    """
    profile = profile or {}
    recs = []

    # --- Leaf rules: one recommendation per domain based on its severity bucket
    for domain_id, score in domain_scores.items():
        severity = domain_severity(score)
        title, desc = _DOMAIN_RECOMMENDATIONS[domain_id][severity]
        priority = {"high": "high", "medium": "medium", "low": "low"}[severity]
        recs.append({
            "priority": priority,
            "domain": DOMAIN_LOOKUP[domain_id]["name"],
            "domain_id": domain_id,
            "title": title,
            "description": desc,
        })

    # --- Cross-domain branch rules (compound conditions escalate priority) ---
    protect = domain_scores.get("protect", 0)
    detect = domain_scores.get("detect", 0)
    respond = domain_scores.get("respond", 0)
    recover = domain_scores.get("recover", 0)
    govern = domain_scores.get("govern", 0)

    if protect < 50 and detect < 50:
        recs.append({
            "priority": "critical",
            "domain": "Protect + Detect",
            "domain_id": "protect_detect",
            "title": "High exposure to undetected compromise",
            "description": "Weak preventive controls combined with low detection coverage means an intrusion could go unnoticed for a long time. Prioritise MFA/patching alongside basic log monitoring together, not sequentially.",
        })

    if respond < 40 and recover < 40:
        recs.append({
            "priority": "critical",
            "domain": "Respond + Recover",
            "domain_id": "respond_recover",
            "title": "Limited ability to survive a major incident",
            "description": "Without an incident response plan or tested backups, a ransomware event could halt operations indefinitely. Stand up backups and a basic IR plan in parallel as the top priority.",
        })

    if govern < 40 and (protect < 50 or detect < 50):
        recs.append({
            "priority": "high",
            "domain": "Govern",
            "domain_id": "govern_followup",
            "title": "Lack of ownership is slowing technical fixes",
            "description": "Technical gaps often persist when no one owns cybersecurity budget or decisions. Assign a named owner (even part-time) before/alongside technical remediation.",
        })

    # --- Profile-based rules ---
    size = (profile.get("size") or "").lower()
    sector = (profile.get("sector") or "").lower()

    if size in ("micro", "small") and govern < 60:
        recs.append({
            "priority": "medium",
            "domain": "Govern",
            "domain_id": "govern_smb",
            "title": "Consider a managed security service",
            "description": "For small teams without dedicated IT/security staff, a managed detection & response (MDR) or virtual CISO service can close gaps faster than building in-house capability.",
        })

    if sector in ("finance", "banking", "healthcare", "health"):
        recs.append({
            "priority": "high",
            "domain": "Govern",
            "domain_id": "regulatory",
            "title": "Confirm sector-specific regulatory obligations",
            "description": f"Organisations in {sector} typically face additional breach-notification and audit requirements (e.g., GDPR, HIPAA, DORA). Verify these are reflected in your incident response and governance plans.",
        })

    recs.sort(key=lambda r: _PRIORITY_ORDER.get(r["priority"], 9))
    return recs


# ---------------------------------------------------------------------------
# Step 3: Compliance monitoring
# ---------------------------------------------------------------------------

_CONTROL_FAMILY = {
    "identify": "ISO 27001 A.5/A.8 - Asset & Risk Management",
    "protect": "ISO 27001 A.9/A.10 - Access Control & Cryptography",
    "detect": "ISO 27001 A.12 - Operations Security & Monitoring",
    "respond": "ISO 27001 A.5.24-26 - Incident Management",
    "recover": "ISO 27001 A.5.29-30 - Business Continuity",
    "govern": "ISO 27001 A.5.1-4 - Policies & Organisation",
}


def compliance_status(domain_scores: dict) -> list:
    rows = []
    for domain_id, score in domain_scores.items():
        if score >= 70:
            status = "Compliant"
        elif score >= 40:
            status = "Partial"
        else:
            status = "Non-compliant"
        rows.append({
            "domain": DOMAIN_LOOKUP[domain_id]["name"],
            "domain_id": domain_id,
            "control_family": _CONTROL_FAMILY[domain_id],
            "score": score,
            "status": status,
        })
    rows.sort(key=lambda r: r["score"])
    return rows


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def run_assessment(answers: dict, profile: dict | None = None) -> dict:
    domain_scores = compute_domain_scores(answers)
    overall = overall_score(domain_scores)
    level = maturity_level(overall)
    recommendations = generate_recommendations(domain_scores, profile)
    compliance = compliance_status(domain_scores)

    return {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "domain_scores": domain_scores,
        "overall_score": overall,
        "maturity": level,
        "recommendations": recommendations,
        "compliance": compliance,
    }
