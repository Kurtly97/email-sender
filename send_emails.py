import argparse

from emailer.lib import process_pending


def main():
    parser = argparse.ArgumentParser(description="Send draft emails from leads.csv.")
    parser.add_argument("--dry-run", action="store_true", help="Preview without sending anything.")
    args = parser.parse_args()

    results = process_pending(dry_run=args.dry_run)

    sent = failed = skipped = limited = 0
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
        elif r["outcome"] == "limited":
            limited += 1
        else:
            skipped += 1

    print(f"\nDone. Sent: {sent}, Failed: {failed}, Skipped (already sent): {skipped}", end="")
    if limited:
        print(f", Held back by MAX_SENDS_PER_RUN: {limited}")
    else:
        print()


if __name__ == "__main__":
    main()
