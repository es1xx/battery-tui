# Battery guide

## Compatibility

- Linux, Python 3.10+ and a working curses terminal.
- Live monitoring is independent of TLP and reads only sysfs plus TLP's runtime
  profile marker when available.
- Profile control requires TLP 1.10+. Earlier TLP releases do not support the
  configurable AC/BAT mapping this app uses. See the upstream
  [profile documentation](https://linrunner.de/tlp/settings/introduction.html)
  and [operation settings](https://linrunner.de/tlp/settings/operation.html).
- Install and enable TLP using its distribution-specific instructions first.
  Its udev integration must be present. Automatic switching does not require
  this UI to stay running.
- The privileged setup currently expects a conventional writable /etc/tlp.d
  installation and system TLP commands in /usr/bin, /usr/sbin, /bin or /sbin.
  Immutable systems and declarative NixOS setups should configure TLP themselves;
  the read-only dashboard can still be used.
- Setup rejects an active power-profiles-daemon, auto-cpufreq, tuned, tuned-ppd or
  system76-power. Resolve the conflict yourself before setup. On non-systemd
  systems, check for competing power managers manually.
- No explicit GPU shutdown, display-driver switching or fan control is included.

## Setup and rollback

`battery --install` runs the packaged standalone setup script through sudo.
The script imports only the Python standard library and Python isolated mode
is used for privileged setup.

The installed drop-in is `/etc/tlp.d/zzzz-battery-tui.conf`. Its first saved
state is held under `/var/lib/battery-tui/universal/profiles.json`.
Repeated setup preserves that original backup. It validates the merged TLP
configuration, then runs `tlp start`. If validation/application fails, it restores
the configuration immediately preceding that attempt.

The application maps AC power to Balanced and battery power to Eco with
TLP_AUTO_SWITCH=1. It disables turbo in all TLP profiles where supported and
requests balance_power/power CPU energy preferences. Discrete cpufreq tables,
when exposed, supply a hardware-relative Eco ceiling. Values are selected from
the tables rather than copied from the developer's laptop. There is no claim
that every CPU implements energy preference or turbo controls.

TLP defaults and existing owner settings continue to govern Wi-Fi, storage,
USB and GPU power policies. Driver-specific unsupported settings may be ignored
by TLP. Screen brightness is untouched; adaptive AMD backlight management is
requested off to avoid automatic image changes.

`/etc/tlp.conf` is read after drop-ins. If it overrides a managed setting, setup
reports that key and restores its own file. Adjust the explicit owner override
rather than adding more conflicting files.

`battery --rollback` restores the drop-in state saved by this edition and
reapplies TLP. It does not remove the Python application or change sudo policy.
A file changed outside Battery is not overwritten by rollback.

If an earlier Acer-specific edition is present, the UI recognizes its configured
two-profile routing. Updating the UI does not rerun privileged setup or change
that machine's custom settings. Existing Radeon/brightness integrations remain
the owner's responsibility; the universal installer does not manage them.

## Passwordless profile changes

`battery --enable-no-password` uses the invoking SUDO_USER and the discovered
system TLP executable to create `/etc/sudoers.d/90-battery-tui`.

The rule grants only three exact commands: tlp balanced, tlp power-saver, tlp auto.
No wildcard arguments, shells or user-writable executables are allowed by it.
The rule is owned by root, mode 0440, and checked using visudo before and after
publication. An unrelated rule at the target path is not overwritten.
The previous rule is backed up independently under
`/var/lib/battery-tui/universal/permissions.json`.

`battery --disable-no-password` restores the previous rule. If a previous local
edition already granted passwordless switching, restoring that previous rule
retains its grants. Inspect the saved rule when migrating permissions between
editions. Setup and rollback remain password-protected according to your sudo
policy.

A different rule may still require a password, or may take precedence. A
noninteractive diagnostic for the exact allowed command is:
`sudo -n /usr/bin/tlp auto` (use the path reported on your distribution).
This command applies a profile; it is not a read-only permission check.

## Readings

System batteries are discovered under /sys/class/power_supply. Device-scoped
peripheral batteries are excluded. Available energy values are used to combine
multiple batteries by capacity, with an average percentage fallback when full
energy data is unavailable.

Power and remaining time are displayed only while all detected system batteries
report discharging. Charging current is not laptop consumption. Runtime uses
remaining energy divided by instantaneous power; it can swing with workload
and is not a battery benchmark.

CPU temperature prefers k10temp, coretemp, cpu_thermal or zenpower; supported
CPU thermal-zone names provide fallback. The hottest available CPU reading is
shown. Turbo state supports cpufreq boost and Intel's no_turbo representation.

Secondary GPU sleep state uses DRM/PCI identity and runtime status, without
waking a device to query utilization. This is a heuristic: unusual graphics
topologies may appear as not detected. Integrated GPU activity is not presented
as discrete GPU activity.

Battery health is energy_full / energy_full_design. A degraded battery can have
a short runtime even at low power. Missing values show -- instead of invented
numbers. The active profile comes from TLP's runtime marker, separately from
the detected power source.

## Removal

While the application is still installed:

```bash
battery --rollback
battery --disable-no-password  # If passwordless access was enabled
pipx uninstall battery-tui
```

Keep /var/lib/battery-tui backups until satisfied with the restored configuration.
Existing local-edition scripts and backups are not deleted.

## Reproduce the screenshot

The README image is generated from the real curses demo captured in a PTY and
decoded with pyte. Pillow renders the captured terminal cells; no UI is drawn
independently of the application. The added window frame is decorative.
Demo readings are fictional and visibly labeled.

```bash
.venv/bin/python -m pip install pyte Pillow
.venv/bin/python scripts/capture.py
```

The capture script uses Noto Sans Mono from the system fonts. Application runtime
does not depend on pyte, Pillow or that font.
