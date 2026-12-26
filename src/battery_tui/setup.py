"""Standalone privileged setup. Imports only the Python standard library."""

import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import tempfile

SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
TARGET = Path("/etc/tlp.d/zzzz-battery-tui.conf")
BACKUP = Path("/var/lib/battery-tui/universal")
RULE = Path("/etc/sudoers.d/90-battery-tui")
MARKER = "# Managed by Battery TUI"


def tool(name):
    value = shutil.which(name, path=SYSTEM_PATH)
    if value is None:
        raise RuntimeError("Required system command is missing: " + name)
    return str(Path(value).resolve())


def run(*args, check=True):
    return subprocess.run(
        args,
        check=check,
        capture_output=True,
        text=True,
        timeout=90,
        env={"PATH": SYSTEM_PATH, "LC_ALL": "C"},
    )


def version(tlp):
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", run(tlp, "--version").stdout)
    if not match or tuple(int(value or 0) for value in match.groups()) < (1, 10, 0):
        raise RuntimeError("Automatic Balanced / Eco routing requires TLP 1.10+.")


def atomic(path, content, mode=0o644):
    descriptor, name = tempfile.mkstemp(prefix=".battery-tui-", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(content)
        temp.chmod(mode)
        os.chown(temp, 0, 0)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def save(name, path):
    BACKUP.mkdir(mode=0o700, parents=True, exist_ok=True)
    manifest = BACKUP / (name + ".json")
    if not manifest.exists():
        value = {"content": path.read_text() if path.exists() else None}
        atomic(manifest, json.dumps(value), 0o600)


def previous(name):
    manifest = BACKUP / (name + ".json")
    if not manifest.is_file():
        raise RuntimeError("No saved configuration for " + name)
    return json.loads(manifest.read_text())["content"]


def restore_file(path, content, mode=0o644):
    if content is None:
        path.unlink(missing_ok=True)
    else:
        atomic(path, content, mode)


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def profile_config(root=Path("/sys")):
    values = dict(
        TLP_AUTO_SWITCH="1",
        TLP_PROFILE_AC="BAL",
        TLP_PROFILE_BAT="SAV",
        # Game / Performance profile (tlp performance)
        CPU_SCALING_GOVERNOR_ON_PRF="performance",
        CPU_BOOST_ON_PRF="1",
        CPU_HWP_DYN_BOOST_ON_PRF="1",
        CPU_ENERGY_PERF_POLICY_ON_PRF="performance",
        PLATFORM_PROFILE_ON_PRF="performance",
        RADEON_DPM_PERF_LEVEL_ON_PRF="high",
        PCIE_ASPM_ON_PRF="performance",
        RUNTIME_PM_ON_PRF="on",
        RUNTIME_PM_DRIVER_DENYLIST="mei_me nouveau nvidia xhci_hcd",
        AMDGPU_ABM_LEVEL_ON_PRF="0",
        WIFI_PWR_ON_PRF="off",
        # Balanced profile (default on AC)
        CPU_BOOST_ON_BAL="0",
        CPU_HWP_DYN_BOOST_ON_BAL="0",
        CPU_ENERGY_PERF_POLICY_ON_BAL="balance_power",
        RADEON_DPM_PERF_LEVEL_ON_BAL="auto",
        RUNTIME_PM_ON_BAL="auto",
        AMDGPU_ABM_LEVEL_ON_BAL="0",
        # Eco profile (default on Battery)
        CPU_BOOST_ON_SAV="0",
        CPU_HWP_DYN_BOOST_ON_SAV="0",
        CPU_ENERGY_PERF_POLICY_ON_SAV="power",
        RADEON_DPM_PERF_LEVEL_ON_SAV="low",
        RUNTIME_PM_ON_SAV="auto",
        AMDGPU_ABM_LEVEL_ON_SAV="0",
    )
    # A discrete frequency table permits a hardware-relative Eco ceiling.
    # On pstate/EPP systems no fixed frequency is guessed.
    policies = list((root / "devices/system/cpu/cpufreq").glob("policy*"))
    tables = [read(policy / "scaling_available_frequencies").split() for policy in policies]
    if tables and all(table and all(value.isdigit() for value in table) for table in tables):
        ceilings = []
        for table in tables:
            frequencies = sorted(map(int, table))
            eligible = [value for value in frequencies if value <= max(frequencies) * 0.8]
            ceilings.append(max(eligible) if eligible else min(frequencies))
        # Respect every policy's minimum on systems with heterogeneous frequency tables.
        floor = max(int(read(policy / "cpuinfo_min_freq") or "0") for policy in policies)
        ceiling = min(ceilings)
        if ceiling >= floor:
            values["CPU_SCALING_MAX_FREQ_ON_SAV"] = str(ceiling)
    return values


def config_text(values):
    lines = [
        f'{key}="{value}"' if (" " in value or not value) else f"{key}={value}"
        for key, value in values.items()
    ]
    return MARKER + "\n" + "\n".join(lines) + "\n"


def precheck():
    tlp = tool("tlp")
    version(tlp)
    if not Path("/etc/tlp.conf").is_file():
        raise RuntimeError("TLP configuration is missing; install and enable TLP first.")
    if TARGET.exists() and not TARGET.read_text().startswith(MARKER):
        raise RuntimeError("An unrelated configuration occupies " + str(TARGET))
    systemctl = shutil.which("systemctl", path=SYSTEM_PATH)
    if systemctl:
        for service in ("power-profiles-daemon", "auto-cpufreq", "tuned", "tuned-ppd", "system76-power"):
            if run(systemctl, "is-active", "--quiet", service + ".service", check=False).returncode == 0:
                raise RuntimeError("Conflicting power manager: " + service)
    roots = (Path("/usr/lib/udev/rules.d"), Path("/lib/udev/rules.d"), Path("/etc/udev/rules.d"))
    if not any("tlp auto" in read(rule) for root in roots for rule in root.glob("*tlp*.rules")):
        raise RuntimeError("TLP's automatic power-source udev rule is missing.")
    return tlp


def merged_config():
    for path in (Path("/usr/share/tlp/tlp-readconfs"), Path("/usr/lib/tlp/tlp-readconfs")):
        if path.is_file():
            return run(str(path), "--notrace", "--outfile", "/dev/stdout").stdout.splitlines()
    raise RuntimeError("Cannot locate TLP's configuration validator.")


def install():
    tlp = precheck()
    values = profile_config()
    before = TARGET.read_text() if TARGET.exists() else None
    save("profiles", TARGET)
    try:
        atomic(TARGET, config_text(values))
        merged = merged_config()
        for key, value in values.items():
            if f'{key}="{value}"' not in merged:
                raise RuntimeError("A later setting overrides " + key + "; adjust /etc/tlp.conf.")
        run(tlp, "start")
    except BaseException:
        restore_file(TARGET, before)
        run(tlp, "start", check=False)
        raise
    print("Installed: AC -> Balanced, battery -> Eco, Game -> Performance (CPU Turbo + dGPU high).")
    print("Saved configuration: " + str(BACKUP))
    print("Restore with battery --rollback.")


def rollback():
    before = TARGET.read_text() if TARGET.exists() else None
    if before is not None and not before.startswith(MARKER):
        raise RuntimeError("Configuration changed outside Battery TUI; inspect it before rollback.")
    saved = previous("profiles")
    tlp = tool("tlp")
    try:
        restore_file(TARGET, saved)
        run(tlp, "start")
    except BaseException:
        restore_file(TARGET, before)
        run(tlp, "start", check=False)
        raise
    print("Previous TLP configuration restored. Passwordless access is managed separately.")


def rule_content(user, executable):
    if user in ("ALL", "root") or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]*\$?", user):
        raise RuntimeError("Username cannot be represented safely in this sudoers rule.")
    if not re.fullmatch(r"/[a-zA-Z0-9/_-]+", executable):
        raise RuntimeError("Unsupported TLP command path.")
    return (
        MARKER
        + "\n"
        + user
        + " ALL=(root) NOPASSWD: "
        + ", ".join(executable + " " + mode for mode in ("performance", "balanced", "power-saver", "auto"))
        + "\n"
    )


