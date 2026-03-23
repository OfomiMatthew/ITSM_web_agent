"""
Conversation state machine — ARIA v5.
All action intents (raise, update, add_note, assign, resolve, close, escalate,
cancel, assets, add_employee) now open HTML modal forms instead of multi-turn flows.
Pure informational intents (my_tickets, ticket_status, analytics, sla, unassigned,
weekly_report, search_kb) remain as conversational flows.
"""
import re
import middleware as mw
from intent import (detect_intent, extract_ticket_id,
                    extract_email, extract_priority, extract_category)

PRIORITY_NAMES = {1: "Low 🟢", 2: "Medium 🔵", 3: "High 🟠", 4: "Urgent 🔴"}


# ─────────────────────────────────────────────────────────────────────────────
# Public entry point
# ─────────────────────────────────────────────────────────────────────────────
def handle(message: str, state: dict, session: dict) -> dict:
    msg  = message.strip()
    flow = state.get("flow")

    # Only remaining multi-turn flows are pure read/lookup
    if flow == "ticket_status": return _flow_ticket_status(msg, state, session)
    if flow == "search_kb":     return _flow_search_kb(msg, state, session)

    intent = detect_intent(msg)
    return _dispatch_intent(intent, msg, session)


# ─────────────────────────────────────────────────────────────────────────────
# Intent dispatcher
# ─────────────────────────────────────────────────────────────────────────────
def _dispatch_intent(intent: str, msg: str, session: dict) -> dict:
    key    = session["api_key"]
    email  = session["email"]
    name   = session["display_name"].split()[0]
    is_mgr = session.get("is_manager") or session.get("is_agent")

    # ── Greeting ──────────────────────────────────────────────────────────────
    if intent == "greeting":
        role_label = ("Manager" if session.get("is_manager")
                      else ("IT Agent" if session.get("is_agent") else ""))
        greeting = f"Hi {name}! 👋 I'm ARIA, your SA Consulting IT support assistant."
        if role_label:
            greeting += f" Signed in as **{role_label}**."
        suggestions = (
            ["📊 Live analytics", "⚠️ SLA breaches", "🎫 Team tickets", "📈 Weekly report"]
            if is_mgr else
            ["🆕 Raise a ticket", "✏️ Update a ticket", "🎫 My tickets", "Help"]
        )
        return _ok(greeting, None, suggestions, {})

    # ── Help ──────────────────────────────────────────────────────────────────
    if intent == "help":
        if is_mgr:
            reply = ("**Manager / Agent features:**\n"
                     "• 📊 Live analytics dashboard\n"
                     "• ⚠️ SLA breaches & at-risk tickets\n"
                     "• 🎫 Team ticket queue (all / open / pending / resolved)\n"
                     "• 📋 Unassigned tickets\n"
                     "• 🔀 Assign a ticket to an agent\n"
                     "• ✅ Resolve a ticket\n"
                     "• 🔒 Close a ticket permanently\n"
                     "• 🔺 Escalate a ticket\n"
                     "• 📈 Weekly performance report\n"
                     "• 💻 Look up assets for any employee\n"
                     "• 👤 Add / onboard a new employee\n\n"
                     "**Also available for everyone:**\n"
                     "• 🆕 Raise tickets • ✏️ Update tickets\n"
                     "• Check ticket status • Add notes • Cancel • Search KB")
            suggestions = ["📊 Analytics", "⚠️ SLA breaches", "🎫 Team tickets", "📈 Weekly report"]
        else:
            reply = ("Here's what I can do for you:\n\n"
                     "• 🆕 **Raise a ticket** — fill a quick form to report an IT issue\n"
                     "• ✏️ **Update a ticket** — edit subject, description or priority\n"
                     "• 🎫 **My tickets** — see all your open requests\n"
                     "• 🔍 **Ticket status** — check a specific ticket by ID\n"
                     "• 📝 **Add a note** — update an existing ticket with a comment\n"
                     "• ❌ **Cancel a ticket** — cancel one you no longer need\n"
                     "• 📖 **Search knowledge base** — find self-help articles")
            suggestions = ["🆕 Raise a ticket", "✏️ Update a ticket", "🎫 My tickets", "🔍 Knowledge base"]
        return _ok(reply, None, suggestions, {})

    # ── Raise ticket → modal form ─────────────────────────────────────────────
    if intent == "raise_ticket":
        pre_subject  = msg if len(msg.split()) >= 4 else ""
        pre_category = extract_category(msg)
        pre_priority = extract_priority(msg)
        return _ok(
            "I'll open the **New Ticket** form for you. Fill in the details and hit Submit.",
            {"kind": "raise_ticket_form",
             "pre_subject":  pre_subject,
             "pre_category": pre_category,
             "pre_priority": pre_priority},
            [], {}
        )

    # ── Update ticket → modal form ────────────────────────────────────────────
    if intent == "update_ticket":
        tid = extract_ticket_id(msg)
        return _ok(
            "I'll open the **Update Ticket** form. Enter the ticket ID and the fields you'd like to change.",
            {"kind": "update_ticket_form", "pre_ticket_id": tid or ""},
            [], {}
        )

    # ── Add note → modal form ─────────────────────────────────────────────────
    if intent == "add_note":
        tid = extract_ticket_id(msg)
        return _ok(
            "I'll open the **Add Note** form. Enter the ticket number and your note.",
            {"kind": "add_note_form", "pre_ticket_id": tid or ""},
            [], {}
        )

    # ── Cancel ticket → modal form ────────────────────────────────────────────
    if intent == "cancel_ticket":
        tid = extract_ticket_id(msg)
        return _ok(
            "I'll open the **Cancel Ticket** form. Enter the ticket number to cancel it.",
            {"kind": "cancel_form", "pre_ticket_id": tid or ""},
            [], {}
        )

    # ── Ticket status ─────────────────────────────────────────────────────────
    if intent == "ticket_status":
        tid = extract_ticket_id(msg)
        if not tid:
            return _ok(
                "Which ticket would you like to check? Give me the ticket number (e.g. **#1234**).",
                None, [], {"flow": "ticket_status", "step": "waiting_id"}
            )
        return _do_get_ticket(tid, key)

    # ── My tickets ────────────────────────────────────────────────────────────
    if intent == "my_tickets":
        try:
            d  = mw.list_tickets(email, key)
            ts = d.get("tickets", [])
            if not ts:
                return _ok(
                    "You don't have any tickets yet. Would you like to raise one?",
                    None, ["🆕 Raise a ticket"], {}
                )
            return _ok(
                f"Here are your **{len(ts)} ticket{'s' if len(ts) != 1 else ''}**:",
                {"kind": "ticket_list", "tickets": ts[:15]},
                ["🆕 Raise new ticket", "✏️ Update a ticket", "🔍 Knowledge base"], {}
            )
        except ValueError as e:
            return _err(str(e))

    # ── Search KB ─────────────────────────────────────────────────────────────
    if intent == "search_kb":
        query = re.sub(
            r"^(how (do|to|can)|search|find|what is|steps to|guide|article|kb)\s+",
            "", msg, flags=re.I
        ).strip()
        if not query or len(query) < 3:
            return _ok(
                "What would you like me to search the knowledge base for?",
                None, [], {"flow": "search_kb", "step": "waiting_query"}
            )
        return _do_search_kb(query, key)

    # ══ Manager-only intents ══════════════════════════════════════════════════
    if not is_mgr:
        return _ok(
            "That feature is only available to IT Agents and Managers. "
            "Would you like to raise a ticket or check your existing ones?",
            None, ["🆕 Raise a ticket", "🎫 My tickets"], {}
        )

    if intent == "team_tickets":
        status = None
        m2 = msg.lower()
        if "open"      in m2: status = "open"
        elif "pending"  in m2: status = "pending"
        elif "resolved" in m2: status = "resolved"
        try:
            d  = mw.get_team_tickets(key, email, status)
            ts = d.get("tickets", [])
            label = f"{status.title()} " if status else ""
            if not ts:
                return _ok(f"No {label}tickets in the queue right now. 🎉",
                           None, ["📊 Analytics", "⚠️ SLA breaches"], {})
            return _ok(
                f"**{len(ts)} {label}team ticket{'s' if len(ts) != 1 else ''}** in the queue:",
                {"kind": "team_tickets", "tickets": ts[:15], "count": len(ts)},
                ["⚠️ SLA breaches", "📋 Unassigned tickets", "📊 Analytics"], {}
            )
        except ValueError as e:
            return _err(str(e))

    if intent == "analytics":
        try:
            d = mw.get_analytics(key, email)
            a = d.get("analytics", {})
            total = a.get("total_tickets", 0)
            return _ok(
                f"Here's the **live dashboard** — {total} total ticket{'s' if total != 1 else ''} in the system:",
                {"kind": "analytics", "analytics": a},
                ["⚠️ SLA breaches", "📋 Unassigned tickets", "📈 Weekly report"], {}
            )
        except ValueError as e:
            return _err(str(e))

    if intent == "sla_breaches":
        try:
            d  = mw.get_sla_breaches(key, email)
            bc = d.get("breach_count",  0)
            rc = d.get("at_risk_count", 0)
            if bc == 0 and rc == 0:
                return _ok("✅ All SLAs are on track — no breaches or at-risk tickets!",
                           None, ["📊 Analytics", "📋 Unassigned tickets"], {})
            summary = (f"⚠️ **{bc} breach{'es' if bc != 1 else ''}** and "
                       f"**{rc} at-risk** ticket{'s' if rc != 1 else ''}.")
            return _ok(
                summary,
                {"kind": "sla_breaches",
                 "breach_count":  bc,
                 "at_risk_count": rc,
                 "breached":      d.get("breached_labels", [])[:8],
                 "at_risk":       d.get("at_risk_labels",  [])[:8]},
                ["📋 Unassigned tickets", "📊 Analytics"], {}
            )
        except ValueError as e:
            return _err(str(e))

    if intent == "unassigned":
        try:
            d  = mw.get_unassigned(key, email)
            ts = d.get("tickets", [])
            if not ts:
                return _ok("✅ All tickets are assigned — no orphaned tickets right now.",
                           None, ["📊 Analytics", "⚠️ SLA breaches"], {})
            return _ok(
                f"**{len(ts)} unassigned ticket{'s' if len(ts) != 1 else ''}** need an agent:",
                {"kind": "unassigned", "tickets": ts[:10], "count": len(ts)},
                ["Assign a ticket", "⚠️ SLA breaches", "📊 Analytics"], {}
            )
        except ValueError as e:
            return _err(str(e))

    # ── Agent action intents → modal forms ────────────────────────────────────
    if intent == "assign_ticket":
        tid = extract_ticket_id(msg)
        return _ok(
            "I'll open the **Assign Ticket** form. Enter the ticket ID and the agent's email.",
            {"kind": "assign_form", "pre_ticket_id": tid or ""},
            [], {}
        )

    if intent == "resolve_ticket":
        tid = extract_ticket_id(msg)
        return _ok(
            "I'll open the **Resolve Ticket** form. Enter the ticket ID and a resolution note.",
            {"kind": "resolve_form", "pre_ticket_id": tid or ""},
            [], {}
        )

    if intent == "close_ticket":
        tid = extract_ticket_id(msg)
        return _ok(
            "I'll open the **Close Ticket** form. Enter the ticket ID and a closing note.",
            {"kind": "close_form", "pre_ticket_id": tid or ""},
            [], {}
        )

    if intent == "escalate_ticket":
        tid = extract_ticket_id(msg)
        return _ok(
            "I'll open the **Escalate Ticket** form. Enter the ticket ID and the reason.",
            {"kind": "escalate_form", "pre_ticket_id": tid or ""},
            [], {}
        )

    if intent == "weekly_report":
        try:
            d = mw.get_weekly_report(key, email)
            return _ok(
                "Here's the **weekly report**:",
                {"kind": "weekly_report", "data": d},
                ["📊 Analytics", "⚠️ SLA breaches"], {}
            )
        except ValueError as e:
            return _err(str(e))

    if intent == "assets":
        asset_email = extract_email(msg)
        return _ok(
            "I'll open the **Look Up Assets** form. Enter the employee's email to find their devices.",
            {"kind": "assets_form", "pre_email": asset_email or ""},
            [], {}
        )

    if intent == "add_employee":
        return _ok(
            "I'll open the **Add Employee** form. Fill in the new hire's details.",
            {"kind": "add_employee_form"},
            [], {}
        )

    suggestions = (
        ["📊 Analytics", "⚠️ SLA breaches", "🎫 Team tickets", "Help"] if is_mgr
        else ["🆕 Raise a ticket", "✏️ Update a ticket", "🎫 My tickets", "Help"]
    )
    return _ok(
        "I'm not sure I understood that. Here are some things I can help with — "
        "or type **help** to see all options.",
        None, suggestions, {}
    )


