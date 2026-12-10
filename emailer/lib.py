import csv
import io
import smtplib
import ssl
import time
from datetime import date, datetime
from email.mime.text import MIMEText
from pathlib import Path

ROOT = Path(__file__).parent.parent
ENV_PATH = ROOT / ".env"

DEFAULT_CAMPAIGN = "iol"
CAMPAIGNS = {
    "iol": {
        "slug": "iol",
        "label": "IOL",
        "csv_path": ROOT / "leads.csv",
        "default_subject": "Message from IOL Inc.",
        "env_prefix": "IOL_",
        "fallback_unprefixed_auth": True,
    },
    "pinetime": {
        "slug": "pinetime",
        "label": "Pinetime",
        "csv_path": ROOT / "leads_pinetime.csv",
        "default_subject": "Message from Pinetime",
        "env_prefix": "PINETIME_",
        "fallback_unprefixed_auth": False,
    },
}
CSV_PATH = CAMPAIGNS[DEFAULT_CAMPAIGN]["csv_path"]

COLUMNS = ["Date Added", "Org Name", "Email Address", "Draft First Message", "Status", "Sent At"]


def get_campaign(campaign=DEFAULT_CAMPAIGN):
    if campaign not in CAMPAIGNS:
        raise ValueError(f"Unknown campaign: {campaign}")
    return CAMPAIGNS[campaign]


def get_campaign_env(campaign=DEFAULT_CAMPAIGN, raw_env=None):
    cfg = get_campaign(campaign)
    raw = load_env() if raw_env is None else raw_env
    prefix = cfg["env_prefix"]
    allow_fallback = cfg["fallback_unprefixed_auth"]

    def pick(key, fallback=True):
        prefixed = raw.get(f"{prefix}{key}", "").strip()
        if prefixed:
            return prefixed
        if fallback:
            return raw.get(key, "").strip()
        return ""

    return {
        "SMTP_SERVER": pick("SMTP_SERVER", fallback=True),
        "SMTP_PORT": pick("SMTP_PORT", fallback=True),
        "SEND_DELAY_SECONDS": pick("SEND_DELAY_SECONDS", fallback=True),
        "SMTP_USERNAME": pick("SMTP_USERNAME", fallback=allow_fallback),
        "SMTP_PASSWORD": pick("SMTP_PASSWORD", fallback=allow_fallback),
        "SUMMARY_RECIPIENTS": pick("SUMMARY_RECIPIENTS", fallback=allow_fallback),
    }


