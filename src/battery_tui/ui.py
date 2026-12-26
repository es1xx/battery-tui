"""Curses dashboard shared by the live application and deterministic demo."""

import curses
from . import backend
from .hardware import demo, snapshot

MODES = ("balanced", "power-saver", "performance")
LABELS = {"balanced": "Balanced", "power-saver": "Eco", "performance": "Game", "unknown": "Unknown"}


def fmt(value, suffix="", digits=0):
    return "--" if value is None else f"{value:.{digits}f}{suffix}"


def runtime_text(hours):
    if hours is None:
        return "Estimate available on battery"
    minutes = max(0, round(hours * 60))
    return f"~{minutes // 60}h {minutes % 60:02d}m at current load"


def preview(state):
    return "\n".join(
        (
            "B A T T E R Y / power, quietly.",
            f"{state['machine']}  /  {'DEMO' if state['demo'] else 'LIVE'}",
            f"{LABELS[state['profile']]} | {state['source']} | {fmt(state['charge'], '%')}",
            f"CPU {fmt(state['temperature'], ' C')} | Turbo {state['boost']} | GPU {state['gpu']}",
            f"Draw {fmt(state['watts'], ' W', 1)} | {runtime_text(state['hours'])}",
            "Routing configuration: " + ("found" if backend.configured() else "run battery --install"),
        )
    )


