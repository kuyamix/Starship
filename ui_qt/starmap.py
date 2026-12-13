from PySide6.QtCore import Qt, Signal, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtWidgets import QWidget, QToolTip

from core.config import SYSTEMS, GOODS, LAYOUT, LANES, SYSTEM_COLORS
from core.models import is_docked

MARGIN = 44


class StarMap(QWidget):
    """Charted space. Click a system to send the focused ship."""

    system_clicked = Signal(str)

    def __init__(self, game, parent=None):
        super().__init__(parent)
        self.game = game
        self.setMinimumSize(360, 260)
        self.setMouseTracking(True)

    def set_game(self, game):
        self.game = game
        self.update()

    def _pos(self, name) -> QPointF:
        nx, ny = LAYOUT[name]
        w, h = self.width(), self.height()
        return QPointF(MARGIN + nx * (w - 2 * MARGIN),
                       MARGIN + (1.0 - ny) * (h - 2 * MARGIN))

    def _near(self, name, point) -> bool:
        p = self._pos(name)
        return (point.x() - p.x()) ** 2 + (point.y() - p.y()) ** 2 <= 28 ** 2

    # ------------------------------------------------------------ paint
    def paintEvent(self, event):
        g = self.game
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0f121a"))

        lane_pen = QPen(QColor(70, 90, 120, 120))
        lane_pen.setWidthF(1.2)
        for a, b in LANES:
            p.setPen(lane_pen)
            p.drawLine(self._pos(a), self._pos(b))

        for name in SYSTEMS:
            pt = self._pos(name)
            known = name in g.explored
            if any(s.loc == name and is_docked(s) for s in g.ships):
                ring = QPen(QColor(60, 240, 140), 1.6)
                p.setPen(ring)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(pt, 17.0, 17.0)
            col = SYSTEM_COLORS[name] if known else (0.45, 0.45, 0.50, 1)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor.fromRgbF(*col))
            p.drawEllipse(pt, 6.0, 6.0)

            p.setPen(QColor(255, 255, 255, 255 if known else 110))
            p.setFont(QFont("Sans", 8))
            label = f"{name}  {SYSTEMS[name]['fuel']}f" if known else "? ? ?"
            p.drawText(QRectF(pt.x() - 70, pt.y() + 10, 140, 16),
                       int(Qt.AlignmentFlag.AlignHCenter), label)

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
                nx += 0.02 + 0.030 * (i % 3)
                ny -= 0.03 + 0.030 * (i // 3)
            px = MARGIN + nx * (self.width() - 2 * MARGIN)
            py = MARGIN + (1.0 - ny) * (self.height() - 2 * MARGIN)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawRect(QRectF(px - 4, py - 4, 8, 8))
            p.setPen(QColor(255, 255, 255, 220))
            p.setFont(QFont("Sans", 7))
            p.drawText(int(px + 6), int(py - 6), str(i + 1))

        p.end()

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, event):
        pos = event.position()
        for name in SYSTEMS:
            if self._near(name, pos):
                self.system_clicked.emit(name)
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position()
        for name in SYSTEMS:
            if self._near(name, pos):
                if name in self.game.explored:
                    prices = ", ".join(
                        f"{g} ${self.game.markets[name][g]:,.0f}" for g in GOODS)
                    tip = f"{name}  (fuel {SYSTEMS[name]['fuel']})\n{prices}"
                else:
                    tip = "Uncharted system"
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
                return
        QToolTip.hideText()
        super().mouseMoveEvent(event)
