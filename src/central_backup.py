"""Ask the existing Windows backup task for one run after binding the server."""
import logging
import os
from pathlib import Path
import subprocess
import threading


def request_startup_backup():
    if os.name != "nt" or os.getenv("CENTRAL_BACKUP_ON_START") == "0":
        return

    def request():
        try:
            command = Path(os.environ["SystemRoot"]) / "System32" / "schtasks.exe"
            subprocess.run([str(command), "/Run", "/TN", "Central Storage Backup"],
                           creationflags=subprocess.CREATE_NO_WINDOW, check=True,
                           capture_output=True, timeout=15)
        except (KeyError, OSError, subprocess.SubprocessError) as error:
            logging.warning("Could not request startup backup: %s", error)

    threading.Thread(target=request, daemon=True).start()
