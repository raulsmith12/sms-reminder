# send-reminder

Small Python CLI to schedule and send SMS reminders. Supports sending once or scheduling recurring reminders on specified days/times. Uses Twilio to send SMS (optional).

## Install

Create a virtual environment and install deps:

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
```

If you don't want to send real SMS during testing, use `--dry-run`.

## Environment

Set these environment variables (or provide via CLI args):

- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_FROM_NUMBER`

You can copy `.env.example` and populate values.

## Usage

Send once immediately:

```powershell
python send-reminder.py --once -n "+15551234567" -m "Take out trash" --dry-run
```

Schedule recurring reminders:

```powershell
python send-reminder.py -d mon,wed,fri -t 09:00 -n "+15551234567" -m "Daily standup" --dry-run
```

Common day options:

- `daily` or `everyday`
- `weekdays`
- `weekends`
- or comma-separated short names like `mon,tue,wed`

## Notes

- If the `twilio` package is not installed or env vars are not present, the script logs sends as a dry-run.
- For production use, provide valid Twilio credentials and a verified `TWILIO_FROM_NUMBER`.

If you'd like, I can:

- Add support for a simple persistent job file (JSON) to keep reminders across restarts.
- Add Windows service / systemd integration instructions.
- Add unit tests.
