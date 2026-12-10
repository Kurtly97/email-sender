# Email Sender

A small local tool for sending draft emails to a list of leads stored in a CSV, with a web interface and a CLI. Each lead's send status is tracked right in the CSV, so re-running never double-sends.

## Features

- Multiple campaigns separated by tabs (**IOL** and **Pinetime**), each with its own CSV (`leads.csv`, `leads_pinetime.csv`), sender account, default subject, and summary recipients
- Draft message format: first line `Subject: ...` becomes the email subject (falling back to `"Message from IOL Inc."` or `"Message from Pinetime"`), the rest becomes the body
- Web UI to add, edit, delete, bulk-upload, and preview leads, and to dry-run or send pending emails per campaign
- CLI script for the same send/dry-run flow (`--campaign iol|pinetime`), handy for scripting or cron
- Sent leads are marked `sent` with a timestamp automatically; failed sends are marked `failed` and retried on the next run
- Sends go out one at a time (never in parallel), with a configurable delay to stay under your provider's rate limits
- After each real send batch, a full breakdown (every lead's outcome) is emailed to that campaign's summary recipients (`SUMMARY_RECIPIENTS` for IOL, `PINETIME_SUMMARY_RECIPIENTS` for Pinetime)

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your SMTP provider's details for each campaign (Pinetime credentials and summary recipients never fall back to IOL):

```
# IOL campaign (default)
SMTP_SERVER=smtp.yourprovider.com
SMTP_PORT=465
SMTP_USERNAME=iol@yourdomain.com
SMTP_PASSWORD=your-password-or-app-password
SUMMARY_RECIPIENTS=you@example.com,team@example.com

# Pinetime campaign
PINETIME_SMTP_USERNAME=pinetime@yourdomain.com
PINETIME_SMTP_PASSWORD=your-pinetime-password
PINETIME_SUMMARY_RECIPIENTS=pinetime-team@example.com
# Optional overrides if Pinetime uses a different SMTP host or port:
# PINETIME_SMTP_SERVER=smtp.otherprovider.com
# PINETIME_SMTP_PORT=465

# Optional pause between sends, to stay under your provider's sending limits
SEND_DELAY_SECONDS=1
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
python send_emails.py --dry-run                    # preview pending IOL leads without sending
python send_emails.py                              # send all pending IOL leads
python send_emails.py --campaign pinetime --dry-run
python send_emails.py --campaign pinetime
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

`.env` and `leads*.csv` (`leads.csv`, `leads_pinetime.csv`, etc.) are gitignored on purpose — cloning this repo gets you the tool, not your credentials or lead data. Those two things move separately, manually:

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
3. Bring over your real `leads*.csv` files yourself — AirDrop, a USB drive, or a private cloud folder. Don't commit them or paste them anywhere public; they hold real contacts and send history.
4. Run it as usual (`python app.py` or `python send_emails.py`).

## Notes

- `leads*.csv` and `.env` are gitignored by default — don't commit real lead data or credentials.
- This is designed to run locally; it isn't hardened for deployment as a public web service.
