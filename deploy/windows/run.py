"""Runs Ledger on Windows with the settings saved by setup.ps1. See docs/server-windows.md."""
import io
import logging
import os
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent
HOME = Path(os.environ["ProgramData"]) / "Ledger"
BACKUPS = HOME / "backups"


class ToLog(io.TextIOBase):
    def write(self, text):
        for line in text.splitlines():
            if line.strip():
                logging.info(line)
        return len(text)


def log_to(name):
    """A scheduled task has no window, so what it prints goes to a file that can't grow forever."""
    logging.raiseExceptions = False
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[
        RotatingFileHandler(HOME / "logs" / name, maxBytes=10_000_000, backupCount=5, encoding="utf-8")])
    sys.stdout = sys.stderr = ToLog()


def load_settings():
    for line in (HOME / "settings.env").read_text(encoding="utf-8-sig").splitlines():
        name, equals, value = line.strip().partition("=")
        if equals and not name.startswith("#") and value.strip():
            os.environ[name.strip()] = value.strip()
    # Unfinished forms are kept in the user's folder, so that is the data folder too. The service account's own one is out of sight.
    os.environ.update(LEDGER_DATA=str(HOME / "data"), LEDGER_BACKUPS=str(BACKUPS), LEDGER_HOST="127.0.0.1", PORT="8766",
                      LEDGER_PROXY="127.0.0.1", RESTIC_CACHE_DIR=str(HOME / "cache"), USERPROFILE=str(HOME / "data"))


def restic(*args):
    if not os.environ.get("RESTIC_REPOSITORY") or not os.environ.get("RESTIC_PASSWORD"):
        raise ValueError("Fill in the off-site settings in settings.env first.")
    done = subprocess.run([PROGRAM / "restic.exe", *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    print(done.stdout)
    if done.returncode:
        raise ValueError("The off-site copy did not work. The reason is above.")


def ledger(*args):
    sys.path.insert(0, str(PROGRAM / "src"))
    import online
    sys.argv = ["ledger", *args]
    online.main()


def main(command="", *args):
    if command in ("serve", "nightly"):
        log_to("ledger.log" if command == "serve" else "backup.log")
    if command == "check-site" and len(args) == 1:  # setup.ps1 asks before it stops the running copy.
        sys.path.insert(0, str(PROGRAM / "src"))
        import dataroot
        dataroot.locate(args[0], "ledger", "directory.sqlite3")
        return
    load_settings()
    if command == "serve":
        ledger()
    elif command == "nightly":
        failed = None
        try:
            ledger("back-up")
        except SystemExit as stop:
            failed = stop.code
        # Copy what did work before reporting a failure.
        if os.environ.get("RESTIC_REPOSITORY"):
            restic("backup", str(BACKUPS))
        else:
            print("Off-site backups are not set up, so these copies are only on this computer.")
        if failed:
            sys.exit(failed)
    elif command == "offsite" and args:
        restic(*args)
    elif command == "recover-offsite":
        restic("restore", f"latest:/{BACKUPS.drive[0]}{BACKUPS.as_posix()[2:]}", "--target", str(BACKUPS))
        ledger("recover")
    elif command:
        ledger(command, *args)
    else:
        sys.exit("Usage: ledger [add-user EMAIL NAME | reset-password EMAIL | turn-off-two-step EMAIL | connect-purchasing COMPANY |\n"
                 "               connect-shipping COMPANY | test-email ADDRESS | back-up | recover | offsite init | offsite snapshots | recover-offsite]")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except PermissionError as error:
        sys.exit(f"{error}\nOpen PowerShell with Run as administrator and try again.")
    except ValueError as error:
        sys.exit(str(error))
