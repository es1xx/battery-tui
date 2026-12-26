import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from battery_tui import backend, hardware, setup
from battery_tui.cli import execute, parser


class Telemetry(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sys, self.run = self.root / "sys", self.root / "run"

    def write(self, name, value):
        path = self.sys / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(value))

    def battery(self, name="BAT0", **values):
        values = {"type": "Battery", **values}
        for key, value in values.items():
            self.write("class/power_supply/" + name + "/" + key, value)

    def test_charging_current_is_not_consumption(self):
        self.battery(status="Charging", capacity=80, current_now=2000000, voltage_now=16000000)
        result = hardware.snapshot(self.sys, self.run)
        self.assertIsNone(result["watts"])
        self.assertIsNone(result["hours"])

    def test_charge_units_and_discharge_estimate(self):
        self.battery(
            status="Discharging",
            current_now=1000000,
            voltage_now=16000000,
            voltage_min_design=15000000,
            charge_now=2000000,
            charge_full=4000000,
            charge_full_design=5000000,
        )
        result = hardware.snapshot(self.sys, self.run)
        self.assertEqual(result["watts"], 16)
        self.assertEqual(result["hours"], 1.875)
        self.assertEqual(result["charge"], 50)
        self.assertEqual(result["health"], 80)

    def test_multiple_batteries_use_energy_weighting(self):
        self.battery(
            "BAT0", status="Discharging", energy_now=10000000, energy_full=20000000, power_now=4000000
        )
        self.battery(
            "BAT2", status="Discharging", energy_now=10000000, energy_full=60000000, power_now=6000000
        )
        result = hardware.snapshot(self.sys, self.run)
        self.assertEqual(result["batteries"], 2)
        self.assertEqual(result["charge"], 25)
        self.assertEqual(result["watts"], 10)
        self.assertEqual(result["hours"], 2)

    def test_mouse_battery_is_ignored(self):
        self.battery("mouse", scope="Device", capacity=10, status="Discharging")
        result = hardware.snapshot(self.sys, self.run)
        self.assertEqual(result["batteries"], 0)
        self.assertEqual(result["source"], "Unknown")

    def test_ac_source_does_not_guess_profile(self):
        self.write("class/power_supply/AC/type", "Mains")
        self.write("class/power_supply/AC/online", 1)
        path = self.run / "tlp/last_pwr"
        path.parent.mkdir(parents=True)
        path.write_text("2 0")
        result = hardware.snapshot(self.sys, self.run)
        self.assertEqual(result["source"], "AC power")
        self.assertEqual(result["profile"], "power-saver")

    def test_intel_turbo_and_hottest_core(self):
        self.write("devices/system/cpu/intel_pstate/no_turbo", 1)
        self.write("class/hwmon/hwmon8/name", "coretemp")
        self.write("class/hwmon/hwmon8/temp1_input", 45000)
        self.write("class/hwmon/hwmon8/temp2_input", 48000)
        self.write("class/hwmon/hwmon3/name", "nvme")
        self.write("class/hwmon/hwmon3/temp1_input", 80000)
        result = hardware.snapshot(self.sys, self.run)
        self.assertEqual(result["boost"], "Off")
        self.assertEqual(result["temperature"], 48)

    def test_gpu_detection_has_no_pci_address_assumption(self):
        self.write("class/drm/card5/device/boot_vga", 0)
        self.write("class/drm/card5/device/power/runtime_status", "suspended")
        self.assertEqual(hardware.snapshot(self.sys, self.run)["gpu"], "Sleeping")

    def test_non_vga_gpu_without_boot_flag_is_detected(self):
        self.write("bus/pci/devices/0000:42:00.0/class", "0x038000")
        self.write("bus/pci/devices/0000:42:00.0/power/runtime_status", "suspended")
        self.assertEqual(hardware.snapshot(self.sys, self.run)["gpu"], "Sleeping")

    def test_unavailable_and_zero_values(self):
        self.battery(status="Discharging", capacity="bad", power_now=0)
        result = hardware.snapshot(self.sys, self.run)
        self.assertIsNone(result["charge"])
        self.assertEqual(result["watts"], 0)
        self.assertIsNone(result["hours"])
        self.assertIsNone(result["temperature"])