def get_campaign_status(campaign=DEFAULT_CAMPAIGN, raw_env=None):
    cfg = get_campaign(campaign)
    env = get_campaign_env(campaign, raw_env)
    prefix = cfg["env_prefix"]
    allow_fallback = cfg["fallback_unprefixed_auth"]

    missing = []
    for key in ("SMTP_SERVER", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD"):
        if not env.get(key):
            if key in ("SMTP_USERNAME", "SMTP_PASSWORD") and not allow_fallback:
                missing.append(f"{prefix}{key}")
            else:
                missing.append(key)

    return {
        "configured": len(missing) == 0,
        "from_email": env["SMTP_USERNAME"],
        "missing": missing,
        "env": env,
    }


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


def parse_message(raw, campaign=DEFAULT_CAMPAIGN):
    cfg = get_campaign(campaign)
    lines = raw.replace("\r\n", "\n").split("\n")
    if lines and lines[0].strip().lower().startswith("subject:"):
        subject = lines[0].split(":", 1)[1].strip()
        rest = lines[1:]
    else:
        subject = cfg["default_subject"]
        rest = lines
    while rest and rest[0].strip() == "":
        rest.pop(0)
    return subject, "\n".join(rest)


def send_email(env, to_addr, subject, body, dry_run=False):
    if dry_run:
        return True, None

    if not all(env.get(k) for k in ("SMTP_SERVER", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD")):
        return False, "Missing SMTP configuration for this campaign."

    from_addr = env["SMTP_USERNAME"]
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr

    try:
        port = int(env["SMTP_PORT"])
        context = ssl.create_default_context()
        if port == 587:
            with smtplib.SMTP(env["SMTP_SERVER"], port) as server:
                server.starttls(context=context)
                server.login(from_addr, env["SMTP_PASSWORD"])
                server.sendmail(from_addr, [to_addr], msg.as_string())
        else:
            with smtplib.SMTP_SSL(env["SMTP_SERVER"], port, context=context) as server:
                server.login(from_addr, env["SMTP_PASSWORD"])
                server.sendmail(from_addr, [to_addr], msg.as_string())
        return True, None
    except Exception as e:
        return False, str(e)


def read_rows(campaign=DEFAULT_CAMPAIGN):
    csv_path = get_campaign(campaign)["csv_path"]
    if not csv_path.exists():
        return []

    with open(csv_path, newline="", encoding="utf-8") as f:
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


def write_rows(rows, campaign=DEFAULT_CAMPAIGN):
    csv_path = get_campaign(campaign)["csv_path"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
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


def build_summary(results, campaign=DEFAULT_CAMPAIGN):
    label = get_campaign(campaign)["label"]
    sent = sum(1 for r in results if r["outcome"] == "sent")

    lines = [f"Campaign: {label}", f"Sent: {sent}", ""]
    lines.append("Recipients (this run):")
    for r in results:
        if r["outcome"] != "sent":
            continue
        lines.append(f"- {r['Org Name']} <{r['Email Address']}>")

    subject = f"Email Sender summary [{label}] — {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    return subject, "\n".join(lines)


def send_summary(env, results, campaign=DEFAULT_CAMPAIGN):
    """Email the full run breakdown to every address in SUMMARY_RECIPIENTS."""
    subject, body = build_summary(results, campaign=campaign)
    recipients_raw = env.get("SUMMARY_RECIPIENTS", "")
    recipients = [r.strip() for r in recipients_raw.split(",") if r.strip()]
    for to_addr in recipients:
        send_email(env, to_addr, subject, body, dry_run=False)


def process_pending(dry_run, campaign=DEFAULT_CAMPAIGN):
    """Send (or preview) every row that isn't already marked sent. Returns a results list.

    Writes the CSV after each send (not just at the end), so a crash or interruption
    partway through a batch never loses track of what already went out.

    Throttled by one optional .env setting:
      SEND_DELAY_SECONDS - pause this long between real sends (default 1 second)
    """
    cfg = get_campaign(campaign)
    status = get_campaign_status(campaign)
    env = status["env"]

    if not dry_run and not status["configured"]:
        raise ValueError(f"{cfg['label']} email is not configured. Add {', '.join(status['missing'])} to .env.")

    delay = float(env.get("SEND_DELAY_SECONDS") or 1)

    rows = read_rows(campaign=campaign)
    results = []

    for row in rows:
        org, email_addr = row["Org Name"], row["Email Address"]
        if not org or not email_addr:
            continue
        if row["Status"].strip().lower() == "sent":
            results.append({**row, "outcome": "skipped", "error": None})
            continue

        subject, body = parse_message(row["Draft First Message"], campaign=campaign)
        ok, error = send_email(env, email_addr, subject, body, dry_run)

        if ok:
            if not dry_run:
                row["Status"] = "sent"
                row["Sent At"] = datetime.now().isoformat(timespec="seconds")
            results.append({**row, "outcome": "sent" if not dry_run else "preview", "subject": subject, "body": body, "error": None})
        else:
            row["Status"] = "failed"
            results.append({**row, "outcome": "failed", "error": error})

        if not dry_run:
            write_rows(rows, campaign=campaign)
            if delay > 0:
                time.sleep(delay)

    if not dry_run and any(r["outcome"] in ("sent", "failed") for r in results):
        send_summary(env, results, campaign=campaign)

    return results
