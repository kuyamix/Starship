from PySide6.QtCharts import QChart, QChartView, QLineSeries, QValueAxis
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPen, QPainter
from PySide6.QtWidgets import QWidget, QVBoxLayout

from core.config import SYSTEMS, SYSTEM_COLORS


class PriceChart(QWidget):
    def __init__(self, game, good="ore", parent=None):
        super().__init__(parent)
        self.game = game
        self.good = good

        self.chart = QChart()
        self.chart.setTheme(QChart.ChartTheme.ChartThemeDark)
        self.chart.setBackgroundBrush(QColor("#141821"))
        self.chart.setTitleBrush(QColor("#c8d0e0"))
        self.chart.legend().setLabelColor(QColor("#c8d0e0"))
        self.chart.legend().setAlignment(Qt.AlignmentFlag.AlignBottom)

        self.axis_x = QValueAxis()
        self.axis_y = QValueAxis()
        self.axis_x.setTitleText("day")
        self.axis_y.setTitleText("$")
        for ax in (self.axis_x, self.axis_y):
            ax.setLabelsColor(QColor("#8fa0bd"))
            ax.setTitleBrush(QColor("#8fa0bd"))
            ax.setGridLineColor(QColor(60, 75, 100, 120))
        self.chart.addAxis(self.axis_x, Qt.AlignmentFlag.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignmentFlag.AlignLeft)

        self.view = QChartView(self.chart)
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.view.setBackgroundBrush(QColor("#141821"))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.view)
        self.refresh()

    def set_game(self, game):
        self.game = game
        self.refresh()

    def set_good(self, good):
        self.good = good
        self.refresh()

    def refresh(self):
        g = self.game
        self.chart.removeAllSeries()
        xs, ys = [], []

        for s in SYSTEMS:
            if s not in g.explored:
                continue
            pts = g.history[s][self.good]
            if not pts:
                continue
            series = QLineSeries()
            series.setName(s)
            pen = QPen(QColor.fromRgbF(*SYSTEM_COLORS[s]))
            pen.setWidthF(1.8)
            series.setPen(pen)
            series.setPointsVisible(len(pts) < 3)
            for x, y in pts:
                series.append(x, y)
            self.chart.addSeries(series)
            series.attachAxis(self.axis_x)
            series.attachAxis(self.axis_y)
            xs += [p[0] for p in pts]
            ys += [p[1] for p in pts]

        self.chart.setTitle(f"{self.good} - price by system")
        if xs:
            xmax = max(xs) if max(xs) > min(xs) else min(xs) + 1.0
            self.axis_x.setRange(min(xs), xmax)
            pad = (max(ys) - min(ys)) * 0.15 or max(1.0, max(ys) * 0.1)
            self.axis_y.setRange(min(ys) - pad, max(ys) + pad)
