#!/usr/bin/env python3
"""Capture the actual curses demo through a terminal emulator, then render its cells."""

import fcntl
import os
from pathlib import Path
import pty
import select
import signal
import struct
import sys
import termios
import time

import pyte
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
COLUMNS, ROWS = 100, 28
COLORS = {
    "default": "#cbd5e1",
    "black": "#0b1017",
    "red": "#fb7185",
    "green": "#a3e6a4",
    "brown": "#f6c177",
    "blue": "#89b4fa",
    "magenta": "#c4a1ff",
    "cyan": "#67e8f9",
    "white": "#dce5f0",
}


def capture():
    terminal = pyte.Screen(COLUMNS, ROWS)
    stream = pyte.Stream(terminal)
    pid, descriptor = pty.fork()
    if pid == 0:
        os.environ["TERM"] = "xterm-256color"
        os.execv(sys.executable, [sys.executable, "-m", "battery_tui", "--demo"])
    try:
        size = struct.pack("HHHH", ROWS, COLUMNS, 0, 0)
        fcntl.ioctl(descriptor, termios.TIOCSWINSZ, size)
        os.kill(pid, signal.SIGWINCH)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            ready, _, _ = select.select([descriptor], [], [], 0.1)
            if ready:
                stream.feed(os.read(descriptor, 65536).decode("utf-8", errors="replace"))
                if any("Enter apply" in row for row in terminal.display):
                    return terminal
        raise RuntimeError("The dashboard did not render.")
    finally:
        os.write(descriptor, b"q")
        os.waitpid(pid, 0)
        os.close(descriptor)


def render(terminal, target):
    font_path = "/usr/share/fonts/noto/NotoSansMono-Regular.ttf"
    candidates = list(Path("/usr/share/fonts").rglob("NotoSansMono-Regular.ttf"))
    if candidates:
        font_path = str(candidates[0])
    font = ImageFont.truetype(font_path, 21)
    cell_width = round(font.getlength("M"))
    cell_height = 32
    margin, top = 54, 96
    width = COLUMNS * cell_width + margin * 2
    height = ROWS * cell_height + top + 28
    image = Image.new("RGB", (width, height), "#101724")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (20, 20, width - 20, height - 20), radius=18, fill="#0b1017", outline="#263446", width=2
    )
    for index, color in enumerate(("#fb7185", "#f6c177", "#a3e6a4")):
        draw.ellipse((45 + index * 24, 43, 57 + index * 24, 55), fill=color)
    draw.text((148, 35), "battery --demo", font=font, fill="#94a3b8")
    for row in range(ROWS):
        for column in range(COLUMNS):
            cell = terminal.buffer[row][column]
            text = cell.data
            if not text.strip():
                continue
            color = COLORS.get(cell.fg, "#" + cell.fg if len(cell.fg) == 6 else "#cbd5e1")
            draw.text(
                (margin + column * cell_width, top + row * cell_height),
                text,
                font=font,
                fill=color,
                stroke_width=0,
            )
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    print(target)


if __name__ == "__main__":
    render(capture(), ROOT / "docs/images/battery-demo.png")
