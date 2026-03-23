import os, requests

BASE_URL = os.getenv(
    "MIDDLEWARE_BASE_URL",
    "https://saconsulting-freshservice-api-gzarfrhvbharcwfe.ukwest-01.azurewebsites.net"
)

STATUS_MAP   = {2: "Open", 3: "Pending", 4: "Resolved", 5: "Closed"}
PRIORITY_MAP = {1: "Low",  2: "Medium",  3: "High",     4: "Urgent"}


def _req(method, path, api_key, params=None, json=None):
    url     = BASE_URL + path
    headers = {"x-api-key": api_key, "Content-Type": "application/json"}
    r = requests.request(method, url, headers=headers, params=params, json=json, timeout=25)
    try:
        data = r.json()
    except Exception:
        data = {}
    if not r.ok:
        raise ValueError(data.get("detail") or data.get("message") or f"HTTP {r.status_code}")
    return data


def normalise(t):
    if not t:
        return t
    t = dict(t)
    t["id"]             = t.get("id") or t.get("ticket_id") or t.get("display_id") or "?"
    t["status_label"]   = STATUS_MAP.get(t.get("status"),   str(t.get("status",   "?")))
    t["priority_label"] = PRIORITY_MAP.get(t.get("priority"), str(t.get("priority", "?")))
    return t


def normalise_list(lst):
    return [normalise(t) for t in (lst or []) if isinstance(t, dict)]


# ── Auth / Role ───────────────────────────────────────────────────────────────
def get_user_role(email, key):
    """GET /users/role — no role-based auth required, just API key."""
    return _req("GET", "/users/role", key, params={"email": email})


# ── Tickets (End User) ────────────────────────────────────────────────────────
def create_ticket(email, subject, description, priority, category, key):
    """POST /tickets/ — requires registered user; email in query + body."""
    r = _req("POST", "/tickets/", key,
             params={"email": email},
             json=dict(email=email, subject=subject, description=description,
                       priority=int(priority), category=category))
    r["ticket_id"] = r.get("ticket_id") or r.get("id") or "?"
    return r


def list_tickets(email, key):
    """GET /tickets/ — requires registered user; email in query."""
    d = _req("GET", "/tickets/", key, params={"email": email})
    d["tickets"] = normalise_list(d.get("tickets"))
    return d


def get_ticket(tid, key):
    """GET /tickets/{id} — API key only (no email needed)."""
    d   = _req("GET", f"/tickets/{tid}", key)
    raw = d.get("ticket") or d
    if isinstance(raw, dict):
        d["ticket"] = normalise(raw)
    return d


def update_ticket(tid, key, email, subject=None, description=None, priority=None):
    """PUT /tickets/{id} — requires registered user; email in query."""
    payload = {}
    if subject:     payload["subject"]     = subject
    if description: payload["description"] = description
    if priority:    payload["priority"]    = int(priority)
    return _req("PUT", f"/tickets/{tid}", key,
                params={"email": email},
                json=payload)


def add_note(tid, body, private, key, email, author_name=""):
    """POST /tickets/{id}/notes — requires registered user; email in query."""
    return _req("POST", f"/tickets/{tid}/notes", key,
                params={"email": email},
                json={"body": body, "private": private,
                      "author_name": author_name, "author_email": email})


def cancel_ticket(tid, key, email):
    """Cancel = set status 5 via PUT — requires registered user."""
    return _req("PUT", f"/tickets/{tid}", key,
                params={"email": email},
                json={"status": 5})


def create_requester(name, email_new, job_title, department, key, caller_email):
    """POST /tickets/requesters — requires manager; caller_email for auth."""
    return _req("POST", "/tickets/requesters", key,
                params={"email": caller_email},
                json=dict(name=name, email=email_new,
                          job_title=job_title, department=department))


# ── Manager / Agent ───────────────────────────────────────────────────────────
def get_team_tickets(key, email, status=None):
    """GET /manager/tickets — requires agent or manager."""
    params = {"email": email}
    if status:
        params["status"] = status
    d = _req("GET", "/manager/tickets", key, params=params)
    d["tickets"] = normalise_list(d.get("tickets"))
    return d


def get_unassigned(key, email):
    """GET /manager/tickets/unassigned — requires agent or manager."""
    d = _req("GET", "/manager/tickets/unassigned", key, params={"email": email})
    d["tickets"] = normalise_list(d.get("tickets"))
    return d


def get_analytics(key, email):
    """GET /manager/analytics — requires manager."""
    return _req("GET", "/manager/analytics", key, params={"email": email})


def get_sla_breaches(key, email):
    """GET /manager/sla-breaches — requires agent or manager."""
    d = _req("GET", "/manager/sla-breaches", key, params={"email": email})
    d["breached_labels"] = d.get("breaches", [])
    d["at_risk_labels"]  = d.get("at_risk",  [])
    return d


def get_assets(asset_email, key, caller_email):
    """GET /manager/assets — requires agent or manager."""
    return _req("GET", "/manager/assets", key,
                params={"email": caller_email, "asset_email": asset_email})


def assign_ticket(tid, agent_email, key, caller_email):
    """PUT /manager/tickets/{id}/assign — requires agent or manager."""
    return _req("PUT", f"/manager/tickets/{tid}/assign", key,
                params={"email": caller_email, "agent_email": agent_email})


def resolve_ticket(tid, note, key, caller_email):
    """POST /manager/tickets/{id}/resolve — requires agent or manager."""
    return _req("POST", f"/manager/tickets/{tid}/resolve", key,
                params={"email": caller_email, "resolution_note": note})


def close_ticket(tid, note, key, caller_email):
    """POST /manager/tickets/{id}/close — requires agent or manager."""
    return _req("POST", f"/manager/tickets/{tid}/close", key,
                params={"email": caller_email, "closing_note": note})


def escalate_ticket(tid, reason, key, caller_email):
    """POST /manager/tickets/{id}/escalate — requires agent or manager."""
    return _req("POST", f"/manager/tickets/{tid}/escalate", key,
                params={"email": caller_email, "reason": reason})


def update_manager_ticket(tid, key, caller_email, new_priority=None, new_status=None):
    """PUT /manager/tickets/{id} — requires agent or manager."""
    params = {"email": caller_email}
    if new_priority: params["new_priority"] = new_priority
    if new_status:   params["new_status"]   = new_status
    return _req("PUT", f"/manager/tickets/{tid}", key, params=params)


def get_weekly_report(key, email):
    """GET /manager/reports/weekly — requires manager."""
    return _req("GET", "/manager/reports/weekly", key, params={"email": email})


def search_kb(query, key):
    """GET /manager/knowledge-base/search — no role required."""
    return _req("GET", "/manager/knowledge-base/search", key, params={"query": query})
