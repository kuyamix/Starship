from __future__ import annotations
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line, Ellipse, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from core.config import SYSTEMS, LAYOUT, LANES, SYSTEM_COLORS
from core.models import is_docked


def draw_label(text, x, y, size=11, color=(1, 1, 1, 1), anchor="left"):
    lbl = CoreLabel(text=text, font_size=sp(size), color=(1, 1, 1, 1))
    lbl.refresh()
    tex = lbl.texture
    w, h = tex.size
    if anchor == "right":
        x -= w
    elif anchor == "center":
        x -= w / 2
    Color(*color)
    Rectangle(texture=tex, pos=(x, y), size=(w, h))


def left_label(text="", **kw):
    lbl = Label(text=text, halign="left", valign="middle", **kw)
    lbl.bind(size=lambda w, v: setattr(w, "text_size", v))
    return lbl


class StarMap(Widget):
    """Systems, lanes, and every ship. Tap a system to send the focused ship."""

    def __init__(self, game, on_jump=None, **kw):
        super().__init__(**kw)
        self.game = game
        self.on_jump = on_jump
        self.bind(pos=self.redraw, size=self.redraw)

    def _px(self, nx, ny):
        px, py = dp(56), dp(34)
        return (self.x + px + nx * (self.width - 2 * px),
                self.y + py + ny * (self.height - 2 * py))

    def _system_xy(self, name):
        return self._px(*LAYOUT[name])

    def redraw(self, *args):
        g = self.game
        self.canvas.clear()
        with self.canvas:
            Color(1, 1, 1, 0.04)
            Rectangle(pos=self.pos, size=self.size)

            for a, b in LANES:
                Color(0.45, 0.55, 0.70, 0.28)
                Line(points=[*self._system_xy(a), *self._system_xy(b)],
                     width=dp(1.2))

            for name in SYSTEMS:
                x, y = self._system_xy(name)
                known = name in g.explored
                docked_here = any(s.loc == name and is_docked(s) for s in g.ships)
                if docked_here:
                    Color(0.25, 0.95, 0.55, 1)
                    Line(circle=(x, y, dp(15)), width=dp(1.2))
                Color(*(SYSTEM_COLORS[name] if known else (0.45, 0.45, 0.50, 1)))
                Ellipse(pos=(x - dp(6), y - dp(6)), size=(dp(12), dp(12)))
                draw_label(f"{name}  {SYSTEMS[name]['fuel']}f", x, y + dp(10), 10,
                           color=(1, 1, 1, 1 if known else 0.45), anchor="center")

            for i, ship in enumerate(g.ships):
                tr = ship.travel
                if tr:
                    f = min(1.0, max(0.0, (g.t - tr["start_t"]) / tr["dur"]))
                    ax, ay = LAYOUT[ship.loc]
                    bx, by = LAYOUT[tr["dest"]]
                    nx = ax + (bx - ax) * f
                    ny = ay + (by - ay) * f
                else:
                    nx, ny = LAYOUT[ship.loc]
                    nx += 0.012 + 0.030 * (i % 3)
                    ny -= 0.055 + 0.030 * (i // 3)
                x, y = self._px(nx, ny)
                Color(1, 1, 1, 0.95)
                Rectangle(pos=(x - dp(4), y - dp(4)), size=(dp(8), dp(8)))
                draw_label(str(i + 1), x, y + dp(6), 9,
                           color=(1, 1, 1, 0.9), anchor="center")

    def on_touch_down(self, touch):
        if not self.on_jump or not self.collide_point(*touch.pos):
            return False
        for name in SYSTEMS:
            x, y = self._system_xy(name)
            if abs(touch.pos[0] - x) < dp(24) and abs(touch.pos[1] - y) < dp(24):
                self.on_jump(name)
                return True
        return False


class LineChart(Widget):
    """series = [{"name", "color", "points": [(x, value), ...]}]"""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.series = []
        self.title_text = ""
        self.bind(pos=self.redraw, size=self.redraw)

    def set_data(self, title_text, series):
        self.title_text = title_text
        self.series = series
        self.redraw()

    def redraw(self, *args):
        self.canvas.clear()
        pts = [p for s in self.series for p in s["points"]]
        with self.canvas:
            Color(1, 1, 1, 0.04)
            Rectangle(pos=self.pos, size=self.size)

            if not pts:
                draw_label(self.title_text, self.center_x, self.center_y - dp(8),
                           13, anchor="center")
                draw_label("no data yet - fly somewhere", self.center_x,
                           self.center_y - dp(24), 10,
                           color=(0.7, 0.7, 0.7, 1), anchor="center")
                return

            x0, y0 = self.x + dp(46), self.y + dp(22)
            x1, y1 = self.right - dp(12), self.top - dp(34)

            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            dmin, dmax = min(xs), max(xs)
            if dmin == dmax:
                dmin, dmax = dmin - 1, dmax + 1
            vmin, vmax = min(ys), max(ys)
            pad = (vmax - vmin) * 0.15 or max(1.0, vmax * 0.1)
            vmin, vmax = vmin - pad, vmax + pad

            def tx(d):
                return x0 + (d - dmin) / (dmax - dmin) * (x1 - x0)

            def ty(v):
                return y0 + (v - vmin) / (vmax - vmin) * (y1 - y0)

            for i in range(5):
                v = vmin + (vmax - vmin) * i / 4
                Color(1, 1, 1, 0.07)
                Line(points=[x0, ty(v), x1, ty(v)], width=dp(1))
                draw_label(f"${v:,.0f}", x0 - dp(5), ty(v) - dp(5), 9, anchor="right")

            Color(1, 1, 1, 0.25)
            Line(points=[x0, y0, x0, y1], width=dp(1))
            Line(points=[x0, y0, x1, y0], width=dp(1))
            draw_label(f"day {dmin:.1f}", x0, y0 - dp(14), 9)
            draw_label(f"day {dmax:.1f}", x1, y0 - dp(14), 9, anchor="right")

            for s in self.series:
                Color(*s["color"])
                if len(s["points"]) > 1:
                    Line(points=[c for p in s["points"]
                                 for c in (tx(p[0]), ty(p[1]))],
                         width=dp(1.6), joint="round")
                lx, ly = s["points"][-1]
                Ellipse(pos=(tx(lx) - dp(3), ty(ly) - dp(3)), size=(dp(6), dp(6)))

            draw_label(self.title_text, self.x + dp(8), self.top - dp(18), 12)