class Control(unittest.TestCase):
    def test_demo_rejects_system_changes(self):
        argument_parser = parser()
        for flag in ("--eco", "--game", "--performance", "--install", "--enable-no-password", "--rollback"):
            with self.subTest(flag=flag), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    execute(argument_parser.parse_args(["--demo", flag]), argument_parser)

    def test_old_tlp_never_applies(self):
        with (
            patch.object(backend, "version", return_value=(1, 9, 1)),
            patch.object(backend, "command", return_value="/usr/bin/tlp"),
            patch.object(backend, "privileged") as privileged,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(backend.apply("balanced"), 1)
            privileged.assert_not_called()

    def test_profile_uses_exact_system_command(self):
        with (
            patch.object(backend, "version", return_value=(1, 10, 2)),
            patch.object(backend, "configured", return_value=True),
            patch.object(backend, "command", return_value="/usr/sbin/tlp"),
            patch.object(backend, "privileged", return_value=0) as privileged,
            patch.object(backend, "sync_desktop_gaming") as sync_gaming,
        ):
            self.assertEqual(backend.apply("power-saver"), 0)
            privileged.assert_called_once_with(["/usr/sbin/tlp", "power-saver"])
            sync_gaming.assert_called_once_with("power-saver")

    def test_game_profile_applies_performance(self):
        with (
            patch.object(backend, "version", return_value=(1, 11, 0)),
            patch.object(backend, "configured", return_value=True),
            patch.object(backend, "command", return_value="/usr/sbin/tlp"),
            patch.object(backend, "privileged", return_value=0) as privileged,
            patch.object(backend, "sync_desktop_gaming") as sync_gaming,
        ):
            self.assertEqual(backend.apply("performance"), 0)
            privileged.assert_called_once_with(["/usr/sbin/tlp", "performance"])
            sync_gaming.assert_called_once_with("performance")

    def test_game_profile_config_enables_turbo_and_dgpu(self):
        values = setup.profile_config(Path("/nonexistent"))
        self.assertEqual(values["CPU_BOOST_ON_PRF"], "1")
        self.assertEqual(values["CPU_SCALING_GOVERNOR_ON_PRF"], "performance")
        self.assertEqual(values["RADEON_DPM_PERF_LEVEL_ON_PRF"], "high")
        self.assertEqual(values["RUNTIME_PM_ON_PRF"], "on")
        self.assertNotIn("amdgpu", values["RUNTIME_PM_DRIVER_DENYLIST"])
        self.assertIn("/usr/sbin/tlp performance", setup.rule_content("user-1", "/usr/sbin/tlp"))

    def test_sudoers_escapes_are_rejected(self):
        for user in ("ALL", "arch ALL=(ALL)", "a,b", "a\nroot", "user#"):
            with self.subTest(user=user), self.assertRaises(RuntimeError):
                setup.rule_content(user, "/usr/bin/tlp")
        self.assertNotIn("*", setup.rule_content("user-1", "/usr/sbin/tlp"))
        with self.assertRaises(RuntimeError):
            setup.rule_content("arch", "/tmp/a;bad")


class Installation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_frequency_cap_is_hardware_relative(self):
        policy = self.root / "devices/system/cpu/cpufreq/policy2"
        policy.mkdir(parents=True)
        (policy / "scaling_available_frequencies").write_text("3000000 2200000 1200000")
        values = setup.profile_config(self.root)
        self.assertEqual(values["CPU_SCALING_MAX_FREQ_ON_SAV"], "2200000")

    def test_no_frequency_table_means_no_guessed_limit(self):
        self.assertNotIn("CPU_SCALING_MAX_FREQ_ON_SAV", setup.profile_config(self.root))

    def test_failed_apply_restores_configuration(self):
        target, backup = self.root / "profiles.conf", self.root / "backup"
        target.write_text(setup.MARKER + "\nOLD=1\n")
        before = target.read_text()

        def run(*args, **kwargs):
            if kwargs.get("check", True):
                raise RuntimeError("simulated apply failure")

        with (
            patch.object(setup, "TARGET", target),
            patch.object(setup, "BACKUP", backup),
            patch.object(setup, "precheck", return_value="/usr/bin/tlp"),
            patch.object(setup, "profile_config", return_value={"CPU_BOOST_ON_BAT": "0"}),
            patch.object(setup, "merged_config", return_value=['CPU_BOOST_ON_BAT="0"']),
            patch.object(setup.os, "chown"),
            patch.object(setup, "run", side_effect=run),
        ):
            with self.assertRaisesRegex(RuntimeError, "simulated"):
                setup.install()
        self.assertEqual(target.read_text(), before)

    def test_override_rejected_and_missing_file_restored(self):
        target, backup = self.root / "new.conf", self.root / "backup"
        with (
            patch.object(setup, "TARGET", target),
            patch.object(setup, "BACKUP", backup),
            patch.object(setup, "precheck", return_value="/usr/bin/tlp"),
            patch.object(setup, "profile_config", return_value={"CPU_BOOST_ON_BAT": "0"}),
            patch.object(setup, "merged_config", return_value=['CPU_BOOST_ON_BAT="1"']),
            patch.object(setup.os, "chown"),
            patch.object(setup, "run"),
        ):
            with self.assertRaisesRegex(RuntimeError, "overrides"):
                setup.install()
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
