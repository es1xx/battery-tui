"""TLP command discovery and configuration diagnostics."""

from pathlib import Path
import re
import shutil
import subprocess
from .hardware import read

SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
TARGET = Path("/etc/tlp.d/zzzz-battery-tui.conf")
LEGACY = Path("/etc/tlp.d/zz-battery-menu.conf")


def command(name):
    executable = shutil.which(name, path=SYSTEM_PATH)
    return str(Path(executable).resolve()) if executable else None


def version():
    executable = command("tlp")
    if not executable:
        return None
    try:
        result = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=5)
        match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", result.stdout)
        return tuple(int(part or 0) for part in match.groups()) if match else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def configured():
    required = {
        "TLP_AUTO_SWITCH": "1",
        "TLP_PROFILE_AC": "BAL",
        "TLP_PROFILE_BAT": "SAV",
        "CPU_BOOST_ON_PRF": "1",
        "CPU_BOOST_ON_BAL": "0",
        "CPU_BOOST_ON_SAV": "0",
    }
    for path in (TARGET, LEGACY):
        values = {}
        for line in read(path).splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"')
        if all(values.get(key) == value for key, value in required.items()):
            return True
    return False


def sync_desktop_gaming(mode):
    script = Path.home() / ".config/hypr-macshell/scripts/macshell-gaming.sh"
    if not script.is_file():
        return
    state = "on" if mode == "performance" else "off"
    try:
        subprocess.run(
            ["/bin/sh", str(script), state],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def privileged(argv):
    try:
        import os

        return subprocess.run(argv if os.geteuid() == 0 else ["sudo", "--", *argv]).returncode
    except OSError as error:
        print(f"battery: {error}")
        return 1


def apply(mode):
    executable = command("tlp")
    current = version()
    if current is None or current < (1, 10, 0):
        print("Profile control requires TLP 1.10+. Use battery --doctor.")
        return 1
    if not configured():
        print("Run battery --install first. The dashboard can be used without setup.")
        return 1
    rc = privileged([executable, mode])
    if rc == 0:
        sync_desktop_gaming(mode)
    return rc


def doctor():
    current = version()
    supported = current is not None and current >= (1, 10, 0)
    print("TLP: " + (".".join(map(str, current)) if current else "not found"))
    print("Profile control: " + ("supported" if supported else "requires TLP 1.10+"))
    print("Automatic routing configuration: " + ("found" if configured() else "not installed"))
    print("Profiles: Balanced (AC), Eco (Battery), Game / Performance (CPU Turbo + dGPU high)")
    print("Telemetry: read-only Linux sysfs; unavailable readings appear as --")
    return 0 if supported else 1
