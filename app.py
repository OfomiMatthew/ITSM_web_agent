import os
from flask import Flask, render_template, request, jsonify, session
from flask_cors import CORS
from dotenv import load_dotenv
import middleware as mw
import conversation as conv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")
CORS(app)


# ── Helpers ───────────────────────────────────────────────────────────────────
def _auth():
    """Return (email, key) from session or raise ValueError."""
    if "email" not in session:
        return None, None
    return session["email"], session["api_key"]


def _require_agent():
    return session.get("is_manager") or session.get("is_agent")


# ── Pages ─────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


# ── Auth ──────────────────────────────────────────────────────────────────────
@app.route("/api/login", methods=["POST"])
def login():
    body    = request.get_json()
    email   = (body.get("email")   or "").strip()
    api_key = (body.get("api_key") or "").strip()

    if not email or not api_key:
        return jsonify({"success": False, "message": "Email and API key are required."}), 400

    try:
        data = mw.get_user_role(email, api_key)
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 401
    except Exception as e:
        return jsonify({"success": False, "message": f"Could not connect: {e}"}), 500

    if not data.get("success"):
        return jsonify({"success": False, "message": data.get("message", "Login failed.")}), 401

    session.clear()
    session["email"]        = email
    session["api_key"]      = api_key
    session["display_name"] = data.get("display_name") or email
    session["role"]         = data.get("role", "requester")
    session["is_manager"]   = bool(data.get("is_manager"))
    session["is_agent"]     = bool(data.get("is_agent"))
    session["conv_state"]   = {}

    return jsonify({
        "success":      True,
        "display_name": session["display_name"],
        "role":         session["role"],
        "is_manager":   session["is_manager"],
        "is_agent":     session["is_agent"],
    })


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})


@app.route("/api/me")
def me():
    if "email" not in session:
        return jsonify({"authenticated": False}), 401
    return jsonify({
        "authenticated": True,
        "display_name":  session.get("display_name"),
        "email":         session.get("email"),
        "role":          session.get("role"),
        "is_manager":    session.get("is_manager"),
        "is_agent":      session.get("is_agent"),
    })


