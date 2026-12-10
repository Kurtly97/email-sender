import argparse
import sys

from emailer.lib import CAMPAIGNS, DEFAULT_CAMPAIGN, process_pending


def main():
    parser = argparse.ArgumentParser(description="Send draft emails from a campaign CSV.")
    parser.add_argument(
        "--campaign",
        choices=list(CAMPAIGNS.keys()),
        default=DEFAULT_CAMPAIGN,
        help=f"Which campaign to run (default: {DEFAULT_CAMPAIGN}).",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview without sending anything.")
    args = parser.parse_args()

    try:
        results = process_pending(dry_run=args.dry_run, campaign=args.campaign)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    sent = failed = skipped = 0
    for r in results:
        if r["outcome"] in ("sent", "preview"):
            sent += 1
            if args.dry_run:
                print(f"--- DRY RUN ---\nTo: {r['Email Address']}\nSubject: {r['subject']}\n\n{r['body']}\n----------------\n")
            else:
                print(f"Sent to {r['Org Name']} <{r['Email Address']}>")
        elif r["outcome"] == "failed":
            failed += 1
            print(f"FAILED {r['Org Name']} <{r['Email Address']}>: {r['error']}")
        else:
            skipped += 1

    label = CAMPAIGNS[args.campaign]["label"]
    print(f"\nDone ({label}). Sent: {sent}, Failed: {failed}, Skipped (already sent): {skipped}")


if __name__ == "__main__":
    main()