def permissions(revoke=False):
    visudo = tool("visudo")
    run(visudo, "-c")
    user = os.environ.get("SUDO_USER", "")
    if not user or user == "root":
        raise RuntimeError("Run battery --enable-no-password as your regular user, through sudo.")
    pwd.getpwnam(user)
    before = RULE.read_text() if RULE.exists() else None
    if before and not (before.startswith(MARKER) or before.startswith("# Battery TUI:")):
        raise RuntimeError("An unrelated sudoers rule occupies " + str(RULE))
    save("permissions", RULE)
    content = previous("permissions") if revoke else rule_content(user, tool("tlp"))
    if content is not None:
        with tempfile.TemporaryDirectory() as temp:
            candidate = Path(temp) / "rule"
            candidate.write_text(content)
            run(visudo, "-c", "-f", str(candidate))
    try:
        restore_file(RULE, content, 0o440)
        run(visudo, "-c")
    except BaseException:
        restore_file(RULE, before, 0o440)
        raise
    print(
        "Previous permissions restored." if revoke else "Passwordless Game, Balanced, Eco and Auto enabled."
    )


def main():
    if os.geteuid() != 0:
        raise RuntimeError("Run setup through battery; it requests sudo when needed.")
    actions = {
        "install": install,
        "rollback": rollback,
        "permissions": permissions,
        "revoke": lambda: permissions(revoke=True),
    }
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        raise RuntimeError("Usage: setup.py install|rollback|permissions|revoke")
    actions[sys.argv[1]]()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        print("battery setup: " + str(error), file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            print(error.stderr.strip(), file=sys.stderr)
        sys.exit(1)