# ── Chat ──────────────────────────────────────────────────────────────────────
@app.route("/api/chat", methods=["POST"])
def chat():
    if "email" not in session:
        return jsonify({"error": "Not authenticated"}), 401

    body    = request.get_json()
    message = (body.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Empty message"}), 400

    state = session.get("conv_state", {})
    try:
        result = conv.handle(message, state, dict(session))
    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({"reply": f"Sorry, something went wrong: {str(e)}", "card": None, "suggestions": []}), 200

    session["conv_state"] = result.get("state", {})
    return jsonify({
        "reply":       result["reply"],
        "card":        result.get("card"),
        "suggestions": result.get("suggestions", []),
    })


@app.route("/api/clear", methods=["POST"])
def clear():
    session["conv_state"] = {}
    return jsonify({"success": True})


# ── Raise Ticket ──────────────────────────────────────────────────────────────
@app.route("/api/raise-ticket", methods=["POST"])
def raise_ticket():
    email, key = _auth()
    if not email:
        return jsonify({"success": False, "message": "Not authenticated"}), 401

    body        = request.get_json()
    subject     = (body.get("subject")     or "").strip()
    description = (body.get("description") or "").strip()
    priority    = int(body.get("priority") or 2)
    category    = (body.get("category")    or "Other").strip()

    if not subject:     return jsonify({"success": False, "message": "Subject is required."}), 400
    if not description: return jsonify({"success": False, "message": "Description is required."}), 400

    try:
        r = mw.create_ticket(email=email, subject=subject, description=description,
                             priority=priority, category=category, key=key)
        tid = r.get("ticket_id") or r.get("id") or "?"
        return jsonify({"success": True, "ticket_id": tid,
                        "subject": subject, "category": category, "priority": priority,
                        "message": f"Ticket #{tid} raised successfully."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Update Ticket ─────────────────────────────────────────────────────────────
@app.route("/api/update-ticket", methods=["POST"])
def update_ticket():
    email, key = _auth()
    if not email:
        return jsonify({"success": False, "message": "Not authenticated"}), 401

    body        = request.get_json()
    tid         = (body.get("ticket_id") or "").strip()
    subject     = (body.get("subject")     or "").strip() or None
    description = (body.get("description") or "").strip() or None
    priority    = body.get("priority")
    if priority:
        try:    priority = int(priority)
        except: priority = None

    if not tid: return jsonify({"success": False, "message": "Ticket ID is required."}), 400
    if not any([subject, description, priority]):
        return jsonify({"success": False, "message": "Provide at least one field to update."}), 400

    try:
        mw.update_ticket(tid, key, email, subject=subject, description=description, priority=priority)
        return jsonify({"success": True, "ticket_id": tid,
                        "message": f"Ticket #{tid} updated successfully."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Add Note ──────────────────────────────────────────────────────────────────
@app.route("/api/add-note", methods=["POST"])
def add_note():
    email, key = _auth()
    if not email:
        return jsonify({"success": False, "message": "Not authenticated"}), 401

    body    = request.get_json()
    tid     = (body.get("ticket_id") or "").strip()
    note    = (body.get("note")      or "").strip()
    private = bool(body.get("private", False))

    if not tid:  return jsonify({"success": False, "message": "Ticket ID is required."}), 400
    if not note: return jsonify({"success": False, "message": "Note text is required."}), 400

    try:
        mw.add_note(tid, note, private, key, email,
                    author_name=session.get("display_name", ""))
        return jsonify({"success": True, "ticket_id": tid,
                        "message": f"Note added to ticket #{tid}."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Cancel Ticket ─────────────────────────────────────────────────────────────
@app.route("/api/cancel-ticket", methods=["POST"])
def cancel_ticket():
    email, key = _auth()
    if not email:
        return jsonify({"success": False, "message": "Not authenticated"}), 401

    body = request.get_json()
    tid  = (body.get("ticket_id") or "").strip()
    if not tid:
        return jsonify({"success": False, "message": "Ticket ID is required."}), 400

    try:
        mw.cancel_ticket(tid, key, email)
        return jsonify({"success": True, "ticket_id": tid,
                        "message": f"Ticket #{tid} cancelled."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Assign Ticket ─────────────────────────────────────────────────────────────
@app.route("/api/assign-ticket", methods=["POST"])
def assign_ticket():
    email, key = _auth()
    if not email or not _require_agent():
        return jsonify({"success": False, "message": "Agent or Manager access required."}), 403

    body        = request.get_json()
    tid         = (body.get("ticket_id")   or "").strip()
    agent_email = (body.get("agent_email") or "").strip()

    if not tid:         return jsonify({"success": False, "message": "Ticket ID is required."}), 400
    if not agent_email: return jsonify({"success": False, "message": "Agent email is required."}), 400

    try:
        mw.assign_ticket(tid, agent_email, key, email)
        return jsonify({"success": True, "ticket_id": tid, "agent_email": agent_email,
                        "message": f"Ticket #{tid} assigned to {agent_email}."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Resolve Ticket ────────────────────────────────────────────────────────────
@app.route("/api/resolve-ticket", methods=["POST"])
def resolve_ticket():
    email, key = _auth()
    if not email or not _require_agent():
        return jsonify({"success": False, "message": "Agent or Manager access required."}), 403

    body = request.get_json()
    tid  = (body.get("ticket_id")       or "").strip()
    note = (body.get("resolution_note") or "").strip()

    if not tid:  return jsonify({"success": False, "message": "Ticket ID is required."}), 400
    if not note: return jsonify({"success": False, "message": "Resolution note is required."}), 400

    try:
        mw.resolve_ticket(tid, note, key, email)
        return jsonify({"success": True, "ticket_id": tid,
                        "message": f"Ticket #{tid} resolved."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Close Ticket ──────────────────────────────────────────────────────────────
@app.route("/api/close-ticket", methods=["POST"])
def close_ticket():
    email, key = _auth()
    if not email or not _require_agent():
        return jsonify({"success": False, "message": "Agent or Manager access required."}), 403

    body = request.get_json()
    tid  = (body.get("ticket_id")   or "").strip()
    note = (body.get("closing_note") or "").strip()

    if not tid:  return jsonify({"success": False, "message": "Ticket ID is required."}), 400
    if not note: return jsonify({"success": False, "message": "Closing note is required."}), 400

    try:
        mw.close_ticket(tid, note, key, email)
        return jsonify({"success": True, "ticket_id": tid,
                        "message": f"Ticket #{tid} permanently closed."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Escalate Ticket ───────────────────────────────────────────────────────────
@app.route("/api/escalate-ticket", methods=["POST"])
def escalate_ticket():
    email, key = _auth()
    if not email or not _require_agent():
        return jsonify({"success": False, "message": "Agent or Manager access required."}), 403

    body   = request.get_json()
    tid    = (body.get("ticket_id") or "").strip()
    reason = (body.get("reason")    or "").strip()

    if not tid:    return jsonify({"success": False, "message": "Ticket ID is required."}), 400
    if not reason: return jsonify({"success": False, "message": "Escalation reason is required."}), 400

    try:
        mw.escalate_ticket(tid, reason, key, email)
        return jsonify({"success": True, "ticket_id": tid,
                        "message": f"Ticket #{tid} escalated."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Add Employee ──────────────────────────────────────────────────────────────
@app.route("/api/add-employee", methods=["POST"])
def add_employee():
    email, key = _auth()
    if not email or not _require_agent():
        return jsonify({"success": False, "message": "Agent or Manager access required."}), 403

    body      = request.get_json()
    name      = (body.get("name")      or "").strip()
    new_email = (body.get("email")     or "").strip()
    job_title = (body.get("job_title") or "").strip()
    department = (body.get("department") or "").strip()

    if not name:      return jsonify({"success": False, "message": "Name is required."}), 400
    if not new_email: return jsonify({"success": False, "message": "Email is required."}), 400

    try:
        mw.create_requester(name, new_email, job_title, department, key, email)
        return jsonify({"success": True, "name": name, "email": new_email,
                        "message": f"{name} added to Freshservice."})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


# ── Look up Assets ────────────────────────────────────────────────────────────
@app.route("/api/get-assets", methods=["POST"])
def get_assets():
    email, key = _auth()
    if not email or not _require_agent():
        return jsonify({"success": False, "message": "Agent or Manager access required."}), 403

    body        = request.get_json()
    asset_email = (body.get("asset_email") or "").strip()
    if not asset_email:
        return jsonify({"success": False, "message": "Employee email is required."}), 400

    try:
        d      = mw.get_assets(asset_email, key, email)
        assets = d.get("assets", [])
        return jsonify({"success": True, "assets": assets, "email": asset_email,
                        "count": len(assets)})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "message": f"Unexpected error: {e}"}), 500


if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(debug=debug, port=5000)