# ─────────────────────────────────────────────────────────────────────────────
# Minimal remaining multi-turn flows (read-only lookups only)
# ─────────────────────────────────────────────────────────────────────────────
def _flow_ticket_status(msg, state, session):
    if state.get("step") == "waiting_id":
        tid = extract_ticket_id(msg) or msg.strip().lstrip("#")
        if not str(tid).isdigit():
            return _ok("Please give me a valid ticket number (e.g. **1234**).", None, [], state)
        return _do_get_ticket(tid, session["api_key"])
    return _ok("Something went wrong. Let's start over.", None, [], {})


def _flow_search_kb(msg, state, session):
    if state.get("step") == "waiting_query":
        if len(msg) < 3:
            return _ok("Could you be a bit more specific?", None, [], state)
        return _do_search_kb(msg, session["api_key"])
    return _ok("Something went wrong. Let's start over.", None, [], {})


# ─────────────────────────────────────────────────────────────────────────────
# Single-step helpers
# ─────────────────────────────────────────────────────────────────────────────
def _do_get_ticket(tid, key):
    try:
        d = mw.get_ticket(tid, key)
        t = d.get("ticket") or d
        return _ok(
            f"Here are the details for ticket **#{t.get('id', '?')}**:",
            {"kind": "ticket_detail", "ticket": t},
            [f"✏️ Update #{t.get('id', '?')}", f"Add note to #{t.get('id', '?')}", "🎫 My tickets"],
            {}
        )
    except ValueError as e:
        return _err(str(e))


def _do_search_kb(query, key):
    try:
        d = mw.search_kb(query, key)
        if d.get("result_count", 0) == 0:
            return _ok(
                f"No articles found for **\"{query}\"**. Would you like to raise a ticket?",
                None, ["🆕 Raise a ticket"], {}
            )
        return _ok(
            f"Found **{d['result_count']} article{'s' if d['result_count'] != 1 else ''}** for \"{query}\":",
            {"kind": "kb_results", "result_count": d["result_count"],
             "summary": d.get("summary", ""), "articles": d.get("articles", [])[:4]},
            ["🆕 Raise a ticket if this didn't help"], {}
        )
    except ValueError as e:
        return _err(str(e))


def _ok(reply, card, suggestions, state):
    return {"reply": reply, "card": card, "suggestions": suggestions, "state": state}

def _err(msg, state=None):
    return {"reply": f"⚠️ {msg}\n\nPlease try again or type **help** for options.",
            "card": None, "suggestions": ["Try again", "Help"], "state": state or {}}
