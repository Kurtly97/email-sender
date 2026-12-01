import csv
import io
import smtplib
import ssl
import time
from datetime import date, datetime
from email.mime.text import MIMEText
from pathlib import Path

ROOT = Path(__file__).parent.parent
CSV_PATH = ROOT / "leads.csv"
ENV_PATH = ROOT / ".env"

COLUMNS = ["Date Added", "Org Name", "Email Address", "Draft First Message", "Status", "Sent At"]


def load_env():
    env = {}
    if ENV_PATH.exists():
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
    return env


def parse_message(raw):
    lines = raw.replace("\r\n", "\n").split("\n")
    if lines and lines[0].strip().lower().startswith("subject:"):
        subject = lines[0].split(":", 1)[1].strip()
        rest = lines[1:]
    else:
        subject = "Message from IOL Inc."
        rest = lines
    while rest and rest[0].strip() == "":
        rest.pop(0)
    return subject, "\n".join(rest)


def send_email(env, to_addr, subject, body, dry_run=False):
    from_addr = env.get("SMTP_USERNAME", "")
    if dry_run:
        return True, None

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(env["SMTP_SERVER"], int(env["SMTP_PORT"]), context=context) as server:
            server.login(from_addr, env["SMTP_PASSWORD"])
            server.sendmail(from_addr, [to_addr], msg.as_string())
        return True, None
    except Exception as e:
        return False, str(e)


def read_rows():
    if not CSV_PATH.exists():
        return []

    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        raw_rows = list(csv.reader(f))

    if not raw_rows:
        return []

    header = raw_rows[0]
    idx = {name.strip(): i for i, name in enumerate(header) if name.strip()}

    rows = []
    for raw in raw_rows[1:]:
        if not any(cell.strip() for cell in raw):
            continue

        def get(col):
            i = idx.get(col)
            return raw[i].strip() if i is not None and i < len(raw) else ""

        rows.append({col: get(col) for col in COLUMNS})
    return rows


def write_rows(rows):
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in COLUMNS})


def parse_upload(file_text):
    """Parse an uploaded CSV's text into lead dicts. Recognizes 'Org Name', 'Email Address',
    and 'Draft First Message' columns (case-insensitive); other known columns are optional.
    Returns (leads, skipped_count) where skipped rows are missing an org name or email.
    """
    raw_rows = list(csv.reader(io.StringIO(file_text)))
    if not raw_rows:
        return [], 0

    header = raw_rows[0]
    idx = {name.strip().lower(): i for i, name in enumerate(header) if name.strip()}

    def col_index(*names):
        for name in names:
            if name in idx:
                return idx[name]
        return None

    org_i = col_index("org name", "organization", "organization name", "name")
    email_i = col_index("email address", "email")
    msg_i = col_index("draft first message", "message", "draft message")
    date_i = col_index("date added", "date")

    def get(raw, i):
        return raw[i].strip() if i is not None and i < len(raw) else ""

    leads, skipped = [], 0
    for raw in raw_rows[1:]:
        if not any(cell.strip() for cell in raw):
            continue
        org, email_addr = get(raw, org_i), get(raw, email_i)
        if not org or not email_addr:
            skipped += 1
            continue
        leads.append(
            {
                "Date Added": get(raw, date_i) or date.today().isoformat(),
                "Org Name": org,
                "Email Address": email_addr,
                "Draft First Message": get(raw, msg_i),
                "Status": "",
                "Sent At": "",
            }
        )
    return leads, skipped


def build_summary(results):
    sent = sum(1 for r in results if r["outcome"] == "sent")
    failed = sum(1 for r in results if r["outcome"] == "failed")
    skipped = sum(1 for r in results if r["outcome"] == "skipped")
    limited = sum(1 for r in results if r["outcome"] == "limited")

    lines = [f"Sent: {sent}", f"Failed: {failed}", f"Skipped (already sent): {skipped}"]
    if limited:
        lines.append(f"Held back (rate limit): {limited}")
    lines.append("")
    lines.append("Breakdown (this run only):")
    for r in results:
        if r["outcome"] == "skipped":
            continue  # already sent in a previous run, not part of this run's activity
        line = f"- {r['Org Name']} <{r['Email Address']}> — {r['outcome']}"
        if r.get("error"):
            line += f" ({r['error']})"
        lines.append(line)

    subject = f"Email Sender summary — {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    return subject, "\n".join(lines)


def send_summary(env, results):
    """Email the full run breakdown to every address in SUMMARY_RECIPIENTS."""
    subject, body = build_summary(results)
    recipients_raw = env.get("SUMMARY_RECIPIENTS", "")
    recipients = [r.strip() for r in recipients_raw.split(",") if r.strip()]
    for to_addr in recipients:
        send_email(env, to_addr, subject, body, dry_run=False)


def process_pending(dry_run):
    """Send (or preview) every row that isn't already marked sent. Returns a results list.

    Writes the CSV after each send (not just at the end), so a crash or interruption
    partway through a batch never loses track of what already went out.

    Throttled by two optional .env settings:
      MAX_SENDS_PER_RUN - stop after this many sends in one run (0 or unset = no limit)
      SEND_DELAY_SECONDS - pause this long between real sends (default 1 second)
    """
    env = load_env()
    max_per_run = int(env.get("MAX_SENDS_PER_RUN") or 0)
    delay = float(env.get("SEND_DELAY_SECONDS") or 1)

    rows = read_rows()
    results = []
    sent_count = 0

    for row in rows:
        org, email_addr = row["Org Name"], row["Email Address"]
        if not org or not email_addr:
            continue
        if row["Status"].strip().lower() == "sent":
            results.append({**row, "outcome": "skipped", "error": None})
            continue

        if max_per_run and sent_count >= max_per_run:
            results.append({**row, "outcome": "limited", "error": None})
            continue

        subject, body = parse_message(row["Draft First Message"])
        ok, error = send_email(env, email_addr, subject, body, dry_run)

        if ok:
            if not dry_run:
                row["Status"] = "sent"
                row["Sent At"] = datetime.now().isoformat(timespec="seconds")
            results.append({**row, "outcome": "sent" if not dry_run else "preview", "subject": subject, "body": body, "error": None})
        else:
            row["Status"] = "failed"
            results.append({**row, "outcome": "failed", "error": error})

        sent_count += 1

        if not dry_run:
            write_rows(rows)
            if delay > 0:
                time.sleep(delay)

    if not dry_run and any(r["outcome"] in ("sent", "failed", "limited") for r in results):
        send_summary(env, results)

    return results