class Renderer:
    def __init__(self, screen):
        self.screen = screen
        self.height, self.width = screen.getmaxyx()

    def put(self, row, column, text, attr=0):
        if 0 <= row < self.height and 0 <= column < self.width - 1:
            text = "".join(char if char.isprintable() else " " for char in text)
            try:
                self.screen.addnstr(row, column, text, self.width - column - 1, attr)
            except curses.error:
                pass

    def style(self, color, bold=False):
        return (curses.color_pair(color) if curses.has_colors() else 0) | (curses.A_BOLD if bold else 0)

    def card(self, column, width, index, selected, state):
        title, tagline = (
            ("BALANCED", "Quiet everyday power"),
            ("ECO", "Stay unplugged longer"),
            ("GAME", "Maximum performance"),
        )[index]
        color = (1, 2, 5)[index]
        attr = self.style(color, index == selected)
        border = "=" if index == selected else "-"
        self.put(8, column, "+" + border * (width - 2) + "+", attr)
        for row in range(9, 15):
            self.put(row, column, "|", attr)
            self.put(row, column + width - 1, "|", attr)
        active = state["profile"] == MODES[index]
        self.put(9, column + 2, f"{index + 1}  {title}" + ("  *" if active else ""), attr)
        self.put(10, column + 2, tagline[: width - 4], curses.A_DIM)
        lines = (
            ("Smooth daily work", "Turbo off", "dGPU auto-sleep"),
            ("Adaptive CPU savings", "Turbo off", "For browsing & light"),
            ("CPU max + Turbo ON", "dGPU awake + high", "Wi-Fi low-latency"),
        )[index]
        for row, line in enumerate(lines, 12):
            self.put(row, column + 2, line[: width - 4], self.style(3))
        self.put(15, column, "+" + border * (width - 2) + "+", attr)

    def compact(self, state):
        self.put(0, 0, "BATTERY / compact", self.style(1, True))
        self.put(2, 0, f"{LABELS[state['profile']]} | {state['source']} | {fmt(state['charge'], '%')}")
        self.put(4, 0, f"CPU {fmt(state['temperature'], ' C')} | GPU {state['gpu']}")
        self.put(6, 0, "1 Balanced | 2 Eco | 3 Game | A Auto | Q Quit")
        self.put(8, 0, "Resize to 78 x 25 for the full dashboard.")
        if state["demo"]:
            self.put(9, 0, "DEMO / sample readings", self.style(4))

    def full(self, state, selected):
        width = min(self.width - 4, 96)
        column = max(2, (self.width - width) // 2)
        self.put(1, column, "B A T T E R Y", self.style(1, True))
        self.put(1, column + 26, "power, quietly.", self.style(3))
        label = "DEMO / SAMPLE READINGS" if state["demo"] else state["machine"].upper() + " / LIVE"
        self.put(2, column, label, curses.A_DIM)
        cells = round(max(0, min(100, state["charge"] or 0)) * 0.2)
        bar = "[" + "#" * cells + "." * (20 - cells) + "]"
        self.put(4, column, f"{bar}  {fmt(state['charge'], '%')}   {state['source']}", self.style(2, True))
        self.put(
            5,
            column,
            f"ACTIVE  {LABELS[state['profile']]}   /   {runtime_text(state['hours'])}",
            self.style(3),
        )
        card_width = (width - 4) // 3
        for idx in range(3):
            self.card(column + idx * (card_width + 2), card_width, idx, selected, state)
        self.readings(state, column)
        ready = state["demo"] or backend.configured()
        text = (
            "AUTO  Plug in > Balanced   /   Unplug > Eco   /   3 > Game"
            if ready
            else "SETUP NEEDED  Run: battery --install"
        )
        self.put(20, column, text, self.style(2 if ready else 4))
        self.put(
            21,
            column,
            "Works with the app closed. Game mode enables CPU Turbo + dGPU high.",
            curses.A_DIM,
        )
        self.put(23, column, "1/2/3 select   Arrows move   Enter apply   A auto   Q quit", self.style(3))

    def readings(self, state, column):
        self.put(
            17,
            column,
            f"CPU  {fmt(state['temperature'], ' C')}    TURBO  {state['boost']}    dGPU  {state['gpu']}",
            self.style(1),
        )
        self.put(
            18,
            column,
            f"DRAW  {fmt(state['watts'], ' W', 1)}    HEALTH  {fmt(state['health'], '%')}    SCREEN  {fmt(state['brightness'], '%')}",
        )
        if state["cap"] is not None:
            self.put(19, column, f"CPU ceiling  {fmt(state['cap'], ' GHz', 2)}", curses.A_DIM)


def initialize(screen):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    if curses.has_colors():
        curses.start_color()
        background = curses.COLOR_BLACK
        try:
            curses.use_default_colors()
            background = -1
        except curses.error:
            pass
        for index, color in enumerate(
            (
                curses.COLOR_CYAN,
                curses.COLOR_GREEN,
                curses.COLOR_WHITE,
                curses.COLOR_YELLOW,
                curses.COLOR_RED,
            ),
            1,
        ):
            curses.init_pair(index, color, background)
    screen.keypad(True)
    screen.timeout(2000)


def dashboard(screen, demo_mode=False):
    initialize(screen)
    initial_profile = (demo() if demo_mode else snapshot())["profile"]
    selected = MODES.index(initial_profile) if initial_profile in MODES else 0
    while True:
        state = demo() if demo_mode else snapshot()
        screen.erase()
        renderer = Renderer(screen)
        compact = renderer.height < 25 or renderer.width < 78
        renderer.compact(state) if compact else renderer.full(state, selected)
        screen.refresh()
        key = screen.getch()
        if key in (ord("q"), ord("Q"), 27):
            return None
        if key in (ord("a"), ord("A")) and not demo_mode:
            return "auto"
        if key in (ord("1"), ord("2"), ord("3")):
            selected = key - ord("1")
            if compact and not demo_mode:
                return MODES[selected]
        elif key in (curses.KEY_LEFT, curses.KEY_UP, ord("h"), ord("k")):
            selected = (selected - 1) % len(MODES)
        elif key in (curses.KEY_RIGHT, curses.KEY_DOWN, ord("l"), ord("j"), 9):
            selected = (selected + 1) % len(MODES)
        elif key in (10, 13, curses.KEY_ENTER) and not demo_mode:
            return MODES[selected]
