from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex
from PySide6.QtGui import QColor, QBrush

from core.config import GOODS, SYSTEMS, SELL_MARGIN, DAY_SECONDS
from core.models import shipped, is_docked

ALIGN_L = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
ALIGN_R = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
ALIGN_C = int(Qt.AlignmentFlag.AlignCenter)


class _Base(QAbstractTableModel):
    HEADERS: tuple = ()

    def __init__(self, game):
        super().__init__()
        self.game = game
        self._n = None

    def set_game(self, game):
        self.game = game
        self._n = None
        self.beginResetModel()
        self.endResetModel()

    # --- Qt plumbing -------------------------------------------------
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self._rows()

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if (role == Qt.ItemDataRole.DisplayRole
                and orientation == Qt.Orientation.Horizontal):
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if r >= self._rows() or c >= len(self.HEADERS):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self._cell(r, c)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return ALIGN_L if c == 0 else ALIGN_R
        return None

    # --- refresh -----------------------------------------------------
    def refresh(self):
        n = self._rows()
        if n != self._n:
            self.beginResetModel()
            self._n = n
            self.endResetModel()
        elif n:
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(n - 1, self.columnCount() - 1))

    # --- to override -------------------------------------------------
    def _rows(self):
        return 0

    def _cell(self, r, c):
        return ""


class FleetModel(_Base):
    HEADERS = ("#", "Ship", "Status", "Cargo", "Fuel")

    def _rows(self):
        return len(self.game.ships)

    def _cell(self, r, c):
        g = self.game
        s = g.ships[r]
        if c == 0:
            return f"{r + 1}{' *' if r == g.focus else ''}"
        if c == 1:
            return s.name
        if c == 2:
            tr = s.travel
            if tr:
                f = min(1.0, max(0.0, (g.t - tr["start_t"]) / tr["dur"]))
                return f"-> {tr['dest']} {f * 100:3.0f}%"
            return f"@ {s.loc}"
        if c == 3:
            return f"{shipped(s)}/{s.cap}"
        if c == 4:
            return f"{s.fuel:.0f}"
        return ""


class MarketModel(_Base):
    HEADERS = ("Good", "Buy", "Sell", "Aboard")

    def _rows(self):
        return len(GOODS)

    def _cell(self, r, c):
        g = self.game
        s = g.focus_ship
        good = list(GOODS)[r]
        p = g.markets[s.loc][good]
        if c == 0:
            return good
        if c == 1:
            return f"${p:,.0f}"
        if c == 2:
            return f"${p * SELL_MARGIN:,.0f}"
        if c == 3:
            return str(s.cargo[good])
        return ""


class OfferModel(_Base):
    HEADERS = ("Qty", "Loads", "Good", "To", "Pay", "Offer")

    def _here(self):
        s = self.game.focus_ship
        return s.loc if is_docked(s) else None

    def _rows(self):
        here = self._here()
        return len(self.game.offers[here]) if here else 0

    def _cell(self, r, c):
        g = self.game
        ct = g.offers[self._here()][r]
        if c == 0:
            return str(ct.qty)
        if c == 1:
            cap = max(1, g.best_cap())
            return str((ct.qty + cap - 1) // cap)
        if c == 2:
            return ct.good
        if c == 3:
            return ct.dest
        if c == 4:
            return f"${ct.pay:,.0f}"
        if c == 5:
            return f"{max(0.0, (ct.due_t - g.t) / DAY_SECONDS):0.1f}d"
        return ""


class ActiveModel(_Base):
    HEADERS = ("Good", "To", "Done", "Pay", "Due", "Ready")

    def _rows(self):
        return len(self.game.active)

    def _cell(self, r, c):
        g = self.game
        ct = g.active[r]
        if c == 0:
            return ct.good
        if c == 1:
            return ct.dest
        if c == 2:
            return f"{ct.delivered}/{ct.qty}"
        if c == 3:
            return f"${ct.pay:,.0f}"
        if c == 4:
            return f"{max(0.0, (ct.due_t - g.t) / DAY_SECONDS):0.1f}d"
        if c == 5:
            return "unload here" if g.ship_for_contract(ct) else "need cargo"
        return ""

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and index.column() == 5:
            g = self.game
            r = index.row()
            if role == Qt.ItemDataRole.ForegroundRole and r < len(g.active):
                ct = g.active[r]
                return (QBrush(QColor("#5ce08a"))
                        if g.ship_for_contract(ct) else QBrush(QColor("#ff9b5c")))
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return ALIGN_L
        return super().data(index, role)


class PriceGridModel(QAbstractTableModel):
    """Goods x systems price matrix. Cheapest green, dearest red, ? unknown."""

    def __init__(self, game):
        super().__init__()
        self.game = game

    def set_game(self, game):
        self.game = game
        self.beginResetModel()
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(GOODS)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(SYSTEMS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return list(SYSTEMS)[section]
        return list(GOODS)[section]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        g = self.game
        good = list(GOODS)[index.row()]
        sysn = list(SYSTEMS)[index.column()]

        if role == Qt.ItemDataRole.DisplayRole:
            if sysn not in g.explored:
                return "?"
            return f"${g.markets[sysn][good]:,.0f}"

        if role == Qt.ItemDataRole.TextAlignmentRole:
            return ALIGN_C

        if role == Qt.ItemDataRole.ForegroundRole:
            if sysn not in g.explored:
                return QBrush(QColor("#5a6579"))
            vals = [g.markets[s][good] for s in SYSTEMS if s in g.explored]
            p = g.markets[sysn][good]
            if p == min(vals):
                return QBrush(QColor("#5ce08a"))
            if p == max(vals):
                return QBrush(QColor("#ff7a7a"))
        return None

    def refresh(self):
        self.beginResetModel()
        self.endResetModel()
