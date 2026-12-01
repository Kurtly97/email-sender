# Email Sender

A small local tool for sending draft emails to a list of leads stored in a CSV, with a web interface and a CLI. Each lead's send status is tracked right in the CSV, so re-running never double-sends.

## Features

- Leads stored in a plain CSV (`leads.csv`): org name, email, draft message, status
- Draft message format: first line `Subject: ...` becomes the email subject, the rest becomes the body
- Web UI to add, edit, delete, bulk-upload, and preview leads, and to dry-run or send pending emails
- CLI script for the same send/dry-run flow, handy for scripting or cron
- Sent leads are marked `sent` with a timestamp automatically; failed sends are marked `failed` and retried on the next run
- Sends go out one at a time (never in parallel), with a configurable delay and an optional per-run cap to stay under your provider's rate limits
- After each real send batch, a full breakdown (every lead's outcome) is emailed to the addresses in `SUMMARY_RECIPIENTS`

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your SMTP provider's details:

```
SMTP_SERVER=smtp.yourprovider.com
SMTP_PORT=465
SMTP_USERNAME=you@yourdomain.com
SMTP_PASSWORD=your-password-or-app-password

# Optional throttling, to stay under your provider's sending limits
MAX_SENDS_PER_RUN=0      # 0 = no limit
SEND_DELAY_SECONDS=1     # pause between sends

# Who gets a full run summary after each real send batch (comma-separated, blank to disable)
SUMMARY_RECIPIENTS=you@example.com,team@example.com
```

Copy the sample data to get started, or create your own `leads.csv` with the same columns:

```bash
cp sample_leads.csv leads.csv
```

## Usage

### Web interface

```bash
python app.py
```

Open `http://localhost:5050`. Add leads one at a time or bulk-upload a CSV, preview how a draft will render, then dry-run or send pending emails.

### CLI

```bash
python send_emails.py --dry-run   # preview without sending
python send_emails.py             # send all pending leads
```

## CSV format

| Column | Description |
|---|---|
| Date Added | Free-text date |
| Org Name | Recipient organization name |
| Email Address | Recipient email |
| Draft First Message | `Subject: ...` on the first line, blank line, then the body |
| Status | Set automatically: empty (pending), `sent`, or `failed` |
| Sent At | Timestamp set automatically once sent |

## Setting up on another machine

`.env` and `leads.csv` are gitignored on purpose — cloning this repo gets you the tool, not your credentials or lead data. Those two things move separately, manually:

1. Clone and install:
   ```bash
   git clone https://github.com/Kurtly97/email-sender.git
   cd email-sender
   pip install -r requirements.txt
   ```
2. Recreate your `.env` on the new machine (it's never in the repo):
   ```bash
   cp .env.example .env
   ```
   Then edit it in with your real SMTP server, username, password, and the optional throttle/summary settings (see Setup above).
3. Bring over your real `leads.csv` yourself — AirDrop, a USB drive, or a private cloud folder. Don't commit it or paste it anywhere public; it holds real contacts and send history.
4. Run it as usual (`python app.py` or `python send_emails.py`).

## Notes

- `leads.csv` and `.env` are gitignored by default — don't commit real lead data or credentials.
- This is designed to run locally; it isn't hardened for deployment as a public web service.
