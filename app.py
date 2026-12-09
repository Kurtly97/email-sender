import os
from datetime import date

from flask import Flask, jsonify, redirect, render_template, request, url_for

from emailer.lib import parse_message, parse_upload, process_pending, read_rows, write_rows

app = Flask(__name__)
app.secret_key = os.urandom(24)


@app.route("/")
def index():
    rows = read_rows()
    indexed = list(enumerate(rows))
    pending_rows = [(i, row) for i, row in indexed if row["Status"].strip().lower() != "sent"]
    sent_rows = [(i, row) for i, row in indexed if row["Status"].strip().lower() == "sent"]
    return render_template("index.html", rows=indexed, pending_rows=pending_rows, sent_rows=sent_rows)


@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("csv_file")
    if not file or not file.filename:
        return jsonify({"ok": False, "message": "No file selected."}), 400

    try:
        text = file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return jsonify({"ok": False, "message": "Couldn't read that file as text. Please upload a CSV."}), 400

    new_leads, skipped = parse_upload(text)

    rows = read_rows()
    rows.extend(new_leads)
    write_rows(rows)

    msg = f"Added {len(new_leads)} lead(s)."
    if skipped:
        msg += f" Skipped {skipped} row(s) missing an org name or email."
    return jsonify({"ok": bool(new_leads), "added": len(new_leads), "skipped": skipped, "message": msg})


@app.route("/add", methods=["POST"])
def add():
    rows = read_rows()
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
    write_rows(rows)
    return redirect(url_for("index"))


@app.route("/edit/<int:row_id>", methods=["POST"])
def edit(row_id):
    rows = read_rows()
    if 0 <= row_id < len(rows):
        rows[row_id]["Org Name"] = request.form.get("org_name", "").strip()
        rows[row_id]["Email Address"] = request.form.get("email", "").strip()
        rows[row_id]["Draft First Message"] = request.form.get("message", "").strip()
    write_rows(rows)
    return redirect(url_for("index"))


@app.route("/delete/<int:row_id>", methods=["POST"])
def delete(row_id):
    rows = read_rows()
    if 0 <= row_id < len(rows):
        rows.pop(row_id)
    write_rows(rows)
    return redirect(url_for("index"))


@app.route("/reset/<int:row_id>", methods=["POST"])
def reset_status(row_id):
    """Clear Status/Sent At so a row gets resent."""
    rows = read_rows()
    if 0 <= row_id < len(rows):
        rows[row_id]["Status"] = ""
        rows[row_id]["Sent At"] = ""
    write_rows(rows)
    return redirect(url_for("index"))


@app.route("/preview/<int:row_id>")
def preview(row_id):
    rows = read_rows()
    if not (0 <= row_id < len(rows)):
        return redirect(url_for("index"))
    subject, body = parse_message(rows[row_id]["Draft First Message"])
    return render_template("preview.html", row=rows[row_id], subject=subject, body=body)


@app.route("/run", methods=["POST"])
def run():
    dry_run = request.form.get("mode") == "dry_run"
    results = process_pending(dry_run=dry_run)
    return jsonify({"dry_run": dry_run, "results": results})


if __name__ == "__main__":
    app.run(debug=True, port=5050)
