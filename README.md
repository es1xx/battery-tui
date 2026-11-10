<div align="center">

# ▰ B A T T E R Y

### Power, quietly.

Two power profiles. One calm terminal.<br>
Plug in for Balanced. Unplug for Eco.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-67e8f9)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-a3ff79)
![Backend: TLP 1.10+](https://img.shields.io/badge/backend-TLP%201.10%2B-c4a1ff)
[![Tests](https://github.com/es1xx/battery-tui/actions/workflows/tests.yml/badge.svg)](https://github.com/es1xx/battery-tui/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-ffd580)](LICENSE)

[Get started](#get-started) · [Profiles](#two-modes-less-fuss) · [Controls](#controls) · [Full guide](docs/GUIDE.md) · [Verification](VERIFICATION.md)

![Battery TUI running its built-in demo: Balanced and Eco cards, battery charge, temperature and power readings](docs/images/battery-demo.png)

*Actual curses application capture · built-in demo · sample readings*

</div>

## A quieter laptop. A clearer picture.

Battery is a small Linux terminal dashboard for everyday power management.
See your charge, CPU temperature, power draw and runtime estimate, then choose
Balanced or Eco with a keypress. Once configured, TLP handles cable changes
with the dashboard closed.

- **Two useful modes.** Balanced for plugged-in work, Eco for browsing and light
  work away from the charger. Turbo is disabled where the hardware supports it.
- **Hardware discovery.** Reads Linux sysfs instead of assuming a laptop model,
  battery name, CPU brand or GPU address. Supports multiple system batteries.
- **Your screen stays yours.** No automatic brightness changes, theme changes,
  GPU driver rebinding or fan-curve edits.
- **Honest readings.** Charging current is never labeled as system consumption.
  Missing sensors appear as `--`; runtime is an estimate based on current draw.
- **A terminal that fits.** Live color cards in larger windows, a compact layout
  in smaller ones, and no background process belonging to the dashboard.
- **Try it first.** The built-in demo needs no TLP, root access or actual battery.

The application has **no third-party runtime Python dependencies**.
Monitoring works without TLP. Profile control and automatic routing require
**TLP 1.10+**, its enabled startup integration, and its power-source udev rules.
This is a TLP frontend, rather than a replacement power-management daemon.

## Get started

**Requires Linux and Python 3.10+ with curses.** Install `pipx` using your
distribution's package manager, then:

```bash
git clone https://github.com/es1xx/battery-tui.git
cd battery-tui
pipx install .
pipx ensurepath
battery --demo
```

Open a new terminal if `battery` is not found. When installing over another command
called `battery`, inspect that command first; do not blindly overwrite it.

For real power management, install and enable
[TLP 1.10 or newer](https://linrunner.de/tlp/installation/index.html), then run:

```bash
battery --doctor
battery --install
battery
```

Setup asks for administrator authentication, saves the previous configuration,
and applies a TLP drop-in. It refuses an active conflicting power manager and
detects settings overridden by `/etc/tlp.conf`. It never disables another power
manager on your behalf. Read the [setup guide](docs/GUIDE.md#setup-and-rollback)
before applying it to a customized system.

## Two modes, less fuss

| | Balanced | Eco |
| :-- | :-- | :-- |
| Automatic selection | Charger connected | Charger disconnected |
| CPU turbo | Off where supported | Off where supported |
| CPU energy preference | Balance power | Power saving |
| CPU ceiling | Existing policy | Derived from discrete frequency tables, when available |
| Screen brightness | User-controlled | User-controlled |
| Desktop appearance | Unchanged | Unchanged |

There are no laptop-specific frequency constants in the shared configuration.
On CPUs with discrete frequency tables, setup chooses an Eco ceiling from the
available states, targeting at most 80% of each table's maximum. On other CPUs,
TLP's supported energy policy controls are used without guessing a frequency.
Actual effects depend on the CPU driver and firmware; see
[compatibility](docs/GUIDE.md#compatibility).

`A` selects the mode for the current power source. Manual choices last until the
next cable change. Automatic switching is supplied by TLP, including at startup
and after resume.

## Controls

| Key | Action |
| :-- | :-- |
| `1` / `2` | Select Balanced / Eco |
| `←` / `↑` / `H` / `K` | Select Balanced |
| `→` / `↓` / `Tab` / `J` / `L` | Toggle selected card |
| `Enter` | Apply the selected mode |
| `A` | Restore the mode matching the current power source |
| `Q` / `Esc` / `Ctrl+C` | Quit |

In compact mode, `1` and `2` apply the mode directly. Demo mode never applies
system changes.

### Skip repeated password prompts

```bash
battery --enable-no-password
```

Authenticate once. This installs a validated, root-owned sudoers rule allowing
your user to run only the exact TLP commands for **Balanced, Eco and Auto**.
Installation and rollback still require administrator access. Undo with
`battery --disable-no-password`; this restores any previous rule at that path.

## Command line

```bash
battery --status       # Human-readable snapshot
battery --json         # Read-only machine-readable telemetry
battery --doctor       # Check TLP support and routing configuration
battery --balanced    # Select Balanced
battery --eco         # Select Eco
battery --auto        # Match the current power source
battery --rollback    # Restore the previous TLP drop-in
```

The [full guide](docs/GUIDE.md) covers permissions, existing configurations,
sensor behavior, installation paths and removal.

## Development

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e . ruff
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
```

Tests cover multiple batteries, Intel and AMD telemetry, absent sensors, strict
profile commands, setup recovery and actual terminal resize/navigation.
CI runs on Python 3.10, 3.12 and 3.14. Hardware coverage remains limited to the
machines actually tested; see [verification notes](VERIFICATION.md).

## License

[MIT](LICENSE) · Copyright © 2026 [Es1xx](https://github.com/es1xx).

The root MIT license covers the original application, documentation, tests and
demo capture. TLP and optional development tools retain their own licenses.
