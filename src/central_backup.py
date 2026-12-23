"""Ask the existing Windows backup task for one run after binding the server."""
import logging
import os
from pathlib import Path
import subprocess
import threading


def request_startup_backup():
    if os.name != "nt" or os.getenv("CI") == "true" or os.getenv("CENTRAL_BACKUP_ON_START") == "0":
        return

    def request():
        try:
            system = Path(os.environ["SystemRoot"]) / "System32"
            setup = Path(__file__).resolve().parents[1] / "Install-Backup.ps1"
            command = ([str(system / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile",
                        "-ExecutionPolicy", "RemoteSigned", "-File", str(setup), "-StartBackup"]
                       if setup.is_file() else [str(system / "schtasks.exe"), "/Run", "/TN", "Central Storage Backup"])
            subprocess.run(command,
                           creationflags=subprocess.CREATE_NO_WINDOW, check=True,
                           stdout=subprocess.DEVNULL, timeout=720)
        except (KeyError, OSError, subprocess.SubprocessError) as error:
            logging.warning("Could not request startup backup: %s", error)

    threading.Thread(target=request, daemon=True).start()
