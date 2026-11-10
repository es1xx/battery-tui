"""Exercise the real curses application, including resize and terminal restoration."""

import fcntl
import os
import pty
import select
import signal
import struct
import termios
import time
import sys
import unittest


class Terminal(unittest.TestCase):
    def test_navigation_resize_and_clean_exit(self):
        pid, fd = pty.fork()
        if pid == 0:
            os.environ["TERM"] = "xterm-256color"
            os.execv(sys.executable, [sys.executable, "-m", "battery_tui", "--demo"])
        exited = False

        def collect(until, timeout=4):
            data = b""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                ready, _, _ = select.select([fd], [], [], 0.1)
                if ready:
                    try:
                        chunk = os.read(fd, 65536)
                    except OSError:
                        break
                    if not chunk:
                        break
                    data += chunk
                    if until in data:
                        return data
            self.fail(f"Missing {until!r} in terminal output: {data[-1200:]!r}")

        def resize(rows, columns):
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
            os.kill(pid, signal.SIGWINCH)

        try:
            resize(28, 96)
            collect(b"Enter apply")
            os.write(fd, b"2")
            resize(12, 42)
            collect(b"compact")
            resize(4, 20)
            collect(b"BATTERY")
            resize(28, 96)
            collect(b"Enter apply")
            os.write(fd, b"q")
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline:
                done, status = os.waitpid(pid, os.WNOHANG)
                if done:
                    exited = True
                    self.assertTrue(os.WIFEXITED(status))
                    self.assertEqual(os.WEXITSTATUS(status), 0)
                    break
                select.select([], [], [], 0.05)
            self.assertTrue(exited, "TUI did not exit")
        finally:
            if not exited:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
            os.close(fd)
