import os
from datetime import date

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for

from emailer.lib import (
    CAMPAIGNS,
    DEFAULT_CAMPAIGN,
    get_campaign_status,
    parse_message,
    parse_upload,
    process_pending,
    read_rows,
    write_rows,
)

app = Flask(__name__)
app.secret_key = os.urandom(24)


def require_campaign(campaign):
    if campaign not in CAMPAIGNS:
        abort(404)
    return CAMPAIGNS[campaign]


@app.route("/")
def index():
    return redirect(url_for("campaign_index", campaign=DEFAULT_CAMPAIGN))


@app.route("/c/<campaign>")
def campaign_index(campaign):
    cfg = require_campaign(campaign)
    rows = read_rows(campaign=campaign)
    indexed = list(enumerate(rows))
    pending_rows = [(i, row) for i, row in indexed if row["Status"].strip().lower() != "sent"]
    sent_rows = [(i, row) for i, row in indexed if row["Status"].strip().lower() == "sent"]
    sender_status = get_campaign_status(campaign)
    return render_template(
        "index.html",
        campaigns=list(CAMPAIGNS.values()),
        active_campaign=cfg,
        sender_status=sender_status,
        rows=indexed,
        pending_rows=pending_rows,
        sent_rows=sent_rows,
    )


@app.route("/c/<campaign>/upload", methods=["POST"])
def upload(campaign):
    require_campaign(campaign)
    file = request.files.get("csv_file")
    if not file or not file.filename:
        return jsonify({"ok": False, "message": "No file selected."}), 400

    try:
        text = file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return jsonify({"ok": False, "message": "Couldn't read that file as text. Please upload a CSV."}), 400

    new_leads, skipped = parse_upload(text)

    rows = read_rows(campaign=campaign)
    rows.extend(new_leads)
    write_rows(rows, campaign=campaign)

    msg = f"Added {len(new_leads)} lead(s)."
    if skipped:
        msg += f" Skipped {skipped} row(s) missing an org name or email."
    return jsonify({"ok": bool(new_leads), "added": len(new_leads), "skipped": skipped, "message": msg})


@app.route("/c/<campaign>/add", methods=["POST"])
def add(campaign):
    require_campaign(campaign)
    rows = read_rows(campaign=campaign)
    rows.append(
        {
            "Date Added": date.today().isoformat(),
            "Org Name": request.form.get("org_name", "").strip(),
            "Email Address": request.form.get("email", "").strip(),
            "Draft First Message": request.form.get("message", "").strip(),
            "Status": "",
            "Sent At": "",
        }
    )
    write_rows(rows, campaign=campaign)
    return redirect(url_for("campaign_index", campaign=campaign))


@app.route("/c/<campaign>/edit/<int:row_id>", methods=["POST"])
def edit(campaign, row_id):
    require_campaign(campaign)
    rows = read_rows(campaign=campaign)
    if 0 <= row_id < len(rows):
        rows[row_id]["Org Name"] = request.form.get("org_name", "").strip()
        rows[row_id]["Email Address"] = request.form.get("email", "").strip()
        rows[row_id]["Draft First Message"] = request.form.get("message", "").strip()
    write_rows(rows, campaign=campaign)
    return redirect(url_for("campaign_index", campaign=campaign))


@app.route("/c/<campaign>/delete/<int:row_id>", methods=["POST"])
def delete(campaign, row_id):
    require_campaign(campaign)
    rows = read_rows(campaign=campaign)
    if 0 <= row_id < len(rows):
        rows.pop(row_id)
    write_rows(rows, campaign=campaign)
    return redirect(url_for("campaign_index", campaign=campaign))


@app.route("/c/<campaign>/reset/<int:row_id>", methods=["POST"])
def reset_status(campaign, row_id):
    """Clear Status/Sent At so a row gets resent."""
    require_campaign(campaign)
    rows = read_rows(campaign=campaign)
    if 0 <= row_id < len(rows):
        rows[row_id]["Status"] = ""
        rows[row_id]["Sent At"] = ""
    write_rows(rows, campaign=campaign)
    return redirect(url_for("campaign_index", campaign=campaign))


@app.route("/c/<campaign>/preview/<int:row_id>")
def preview(campaign, row_id):
    cfg = require_campaign(campaign)
    rows = read_rows(campaign=campaign)
    if not (0 <= row_id < len(rows)):
        return redirect(url_for("campaign_index", campaign=campaign))
    subject, body = parse_message(rows[row_id]["Draft First Message"], campaign=campaign)
    sender_status = get_campaign_status(campaign)
    return render_template(
        "preview.html",
        campaigns=list(CAMPAIGNS.values()),
        active_campaign=cfg,
        sender_status=sender_status,
        row=rows[row_id],
        subject=subject,
        body=body,
    )


@app.route("/c/<campaign>/run", methods=["POST"])
def run(campaign):
    cfg = require_campaign(campaign)
    dry_run = request.form.get("mode") == "dry_run"
    if not dry_run:
        status = get_campaign_status(campaign)
        if not status["configured"]:
            return (
                jsonify(
                    {
                        "ok": False,
                        "dry_run": False,
                        "error": f"{cfg['label']} email is not configured. Add {', '.join(status['missing'])} to .env.",
                    }
                ),
                400,
            )
    results = process_pending(dry_run=dry_run, campaign=campaign)
    return jsonify({"ok": True, "dry_run": dry_run, "results": results})


if __name__ == "__main__":
    app.run(debug=True, port=5050)
