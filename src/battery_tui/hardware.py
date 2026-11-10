"""Read-only Linux telemetry. No device probing or privileged commands."""

from pathlib import Path


def read(path, default=""):
    try:
        return path.read_text().strip()
    except OSError:
        return default


def number(path):
    try:
        return float(read(path))
    except ValueError:
        return None


def supplies(root):
    return [p for p in (root / "class/power_supply").glob("*") if read(p / "scope") != "Device"]


def source(root):
    devices = supplies(root)
    online = [
        read(p / "online") for p in devices if read(p / "type") != "Battery" and (p / "online").exists()
    ]
    if "1" in online:
        return "AC power"
    if online and all(value == "0" for value in online):
        return "Battery"
    if any(read(p / "status") == "Discharging" for p in devices):
        return "Battery"
    return "Unknown"


def energy(device, field):
    value = number(device / ("energy_" + field))
    if value is not None:
        return value / 1e6
    charge = number(device / ("charge_" + field))
    voltage = number(device / "voltage_min_design") or number(device / "voltage_now")
    if charge is not None and voltage:
        return charge * voltage / 1e12
    return None


def battery_readings(root):
    devices = [p for p in supplies(root) if read(p / "type") == "Battery"]
    result = dict(charge=None, watts=None, hours=None, health=None, batteries=len(devices))
    if not devices:
        return result
    remaining = [energy(p, "now") for p in devices]
    full = [energy(p, "full") for p in devices]
    design = [energy(p, "full_design") for p in devices]
    if all(value is not None for value in full + remaining) and sum(full) > 0:
        result["charge"] = min(100, max(0, 100 * sum(remaining) / sum(full)))
    else:
        capacities = [number(p / "capacity") for p in devices]
        if all(value is not None for value in capacities):
            result["charge"] = min(100, max(0, sum(capacities) / len(capacities)))
    if all(value is not None for value in full + design) and sum(design) > 0:
        result["health"] = min(100, 100 * sum(full) / sum(design))
    if all(read(p / "status") == "Discharging" for p in devices):
        powers = [discharge_power(p) for p in devices]
        if all(value is not None for value in powers):
            result["watts"] = sum(powers)
        if all(value is not None for value in remaining) and (result["watts"] or 0) >= 0.5:
            result["hours"] = sum(remaining) / result["watts"]
    return result


def discharge_power(device):
    power = number(device / "power_now")
    if power is not None:
        return abs(power) / 1e6
    current, voltage = number(device / "current_now"), number(device / "voltage_now")
    if current is not None and voltage is not None:
        return abs(current * voltage) / 1e12
    return None


def temperature(root):
    values = []
    for hw in (root / "class/hwmon").glob("*"):
        if read(hw / "name") in ("k10temp", "coretemp", "cpu_thermal", "zenpower"):
            for sensor in hw.glob("temp*_input"):
                value = number(sensor)
                if value is not None and 0 < value < 150000:
                    values.append(value / 1000)
    if not values:
        for zone in (root / "class/thermal").glob("thermal_zone*"):
            if read(zone / "type").lower() in ("x86_pkg_temp", "cpu-thermal", "cpu_thermal"):
                value = number(zone / "temp")
                if value is not None and 0 < value < 150000:
                    values.append(value / 1000)
    return max(values) if values else None


def turbo(root):
    value = read(root / "devices/system/cpu/cpufreq/boost")
    if value in ("0", "1"):
        return "Off" if value == "0" else "On"
    value = read(root / "devices/system/cpu/intel_pstate/no_turbo")
    return {"0": "On", "1": "Off"}.get(value, "Unknown")


def discrete_gpu(root):
    states = []
    candidates = [card / "device" for card in (root / "class/drm").glob("card[0-9]*")]
    candidates += list((root / "bus/pci/devices").glob("*"))
    for device in candidates:
        display_class = read(device / "class")
        secondary = read(device / "boot_vga") == "0"
        # Some non-VGA/3D controllers expose no boot_vga attribute.
        secondary |= display_class.startswith(("0x0302", "0x0380"))
        if not secondary:
            continue
        state = read(device / "power/runtime_status")
        if state:
            states.append(state)
    if not states:
        return "Not detected"
    if all(state == "suspended" for state in states):
        return "Sleeping"
    return "Awake" if "active" in states else "Unknown"


def snapshot(root=Path("/sys"), run=Path("/run")):
    state = battery_readings(root)
    state.update(
        source=source(root),
        profile="unknown",
        temperature=temperature(root),
        boost=turbo(root),
        gpu=discrete_gpu(root),
        brightness=None,
        cap=None,
        machine=read(root / "class/dmi/id/product_name", "Linux laptop"),
        demo=False,
    )
    fields = read(run / "tlp/last_pwr").split()
    if len(fields) == 2:
        state["profile"] = {"0": "performance", "1": "balanced", "2": "power-saver"}.get(fields[0], "unknown")
    for display in (root / "class/backlight").glob("*"):
        actual, maximum = number(display / "brightness"), number(display / "max_brightness")
        if actual is not None and maximum:
            state["brightness"] = round(100 * actual / maximum)
            break
    limits = [number(p / "scaling_max_freq") for p in (root / "devices/system/cpu/cpufreq").glob("policy*")]
    limits = [value for value in limits if value is not None]
    state["cap"] = max(limits) / 1e6 if limits else None
    return state


def demo():
    return dict(
        charge=84,
        watts=6.2,
        hours=5.1,
        health=94,
        batteries=1,
        source="Battery",
        profile="power-saver",
        temperature=42,
        boost="Off",
        gpu="Sleeping",
        brightness=65,
        cap=None,
        machine="Linux laptop",
        demo=True,
    )
