# Verification

Local verification on Linux / Python 3.14:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/ruff check src tests scripts
.venv/bin/ruff format --check src tests scripts
.venv/bin/battery --doctor
.venv/bin/battery --json
.venv/bin/battery --demo --json
.venv/bin/python scripts/capture.py
.venv/bin/python -m build --no-isolation
```

The automated suite exercises simulated batteries, both turbo representations,
GPU discovery, missing telemetry, older backend rejection, exact profile commands,
sudoers input validation, recovery from an apply failure and conflicting
configuration. The actual curses application is tested in a PTY, including
navigation, compact mode, resize and clean exit.

The development laptop is an Acer Aspire A515-44G with TLP 1.10.2. Live CPU
temperature, current profile, battery health and discrete GPU runtime state were
read successfully. Its existing quiet Balanced/Eco setup is preserved; universal
setup is tested using temporary files and simulated command results.

The new universal installer has not been physically exercised across laptop
brands or distributions. Plug/unplug and resume acceptance checks remain hardware
tests, particularly on new machines. The README capture is built-in demo data,
not a claim of real battery life.

GitHub Actions defines Python 3.10 / 3.12 / 3.14 jobs. Check the workflow badge
for remote results; local verification alone does not establish CI status.
