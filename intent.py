"""
Intent engine — exactly like Copilot Studio topics.
Each TOPIC has trigger phrases. The engine scores every message
against all topics and picks the best match.
No API key required — pure keyword/pattern matching.
"""
import re

TOPICS = {
    # ── Employee ──────────────────────────────────────────────────────────────
    "raise_ticket": [
        "raise", "create ticket", "new ticket", "open ticket", "log ticket",
        "report issue", "report problem", "submit ticket", "i need help",
        "not working", "broken", "issue with", "problem with", "can't",
        "cannot", "wifi", "internet", "vpn", "password", "printer",
        "email", "laptop", "computer", "software", "hardware", "access",
        "install", "slow", "error", "crash", "locked out", "reset",
    ],
    "update_ticket": [
        "update ticket", "edit ticket", "change ticket", "modify ticket",
        "update my ticket", "change subject", "change description",
        "change priority", "update the ticket", "edit my ticket",
        "update priority", "change my ticket",
    ],
    "my_tickets": [
        "my tickets", "my requests", "my issues", "show tickets", "check tickets",
        "list tickets", "view tickets", "what tickets", "open tickets i have",
        "my open", "my pending", "ticket history", "all my tickets",
        "show my", "view my",
    ],
    "ticket_status": [
        "status", "check ticket", "ticket number", "ticket #", "ticket id",
        "what happened to", "update on", "progress on", "where is my",
        "what is the status",
    ],
    "add_note": [
        "add note", "update ticket", "reply to ticket", "comment on",
        "add comment", "respond to", "follow up on ticket",
        "add a note", "message on ticket",
    ],
    "cancel_ticket": [
        "cancel ticket", "cancel my ticket", "withdraw ticket", "remove ticket",
        "delete ticket", "no longer need", "issue resolved itself",
        "cancel request", "abandon ticket", "cancel the ticket",
    ],
    "search_kb": [
        "how do i", "how to", "knowledge base", "self help", "article",
        "guide", "fix", "troubleshoot", "find article", "search for",
        "what is", "steps to", "instructions", "kb", "search kb",
    ],
    # ── Manager / Agent ───────────────────────────────────────────────────────
    "team_tickets": [
        "team tickets", "all tickets", "queue", "open queue", "team queue",
        "show all", "list all tickets", "pending tickets", "resolved tickets",
        "team issues", "team requests", "all open tickets",
    ],
    "analytics": [
        "analytics", "stats", "statistics", "dashboard", "overview",
        "how many tickets", "ticket count", "numbers", "summary",
        "performance", "metrics", "live dashboard", "live analytics",
    ],
    "sla_breaches": [
        "sla", "breach", "breached", "overdue", "at risk", "late tickets",
        "sla report", "sla status", "deadline", "sla breach",
    ],
    "unassigned": [
        "unassigned", "no agent", "orphan", "not assigned", "without agent",
        "who is handling", "needs assignment", "unassigned tickets",
    ],
    "assign_ticket": [
        "assign", "allocate", "give ticket to", "transfer ticket",
        "reassign", "hand over", "assign ticket", "assign to",
    ],
    "resolve_ticket": [
        "resolve", "mark resolved", "mark as done",
        "fix ticket", "complete ticket", "ticket done", "issue fixed",
        "resolve ticket",
    ],
    "close_ticket": [
        "close ticket", "close this ticket", "mark as closed", "permanently close",
        "close and archive",
    ],
    "escalate_ticket": [
        "escalate", "urgent escalation", "escalate ticket",
        "escalate to manager", "needs escalation",
    ],
    "weekly_report": [
        "weekly", "week report", "7 day", "seven day", "this week",
        "last week", "report", "weekly summary", "weekly report",
    ],
    "assets": [
        "asset", "equipment", "laptop assigned", "devices", "hardware assigned",
        "what equipment", "user equipment", "assets for", "look up assets",
        "check assets",
    ],
    "add_employee": [
        "add employee", "new employee", "onboard", "create user",
        "new user", "new hire", "new staff", "add user", "register user",
    ],
    # ── Meta ──────────────────────────────────────────────────────────────────
    "help": [
        "help", "what can you do", "menu", "options", "capabilities",
        "commands", "what do you support", "what can aria do",
    ],
    "greeting": [
        "hello", "hi", "hey", "good morning", "good afternoon", "good evening",
        "howdy", "sup", "hiya", "morning", "afternoon",
    ],
}


def detect_intent(text: str) -> str:
    t = text.lower().strip()

    # Direct ID pattern — user typed a ticket number
    if re.search(r"#?\d{3,}", t):
        if "assign"  in t: return "assign_ticket"
        if any(w in t for w in ["resolve", "complete", "done"]): return "resolve_ticket"
        if any(w in t for w in ["close", "archive"]): return "close_ticket"
        if "escalate" in t: return "escalate_ticket"
        if any(w in t for w in ["cancel", "delete", "remove", "withdraw"]): return "cancel_ticket"
        if any(w in t for w in ["note", "comment", "reply", "add"]): return "add_note"
        if any(w in t for w in ["update", "edit", "change", "modify"]): return "update_ticket"
        return "ticket_status"

    scores = {}
    for intent, phrases in TOPICS.items():
        score = 0
        for phrase in phrases:
            if phrase in t:
                score += len(phrase.split())
        if score:
            scores[intent] = score

    if not scores:
        return "unknown"
    return max(scores, key=scores.get)


def extract_ticket_id(text: str) -> str | None:
    m = re.search(r"#?\s*(\d{3,})", text)
    return m.group(1) if m else None


def extract_email(text: str) -> str | None:
    m = re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text)
    return m.group(0) if m else None


def extract_priority(text: str) -> int:
    t = text.lower()
    if "urgent" in t: return 4
    if "high"   in t: return 3
    if "medium" in t: return 2
    if "low"    in t: return 1
    return 2


def extract_category(text: str) -> str:
    t = text.lower()
    cats = {
        "Network":              ["wifi","network","internet","ethernet","connectivity"],
        "Hardware":             ["laptop","computer","desktop","monitor","keyboard","mouse","hardware"],
        "Software":             ["software","app","application","install","program","windows","office"],
        "Email":                ["email","outlook","mail","inbox","calendar"],
        "VPN":                  ["vpn","remote","tunnel","connect from home"],
        "Printer":              ["printer","print","scan","scanner","photocopier"],
        "Access & Permissions": ["access","permission","login","password","locked","account","reset"],
    }
    for cat, keywords in cats.items():
        if any(k in t for k in keywords):
            return cat
    return "Other"
