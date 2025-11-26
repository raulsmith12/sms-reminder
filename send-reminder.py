"""send-reminder: CLI tool to schedule and send SMS reminders.

Usage examples:
  Send once immediately:
    python send-reminder.py --once -n "+15551234567" -m "Take out trash"

  Schedule weekly reminders on Mon/Wed/Fri at 09:00:
    python send-reminder.py -d mon,wed,fri -t 09:00 -n "+15551234567" -m "Standup meeting"

Environment variables for Twilio (optional, required to actually send SMS):
  TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER

If Twilio variables are missing or Twilio package is not installed, the script will run in dry-run mode.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
import logging
from datetime import datetime

try:
    import schedule
except Exception:
    print("Error: missing dependency 'schedule'. Install with: pip install schedule", file=sys.stderr)
    raise

try:
    from twilio.rest import Client  # type: ignore
    TWILIO_AVAILABLE = True
except Exception:
    Client = None  # type: ignore
    TWILIO_AVAILABLE = False

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")
logger = logging.getLogger("send-reminder")


def normalize_phone(phone: str) -> str:
    phone = phone.strip()
    # Keep leading + and digits only
    phone = re.sub(r"[^0-9+]", "", phone)
    return phone


def get_twilio_creds(args) -> dict:
    return {
        "account_sid": args.account_sid or os.environ.get("TWILIO_ACCOUNT_SID"),
        "auth_token": args.auth_token or os.environ.get("TWILIO_AUTH_TOKEN"),
        "from_number": args.from_number or os.environ.get("TWILIO_FROM_NUMBER"),
    }


def send_sms(to_number: str, body: str, creds: dict | None = None, dry_run: bool = False) -> bool:
    to_number = normalize_phone(to_number)
    if dry_run:
        logger.info("DRY-RUN send to %s: %s", to_number, body)
        return True

    creds = creds or get_twilio_creds(argparse.Namespace(account_sid=None, auth_token=None, from_number=None))
    account_sid = creds.get("account_sid")
    auth_token = creds.get("auth_token")
    from_number = creds.get("from_number")

    if not TWILIO_AVAILABLE:
        logger.warning("Twilio package not installed; running in dry-run mode. Message to %s: %s", to_number, body)
        return True

    if not all([account_sid, auth_token, from_number]):
        logger.error("Missing Twilio credentials or from-number. Set env vars or pass via args.")
        return False

    try:
        client = Client(account_sid, auth_token)  # type: ignore
        message = client.messages.create(body=body, from_=from_number, to=to_number)
        logger.info("Sent message SID=%s to %s", getattr(message, "sid", "?"), to_number)
        return True
    except Exception as exc:
        logger.exception("Failed to send SMS: %s", exc)
        return False


def parse_days(day_str: str) -> list[str]:
    if not day_str:
        return []
    s = day_str.strip().lower()
    if s in ("daily", "everyday", "day"):
        return ["daily"]
    if s in ("weekdays",):
        return ["monday", "tuesday", "wednesday", "thursday", "friday"]
    if s in ("weekends",):
        return ["saturday", "sunday"]

    parts = re.split(r"\s*,\s*", s)
    names: list[str] = []
    map_short = {
        "mon": "monday",
        "monday": "monday",
        "tue": "tuesday",
        "tues": "tuesday",
        "tuesday": "tuesday",
        "wed": "wednesday",
        "weds": "wednesday",
        "wednesday": "wednesday",
        "thu": "thursday",
        "thur": "thursday",
        "thurs": "thursday",
        "thursday": "thursday",
        "fri": "friday",
        "friday": "friday",
        "sat": "saturday",
        "saturday": "saturday",
        "sun": "sunday",
        "sunday": "sunday",
    }
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if p in map_short:
            names.append(map_short[p])
        else:
            # allow full names
            names.append(p)
    return names


def schedule_jobs(days: list[str], at_time: str, to: str, message: str, creds: dict | None, dry_run: bool) -> None:
    if not days:
        logger.error("No days provided to schedule jobs")
        return
    if days == ["daily"]:
        schedule.every().day.at(at_time).do(send_sms, to, message, creds, dry_run)
        logger.info("Scheduled daily at %s -> %s", at_time, to)
        return

    for d in days:
        try:
            job_root = schedule.every()
            # getattr(job_root, d) returns a Job object builder like .monday
            day_attr = getattr(job_root, d)
            day_attr.at(at_time).do(send_sms, to, message, creds, dry_run)
            logger.info("Scheduled %s at %s -> %s", d.capitalize(), at_time, to)
        except AttributeError:
            logger.warning("Unknown day '%s' — skipping", d)


def list_scheduled() -> None:
    jobs = schedule.jobs
    if not jobs:
        logger.info("No scheduled jobs")
        return
    logger.info("Scheduled jobs:")
    for j in jobs:
        logger.info(" - %s", j)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Schedule and send SMS reminders")
    parser.add_argument("-d", "--days", help="Comma-separated days (mon,tue) or 'daily', 'weekdays', 'weekends'", default="daily")
    parser.add_argument("-t", "--time", help="Time in HH:MM 24h format for scheduled sends (required unless --once)")
    parser.add_argument("-m", "--message", help="Reminder message text", required=True)
    parser.add_argument("-n", "--to", help="Destination phone number (E.164 preferred)", required=True)
    parser.add_argument("--from-number", help="Override TWILIO_FROM_NUMBER env var")
    parser.add_argument("--account-sid", help="Override TWILIO_ACCOUNT_SID env var")
    parser.add_argument("--auth-token", help="Override TWILIO_AUTH_TOKEN env var")
    parser.add_argument("--once", action="store_true", help="Send the message once immediately and exit")
    parser.add_argument("--dry-run", action="store_true", help="Do not actually send SMS; just log actions")
    parser.add_argument("--no-loop-sleep", action="store_true", help="Use 1s scheduler sleep (for debugging)")

    args = parser.parse_args(argv)

    creds = get_twilio_creds(args)

    if args.once:
        ok = send_sms(args.to, args.message, creds, dry_run=args.dry_run)
        return 0 if ok else 2

    if not args.time:
        logger.error("--time is required when scheduling recurring reminders")
        return 2

    days = parse_days(args.days)
    if not days:
        logger.error("No valid days parsed from '%s'", args.days)
        return 2

    schedule_jobs(days, args.time, args.to, args.message, creds, args.dry_run)
    list_scheduled()

    sleep_seconds = 1 if args.no_loop_sleep else 30
    logger.info("Starting scheduler loop (press Ctrl+C to exit). Sleeping %ss between checks.", sleep_seconds)
    try:
        while True:
            schedule.run_pending()
            time.sleep(sleep_seconds)
    except KeyboardInterrupt:
        logger.info("Exiting on user interrupt")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
