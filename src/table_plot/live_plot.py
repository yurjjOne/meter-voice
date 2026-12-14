"""Живий графік на tkinter.Canvas, без сторонніх бібліотек (працює на Windows 7)."""
import tkinter as tk
from typing import List, Optional


class LivePlot:
    def __init__(self, master, width: int = 800, height: int = 200, bg: str = "black",
                 fg: str = "yellow", max_points: int = 300) -> None:
        self.widget = tk.Canvas(master, width=width, height=height, bg=bg, highlightthickness=0)
        self.w, self.h, self.fg = width, height, fg
        self.max_points = max_points
        self.values = []  # type: List[Optional[float]]

    def clear(self) -> None:
        self.values = []
        self.widget.delete("all")

    def add(self, value: Optional[float]) -> None:
        self.values.append(value)
        if len(self.values) > self.max_points:
            self.values = self.values[-self.max_points:]
        self.redraw()

    def redraw(self) -> None:
        c = self.widget
        c.delete("all")
        nums = [v for v in self.values if v is not None]
        if len(nums) < 2:
            return
        lo, hi = min(nums), max(nums)
        if hi - lo < 1e-9:
            lo, hi = lo - 1, hi + 1
        pad = 30
        step = (self.w - 2 * pad) / max(1, self.max_points - 1)
        pts = []
        for i, v in enumerate(self.values):
            if v is None:
                continue
            x = pad + i * step
            y = self.h - pad - (v - lo) / (hi - lo) * (self.h - 2 * pad)
            pts.extend((x, y))
        if len(pts) >= 4:
            c.create_line(*pts, fill=self.fg, width=3)
        c.create_text(5, pad, text="{:g}".format(hi), anchor="w", fill=self.fg, font=("Segoe UI", 12))
        c.create_text(5, self.h - pad, text="{:g}".format(lo), anchor="w", fill=self.fg, font=("Segoe UI", 12))
