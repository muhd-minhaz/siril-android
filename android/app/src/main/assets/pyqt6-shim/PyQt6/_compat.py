"""Additional PyQt6 compatibility classes used by Siril community scripts.

Everything here is imported into ``_shim`` (see the end of that module) so the
public surface matches what scripts import at module level. Widgets that only
need to exist are either lightweight value objects or no-op subclasses; the
ones the renderer understands reuse the existing widget types.
"""
from ._shim import (
    QWidget, QLayout, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QCheckBox, QLineEdit, QTextEdit, QComboBox, QSpinBox,
    QDoubleSpinBox, QSlider, QProgressBar, QGroupBox, QObject, QFont,
    QColor, QImage, QPixmap, QIcon, QDialog, Qt, _Enum, _NoOp, pyqtSignal, _send,
    _ids, _widgets, _drain_events, _server_port, QListWidget, QGraphicsItem,
    QEvent, QCloseEvent, QTabWidget, QApplication, QMainWindow,
)

PYQT_VERSION_STR = "6.7.0"
QT_VERSION_STR = "6.7.0"
PYQT_VERSION = 0x060700


def pyqtSlot(*args, **kwargs):
    if len(args) == 1 and callable(args[0]) and not kwargs:
        return args[0]

    def wrap(fn):
        return fn
    return wrap


# ---------------------------------------------------------------------------
# value / geometry types
# ---------------------------------------------------------------------------
class QPoint:
    def __init__(self, x=0, y=0):
        self._x, self._y = int(x), int(y)
    def x(self): return self._x
    def y(self): return self._y
    def setX(self, x): self._x = int(x)
    def setY(self, y): self._y = int(y)
    def __eq__(self, o): return isinstance(o, QPoint) and (self._x, self._y) == (o._x, o._y)
    def __repr__(self): return f"QPoint({self._x},{self._y})"


class QSize:
    def __init__(self, w=0, h=0):
        self._w, self._h = int(w), int(h)
    def width(self): return self._w
    def height(self): return self._h
    def setWidth(self, w): self._w = int(w)
    def setHeight(self, h): self._h = int(h)
    def isEmpty(self): return self._w <= 0 or self._h <= 0
    def isValid(self): return self._w >= 0 and self._h >= 0
    def scaled(self, w, h, mode=None):
        return QSize(w, h)
    def expandedTo(self, other): return QSize(max(self._w, other._w), max(self._h, other._h))
    def boundedTo(self, other): return QSize(min(self._w, other._w), min(self._h, other._h))


class QRect:
    def __init__(self, *a):
        if len(a) == 4:
            self._x, self._y, self._w, self._h = a
        elif len(a) == 2 and isinstance(a[0], QPoint) and isinstance(a[1], QSize):
            self._x, self._y = a[0].x(), a[0].y()
            self._w, self._h = a[1].width(), a[1].height()
        else:
            self._x = self._y = self._w = self._h = 0
    def x(self): return self._x
    def y(self): return self._y
    def width(self): return self._w
    def height(self): return self._h
    def left(self): return self._x
    def top(self): return self._y
    def right(self): return self._x + self._w
    def bottom(self): return self._y + self._h
    def setWidth(self, w): self._w = w
    def setHeight(self, h): self._h = h
    def setRect(self, x, y, w, h): self._x, self._y, self._w, self._h = x, y, w, h
    def contains(self, *a): return True
    def center(self): return QPoint(self._x + self._w // 2, self._y + self._h // 2)
    def adjusted(self, *a): return QRect(self._x, self._y, self._w, self._h)
    def translated(self, *a): return QRect(self._x, self._y, self._w, self._h)
    def united(self, other): return QRect(self._x, self._y, self._w, self._h)
    def intersected(self, other): return QRect(self._x, self._y, self._w, self._h)
    def moveTo(self, *a): pass
    def size(self): return QSize(self._w, self._h)
    def isEmpty(self): return self._w <= 0 or self._h <= 0
    def isValid(self): return self._w > 0 and self._h > 0


class QRectF(QRect):
    def __init__(self, *a):
        if len(a) == 4:
            self._x, self._y, self._w, self._h = [float(v) for v in a]
        else:
            super().__init__(*a)


class QLineF:
    def __init__(self, *a):
        self._p = a
    def length(self): return 0.0
    def p1(self): return QPoint()
    def p2(self): return QPoint()


class QPolygon(list):
    def __init__(self, *a):
        super().__init__()
    def boundingRect(self): return QRect()
    def append(self, p):
        super().append(p)


class QPolygonF(QPolygon):
    pass


class QTransform(QObject):
    def translate(self, *a): return self
    def scale(self, *a): return self
    def rotate(self, *a): return self
    def inverted(self): return (self, True)
    def map(self, p): return p
    def mapRect(self, r): return r
    @staticmethod
    def fromScale(*a): return QTransform()


class QByteArray:
    def __init__(self, data=b""):
        if isinstance(data, str):
            data = data.encode()
        self._b = bytes(data or b"")
    def data(self): return self._b
    def toBase64(self): return QByteArray(self._b)
    def fromBase64(self, *a): return self
    def size(self): return len(self._b)
    def __len__(self): return len(self._b)
    def __bytes__(self): return self._b
    def __getitem__(self, i): return self._b[i]


class QUrl:
    def __init__(self, url=""):
        self._u = str(url)
    def toString(self): return self._u
    def toLocalFile(self): return self._u
    def isLocalFile(self): return not self._u.startswith(("http://", "https://"))
    def setUrl(self, u): self._u = str(u)
    @staticmethod
    def fromLocalFile(p): return QUrl(p)
    def __str__(self): return self._u


class QMimeData(QObject):
    def __init__(self):
        super().__init__()
        self._text = ""
    def setText(self, t): self._text = t
    def text(self): return self._text
    def setUrls(self, u): self._u = u
    def urls(self): return getattr(self, "_u", [])
    def hasUrls(self): return bool(getattr(self, "_u", []))


class QDrag(QObject):
    def __init__(self, source=None):
        super().__init__(source)
    def setMimeData(self, m): pass
    def exec(self, *a): return 0


class QMimeTypes:
    pass


# ---------------------------------------------------------------------------
# Qt namespace sub-enums that scripts reach through QStyle / QHeaderView etc.
# ---------------------------------------------------------------------------
class QStyle(_Enum):
    # Scripts subclass spin boxes / sliders and paint themselves, which means
    # calling into QStyle. None of it is rendered on Android (paintEvent is not
    # replayed), but the calls must return usable values instead of crashing.
    def standardIcon(self, *a): return QIcon()
    def standardPixmap(self, *a): return QPixmap()
    def subControlRect(self, *a): return QRect(0, 0, 0, 0)
    def subElementRect(self, *a): return QRect(0, 0, 0, 0)
    def drawPrimitive(self, *a): pass
    def drawControl(self, *a): pass
    def drawComplexControl(self, *a): pass
    def pixelMetric(self, *a): return 16
    def styleHint(self, *a): return 0
    def polish(self, *a): pass
    def unpolish(self, *a): pass
    def sizeFromContents(self, *a): return QSize(16, 16)
    def itemTextRect(self, *a): return QRect(0, 0, 0, 0)
    def itemPixmapRect(self, *a): return QRect(0, 0, 0, 0)
    def generatedIconPixmap(self, *a): return QPixmap()


class QStyleFactory:
    @staticmethod
    def create(name=""):
        return QStyle()

    @staticmethod
    def keys():
        return ["Fusion"]

    # PyQt5 spelling kept by scripts ported from Qt5.
    @staticmethod
    def styles():
        return ["Fusion"]


class QAbstractItemView(_Enum):
    class SelectionMode(_Enum):
        SingleSelection = 1
        MultiSelection = 2
        ExtendedSelection = 3
        ContiguousSelection = 4
    class SelectionBehavior(_Enum):
        SelectItems = 0
        SelectRows = 1
        SelectColumns = 2
    class EditTrigger(_Enum):
        NoEditTriggers = 0
        DoubleClicked = 2


class QHeaderView(QObject):
    class ResizeMode(_Enum):
        Interactive = 0
        Stretch = 1
        Fixed = 2
        ResizeToContents = 3
    def __init__(self, orientation=None, parent=None):
        super().__init__(parent)
    def setSectionResizeMode(self, *a): pass
    def setStretchLastSection(self, b): pass
    def setDefaultSectionSize(self, n): pass
    def setMinimumSectionSize(self, n): pass
    def setVisible(self, b): pass
    def setSectionsClickable(self, b): pass
    def resizeSection(self, *a): pass
    def setSectionHidden(self, *a): pass


class QKeySequence(_Enum):
    class StandardKey(_Enum):
        Copy = 1
        Paste = 2
        Save = 3
        Open = 4
        Quit = 5
        Undo = 6
        Redo = 7
    def __init__(self, *a):
        self._k = " ".join(str(v) for v in a)
    def toString(self): return self._k
    def isEmpty(self): return not self._k


class QCursor(_Enum):
    def __init__(self, *a): pass
    def setShape(self, s): pass
    def pos(self): return QPoint()


class QPalette(_Enum):
    class ColorRole(_Enum):
        Window = 10
        WindowText = 0
        Base = 9
        Text = 6
        Button = 1
        ButtonText = 8
        Highlight = 12
        HighlightedText = 13
        AlternateBase = 16
    def __init__(self, *a): pass
    def setColor(self, *a): pass
    def color(self, *a): return QColor(0, 0, 0)


class QToolTip:
    @staticmethod
    def showText(*a): pass
    @staticmethod
    def hideText(): pass


class QColorSpace(_Enum):
    class NamedColorSpace(_Enum):
        SRgb = 1
        SRgbLinear = 2
        AdobeRgb = 3


class QEventLoop(QObject):
    def exec(self): return 0
    def quit(self): pass
    def exit(self, *a): pass
    processEvents = staticmethod(lambda *a: None)


class QResizeEvent(QEvent):
    def __init__(self, size=None, old=None):
        super().__init__(0)
        self._size, self._old = size, old
    def size(self): return self._size
    def oldSize(self): return self._old


class QKeyEvent(QEvent):
    def __init__(self, *a, **k):
        super().__init__(0)
        self._key = a[1] if len(a) > 1 else 0
    def key(self): return self._key
    def text(self): return ""
    def modifiers(self): return 0


class QDragEnterEvent(QEvent):
    def __init__(self, *a, **k):
        super().__init__(0)
        self._mime = a[0] if a else QMimeData()
    def acceptProposedAction(self): pass
    def mimeData(self): return self._mime


class QDropEvent(QEvent):
    def __init__(self, *a, **k):
        super().__init__(0)
        self._mime = a[0] if a else QMimeData()
    def acceptProposedAction(self): pass
    def mimeData(self): return self._mime


class QFontMetrics(QObject):
    def __init__(self, font=None):
        super().__init__()
        self._font = font or QFont()
    def width(self, text): return int(len(str(text)) * 7 * max(1, self._font.pointSize) / 10)
    def horizontalAdvance(self, text): return self.width(text)
    def height(self): return int(self._font.pointSize * 1.4) + 4
    def boundingRect(self, text): return QRect(0, 0, self.width(text), self.height())
    def elidedText(self, text, mode, width):
        text = str(text)
        if self.width(text) <= width:
            return text
        n = max(1, int(width / 7))
        return text[:n] + "…"


class QFontMetricsF(QFontMetrics):
    pass


# ---------------------------------------------------------------------------
# layouts
# ---------------------------------------------------------------------------
class QFormLayout(QVBoxLayout):
    def _attach(self, item):
        if isinstance(item, QWidget):
            if item._parent is None:
                item._parent = self._parent
        elif isinstance(item, QLayout):
            if item._parent is None:
                item._parent = self._parent
            item._adopt()
        return item

    def addRow(self, *args):
        row = QHBoxLayout()
        row._parent = self._parent
        if len(args) == 2:
            label, field = args
            if isinstance(label, str):
                label = QLabel(label)
            if isinstance(label, (QWidget, QLayout)):
                row._items.append(self._attach(label))
            if isinstance(field, (QWidget, QLayout)):
                row._items.append(self._attach(field))
        elif len(args) == 1:
            field = args[0]
            if isinstance(field, (QWidget, QLayout)):
                row._items.append(self._attach(field))
        self._items.append(row)
    def setLabelAlignment(self, a): pass
    def setFieldGrowthPolicy(self, p): pass
    def setRowWrapPolicy(self, p): pass
    def setHorizontalSpacing(self, n): self.setSpacing(n)
    def setVerticalSpacing(self, n): pass


class QSpacerItem:
    def __init__(self, w=0, h=0, *a):
        self._w, self._h = w, h
    def to_json(self):
        return {"type": "spacing", "props": {"h": self._h, "w": self._w}}
    def changeSize(self, *a): pass


# ---------------------------------------------------------------------------
# buttons / dialogs
# ---------------------------------------------------------------------------
class QToolButton(QPushButton):
    def setToolButtonStyle(self, s): pass
    def setPopupMode(self, m): pass
    def setAutoRaise(self, b): pass
    def setMenu(self, m): pass
    def setArrowType(self, t): pass
    def setDefaultAction(self, a): pass
    def setIconSize(self, s): pass


class QPlainTextEdit(QTextEdit):
    def setMaximumBlockCount(self, n): pass
    def setUndoRedoEnabled(self, b): pass
    def centerCursor(self): pass
    def appendPlainText(self, t): self.append(t)
    def setPlaceholderText(self, t): self._set("placeholder", t)
    def setLineWrapMode(self, m): pass


class QTextBrowser(QTextEdit):
    def setOpenExternalLinks(self, b): pass
    def setOpenLinks(self, b): pass
    def setSource(self, u): pass


class QShortcut(QObject):
    activated = pyqtSignal()
    activatedAmbiguously = pyqtSignal()

    def __init__(self, *a, **k):
        super().__init__()
        self._seq = a[0] if a else None
    def setContext(self, c): pass
    def setEnabled(self, e): pass
    def setKey(self, k): self._seq = k
    def key(self): return self._seq


class QDialogButtonBox(QWidget):
    _widget_type = "widget"
    accepted = pyqtSignal()
    rejected = pyqtSignal()
    clicked = pyqtSignal(object)

    class ButtonRole(_Enum):
        InvalidRole = -1
        AcceptRole = 0
        RejectRole = 1
        DestructiveRole = 2
        ActionRole = 3
        HelpRole = 4
        YesRole = 5
        NoRole = 6
        ResetRole = 7
        ApplyRole = 8

    class StandardButton(_Enum):
        NoButton = 0
        Ok = 0x00000400
        Save = 0x00000800
        SaveAll = 0x00001000
        Open = 0x00002000
        Yes = 0x00004000
        YesToAll = 0x00008000
        No = 0x00010000
        NoToAll = 0x00020000
        Abort = 0x00040000
        Retry = 0x00080000
        Ignore = 0x00100000
        Close = 0x00200000
        Cancel = 0x00400000
        Discard = 0x00800000
        Help = 0x01000000
        Apply = 0x02000000
        Reset = 0x04000000
        RestoreDefaults = 0x08000000

    _LABELS = {
        0x00000400: ("OK", 0), 0x00000800: ("Save", 0), 0x00001000: ("Save All", 0),
        0x00002000: ("Open", 0), 0x00004000: ("Yes", 5), 0x00008000: ("Yes to All", 5),
        0x00010000: ("No", 6), 0x00020000: ("No to All", 6),
        0x00040000: ("Abort", 1), 0x00080000: ("Retry", 0),
        0x00100000: ("Ignore", 0), 0x00200000: ("Close", 1),
        0x00400000: ("Cancel", 1), 0x00800000: ("Discard", 2),
        0x01000000: ("Help", 4), 0x02000000: ("Apply", 8),
        0x04000000: ("Reset", 7), 0x08000000: ("Restore Defaults", 7),
    }

    def __init__(self, buttons=0, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._layout = QHBoxLayout(self)
        self._buttons = {}
        self._std = {}
        if buttons:
            self.setStandardButtons(buttons)

    def _add(self, btn, role, bit=None):
        self._layout.addWidget(btn)
        self._buttons[role] = btn
        if bit is not None:
            self._std[bit] = btn

        def handler(_checked=False, b=btn):
            self.clicked.emit(b)
            if role in (0, 5, 8):
                self.accepted.emit()
            elif role in (1, 2, 6):
                self.rejected.emit()
        btn.clicked.connect(handler)
        _send({"t": "tree", "root": self.to_json()})
        return btn

    def setStandardButtons(self, buttons):
        buttons = int(buttons)
        for bit, (label, role) in self._LABELS.items():
            if buttons & bit:
                self._add(QPushButton(label), role, bit)

    def addButton(self, *args):
        if len(args) == 2:
            first, role = args
            btn = first if isinstance(first, QPushButton) else QPushButton(str(first))
            bit = None
            for b, (label, r) in self._LABELS.items():
                if r == role:
                    bit = b
                    break
            return self._add(btn, role, bit)
        return None

    def button(self, which):
        if which in self._buttons:
            return self._buttons[which]
        if which in self._std:
            return self._std[which]
        if which in self._LABELS:
            label, role = self._LABELS[which]
            return self._add(QPushButton(label), role, which)
        return None

    def setOrientation(self, o): pass
    def setCenterButtons(self, b): pass


class QInputDialog(QWidget):
    accepted = pyqtSignal()

    @staticmethod
    def getText(parent, title, label, mode=None, text="", *a, **k):
        _send({"t": "message", "title": title, "text": label, "kind": "input"})
        return (text, True)

    @staticmethod
    def getMultiLineText(parent, title, label, text="", *a, **k):
        _send({"t": "message", "title": title, "text": label, "kind": "input"})
        return (text, True)

    @staticmethod
    def getDouble(parent, title, label, value=0.0, *a, **k):
        return (value, True)

    @staticmethod
    def getInt(parent, title, label, value=0, *a, **k):
        return (value, True)

    @staticmethod
    def getItem(parent, title, label, items, current=0, editable=True, *a, **k):
        return (items[current] if items else "", True)

    def exec(self):
        return 0


class QProgressDialog(QWidget):
    canceled = pyqtSignal()

    def __init__(self, *a, **k):
        super().__init__()
        self._label = QLabel("")
        self._bar = QProgressBar()
        self._layout = QVBoxLayout(self)
        self._layout.addWidget(self._label)
        self._layout.addWidget(self._bar)
        if len(a) >= 2 and isinstance(a[0], str):
            self._label.setText(a[0])
        self.setVisible(False)

    def setLabelText(self, t): self._label.setText(t)
    def setValue(self, v):
        self._bar.setValue(v)
        if v >= self._bar.maximum():
            self.setVisible(False)
    def setRange(self, a, b): self._bar.setRange(a, b)
    def setMinimumDuration(self, n): pass
    def setCancelButtonText(self, t): pass
    def setWindowModality(self, m): pass
    def setAutoClose(self, b): pass
    def setAutoReset(self, b): pass
    def wasCanceled(self): return False
    def show(self):
        super().show()
    def close(self):
        super().close()


# ---------------------------------------------------------------------------
# item views (rendered as simple tables / trees)
# ---------------------------------------------------------------------------
class QTreeWidgetItem:
    def __init__(self, *args):
        self._texts = {}
        self._children = []
        self._expanded = True
        self._checked = None
        self._data = {}
        self._parent = None
        if args and isinstance(args[0], (list, tuple)):
            for i, v in enumerate(args[0]):
                self._texts[i] = str(v)
        elif args and isinstance(args[0], QTreeWidgetItem):
            self._parent = args[0]
        if len(args) >= 2 and isinstance(args[1], (list, tuple)):
            for i, v in enumerate(args[1]):
                self._texts[i] = str(v)
    def setText(self, col, text): self._texts[col] = str(text)
    def text(self, col): return self._texts.get(col, "")
    def addChild(self, child):
        child._parent = self
        self._children.append(child)
    def childCount(self): return len(self._children)
    def child(self, i): return self._children[i] if i < len(self._children) else None
    def takeChild(self, i): return self._children.pop(i)
    def setExpanded(self, b): self._expanded = bool(b)
    def isExpanded(self): return self._expanded
    def setCheckState(self, col, state): self._checked = (state == 2)
    def checkState(self, col): return 2 if self._checked else 0
    def setData(self, col, role, value): self._data[(col, role)] = value
    def data(self, col, role): return self._data.get((col, role))
    def parent(self): return self._parent
    def setSelected(self, b): pass
    def setFlags(self, f): pass
    def setIcon(self, *a): pass
    def to_json(self):
        return {"type": "treeitem",
                "props": {"text": [self._texts.get(i, "") for i in range(max(self._texts) + 1)] if self._texts else [],
                          "expanded": self._expanded,
                          "checked": self._checked},
                "children": [c.to_json() for c in self._children]}


class QTreeWidget(QWidget):
    _widget_type = "tree"
    itemClicked = pyqtSignal(object, int)
    itemSelectionChanged = pyqtSignal()
    itemChanged = pyqtSignal(object, int)

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._items = []
        self._columns = []
        self._header = QHeaderView()
        self._set("columns", [], send=False)

    def setHeaderLabels(self, labels):
        self._columns = [str(x) for x in labels]
        self._set("columns", self._columns)
    def setColumnCount(self, n):
        if n > len(self._columns):
            self._columns += [""] * (n - len(self._columns))
    def columnCount(self): return len(self._columns)
    def header(self): return self._header
    def addTopLevelItem(self, item):
        self._items.append(item)
        self._refresh()
    def addTopLevelItems(self, items):
        self._items.extend(items)
        self._refresh()
    def insertTopLevelItem(self, i, item):
        self._items.insert(i, item)
        self._refresh()
    def topLevelItem(self, i): return self._items[i] if i < len(self._items) else None
    def topLevelItemCount(self): return len(self._items)
    def clear(self):
        self._items = []
        self._refresh()
    def currentItem(self):
        for i in self._items:
            return i
        return None
    def selectedItems(self): return []
    def expandAll(self): pass
    def collapseAll(self): pass
    def setAlternatingRowColors(self, b): pass
    def setRootIsDecorated(self, b): pass
    def setSortingEnabled(self, b): pass
    def setSelectionMode(self, m): pass
    def setSelectionBehavior(self, b): pass
    def _refresh(self):
        self._set("items", [i.to_json() for i in self._items])
        _send({"t": "tree", "root": self.to_json()})


class QTableWidgetItem:
    def __init__(self, *args):
        self._text = str(args[0]) if args else ""
        self._data = {}
    def setText(self, t): self._text = str(t)
    def text(self): return self._text
    def setData(self, role, v): self._data[role] = v
    def data(self, role): return self._data.get(role)
    def setFlags(self, f): pass
    def setBackground(self, b): pass
    def setForeground(self, b): pass
    def setIcon(self, i): pass
    def setCheckState(self, s): pass
    def setTextAlignment(self, a): pass


class QTableWidget(QWidget):
    _widget_type = "table"
    itemClicked = pyqtSignal(object)
    itemSelectionChanged = pyqtSignal()
    cellClicked = pyqtSignal(int, int)
    cellChanged = pyqtSignal(int, int)

    def __init__(self, rows=0, cols=0, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._rows = []
        self._headers = []
        self._header = QHeaderView()
        self._vheader = QHeaderView()
        self.setRowCount(rows)
        self.setColumnCount(cols)

    def setRowCount(self, n):
        while len(self._rows) < n:
            self._rows.append([])
        del self._rows[n:]
        self._refresh()
    def rowCount(self): return len(self._rows)
    def setColumnCount(self, n):
        while len(self._headers) < n:
            self._headers.append("")
        del self._headers[n:]
    def columnCount(self): return len(self._headers)
    def setHorizontalHeaderLabels(self, labels):
        self._headers = [str(x) for x in labels]
        self._set("headers", self._headers)
    def setVerticalHeaderLabels(self, labels): pass
    def horizontalHeader(self): return self._header
    def verticalHeader(self): return self._vheader
    def setItem(self, r, c, item):
        while len(self._rows) <= r:
            self._rows.append([])
        row = self._rows[r]
        while len(row) <= c:
            row.append(None)
        row[c] = item
        self._refresh()
    def item(self, r, c):
        try:
            return self._rows[r][c]
        except IndexError:
            return None
    def setCellWidget(self, r, c, w):
        self.setItem(r, c, QTableWidgetItem(""))
    def clearContents(self):
        self._rows = []
        self._refresh()
    def clear(self):
        self._rows = []
        self._headers = []
        self._refresh()
    def selectRow(self, r): pass
    def resizeColumnsToContents(self): pass
    def resizeRowsToContents(self): pass
    def setAlternatingRowColors(self, b): pass
    def setSelectionBehavior(self, b): pass
    def setSelectionMode(self, m): pass
    def setEditTriggers(self, t): pass
    def _refresh(self):
        rows = []
        for row in self._rows:
            rows.append([it.text() if it is not None else "" for it in row])
        self._set("rows", rows)
        self._set("headers", self._headers)
        _send({"t": "tree", "root": self.to_json()})


class QTableView(QWidget):
    _widget_type = "table"

    def setModel(self, m): pass
    def setSortingEnabled(self, b): pass
    def horizontalHeader(self): return QHeaderView()
    def verticalHeader(self): return QHeaderView()
    def setSelectionBehavior(self, b): pass
    def setSelectionMode(self, m): pass
    def setAlternatingRowColors(self, b): pass
    def resizeColumnsToContents(self): pass
    def setColumnWidth(self, *a): pass


class QTreeView(QWidget):
    _widget_type = "tree"

    def setModel(self, m): pass
    def header(self): return QHeaderView()
    def setRootIsDecorated(self, b): pass
    def expandAll(self): pass
    def setAlternatingRowColors(self, b): pass
    def setSortingEnabled(self, b): pass


class QListWidgetItem:
    def __init__(self, text=""):
        self._text = str(text)
    def setText(self, t): self._text = str(t)
    def text(self): return self._text
    def setData(self, role, v): self._d = v
    def setFlags(self, f): pass
    def setCheckState(self, s): pass


class QAbstractItemModel(QObject):
    dataChanged = pyqtSignal(object, object)
    layoutChanged = pyqtSignal()
    rowsInserted = pyqtSignal(int, int)
    rowsRemoved = pyqtSignal(int, int)
    columnsInserted = pyqtSignal(int, int)
    columnsRemoved = pyqtSignal(int, int)
    modelReset = pyqtSignal()
    modelAboutToBeReset = pyqtSignal()
    layoutAboutToBeChanged = pyqtSignal()

    def beginResetModel(self): pass
    def endResetModel(self): self.modelReset.emit()
    def beginInsertRows(self, *a): pass
    def endInsertRows(self): self.rowsInserted.emit(0, 0)
    def beginRemoveRows(self, *a): pass
    def endRemoveRows(self): self.rowsRemoved.emit(0, 0)
    def rowCount(self, parent=None): return 0
    def columnCount(self, parent=None): return 0
    def headerData(self, *a): return None
    def data(self, *a): return None
    def index(self, *a): return QModelIndex()
    def parent(self, *a): return QModelIndex()


class QAbstractTableModel(QAbstractItemModel):
    pass


class QAbstractListModel(QAbstractItemModel):
    pass


class QSortFilterProxyModel(QAbstractItemModel):
    def setSourceModel(self, m): pass
    def setFilterFixedString(self, s): pass
    def setFilterCaseSensitivity(self, c): pass
    def invalidateFilter(self): pass


class QModelIndex(QObject):
    def __init__(self, *a):
        super().__init__()
    def row(self): return 0
    def column(self): return 0
    def parent(self): return QModelIndex()
    def isValid(self): return False
    def data(self, role=0): return None
    def internalPointer(self): return None


class QFileSystemModel(QAbstractItemModel):
    def setRootPath(self, p): return QModelIndex()
    def setFilter(self, f): pass
    def setNameFilters(self, f): pass
    def setReadOnly(self, b): pass


class QStyledItemDelegate(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
    def paint(self, *a): pass
    def sizeHint(self, *a): return QSize(100, 24)
    def createEditor(self, *a): return None
    def setEditorData(self, *a): pass
    def setModelData(self, *a): pass


class QStyleOption(QObject):
    def __init__(self, *a):
        super().__init__()
        self.rect = QRect()
        self.state = 0


class QStyleOptionGraphicsItem(QStyleOption):
    pass


class QStyleOptionSlider(QStyleOption):
    pass


class QStyleOptionSpinBox(QStyleOption):
    pass


# ---------------------------------------------------------------------------
# graphics scene items
# ---------------------------------------------------------------------------
class QGraphicsObject(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._id = next(_ids)
    def setPos(self, *a): pass
    def setZValue(self, z): pass
    def setFlag(self, *a): pass
    def update(self, *a): pass
    def boundingRect(self): return QRectF()
    def paint(self, *a): pass


class QGraphicsEllipseItem(QGraphicsItem):
    def __init__(self, *a):
        super().__init__()
        self._args = a
    def setRect(self, *a): pass
    def setBrush(self, *a): pass
    def setPen(self, *a): pass


class QGraphicsRectItem(QGraphicsEllipseItem):
    pass


class QGraphicsLineItem(QGraphicsEllipseItem):
    def setLine(self, *a): pass


class QGraphicsPathItem(QGraphicsEllipseItem):
    def setPath(self, *a): pass


class QGraphicsSimpleTextItem(QGraphicsEllipseItem):
    def setText(self, t): self._t = t


class QPainterPathStroker(QObject):
    def setWidth(self, w): pass
    def createStroke(self, p): return p


class QLinearGradient:
    def __init__(self, *a): self._stops = []
    def setColorAt(self, p, c): self._stops.append((p, c))
    def setStart(self, *a): pass
    def setFinalStop(self, *a): pass


class QRadialGradient(QLinearGradient):
    pass


class QConicalGradient(QLinearGradient):
    pass


# ---------------------------------------------------------------------------
# misc widgets / dialogs
# ---------------------------------------------------------------------------
class QUndoCommand(QObject):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
    def redo(self): pass
    def undo(self): pass

    def setText(self, t): pass


class QUndoStack(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._commands = []
    def push(self, cmd):
        self._commands.append(cmd)
        try:
            cmd.redo()
        except Exception:
            pass
    def undo(self):
        if self._commands:
            self._commands.pop().undo()
    def redo(self):
        if self._commands:
            self._commands[-1].redo()
    def canUndo(self): return bool(self._commands)
    def canRedo(self): return False
    def clear(self): self._commands = []
    def setUndoLimit(self, n): pass
    def createUndoAction(self, *a): return None


class QFontComboBox(QComboBox):
    def setCurrentFont(self, f): pass
    def currentFont(self): return QFont()


class QDockWidget(QWidget):
    def __init__(self, title="", parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set("title", str(title), send=False)
    def setWidget(self, w): self._layout = w
    def widget(self): return self._layout
    def setAllowedAreas(self, a): pass
    def setFeatures(self, f): pass
    def setFloating(self, b): pass


class QStatusBar(QWidget):
    _widget_type = "label"

    def showMessage(self, msg, timeout=0): self._set("text", str(msg))
    def clearMessage(self): self._set("text", "")
    def addPermanentWidget(self, *a): pass
    def addWidget(self, *a): pass
    def setSizeGripEnabled(self, b): pass


class QTabBar(QWidget):
    currentChanged = pyqtSignal(int)

    def addTab(self, text):
        labels = list(self._props.get("tabLabels", []))
        labels.append(str(text))
        self._set("tabLabels", labels)
        return len(labels) - 1
    def setCurrentIndex(self, i): self._set("currentIndex", i)
    def currentIndex(self): return self._props.get("currentIndex", 0)
    def count(self): return len(self._props.get("tabLabels", []))
    def setTabText(self, i, t): pass
    def removeTab(self, i): pass
    def setDrawBase(self, b): pass
    def setExpanding(self, b): pass


class QScrollBar(QWidget):
    _widget_type = "slider"
    valueChanged = pyqtSignal(int)
    rangeChanged = pyqtSignal(int, int)
    sliderMoved = pyqtSignal(int)
    sliderPressed = pyqtSignal()
    sliderReleased = pyqtSignal()
    actionTriggered = pyqtSignal(int)

    def __init__(self, *a, **k):
        parent = k.get("parent")
        if parent is None and a and isinstance(a[-1], QWidget):
            parent = a[-1]
        super().__init__(parent)
        self._set("min", 0, send=False)
        self._set("max", 100, send=False)
        self._set("value", 0, send=False)
        self._vis = False
    def setRange(self, a, b):
        self._set("min", int(a))
        self._set("max", int(b))
        self.rangeChanged.emit(int(a), int(b))
    def minimum(self): return self._props.get("min", 0)
    def maximum(self): return self._props.get("max", 100)
    def setMinimum(self, n): self.setRange(n, self.maximum())
    def setMaximum(self, n): self.setRange(self.minimum(), n)
    def setValue(self, v):
        v = int(v)
        self._set("value", v)
        self.valueChanged.emit(v)
    def value(self): return self._props.get("value", 0)
    def setSliderPosition(self, v):
        self.setValue(v)
        self.sliderMoved.emit(int(v))
    def sliderPosition(self): return self.value()
    def setPageStep(self, n): self._page = n
    def setSingleStep(self, n): self._single = n
    def pageStep(self): return getattr(self, "_page", 10)
    def singleStep(self): return getattr(self, "_single", 1)
    def setVisible(self, v):
        self._vis = bool(v)
    def isVisible(self): return self._vis
    def show(self): self._vis = True
    def hide(self): self._vis = False
    def triggerAction(self, a): pass
    def sizeHint(self): return QSize(12, 100)
    def setOrientation(self, o): self._orientation = o


class QVariantAnimation(QObject):
    valueChanged = pyqtSignal(object)
    finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
    def setStartValue(self, v): self._start = v
    def setEndValue(self, v): self._end = v
    def setDuration(self, d): pass
    def setEasingCurve(self, c): pass
    def start(self): pass
    def stop(self): pass


class QImageReader(QObject):
    def __init__(self, *a):
        super().__init__()
        self._file = str(a[0]) if a else ""
    def setFileName(self, p): self._file = p
    def fileName(self): return self._file
    def canRead(self): return False
    def read(self): return QImage()
    def setScaledSize(self, s): pass
    def setAutoTransform(self, b): pass

    @staticmethod
    def setAllocationLimit(mb): QImageReader._allocation_limit = mb
    @staticmethod
    def allocationLimit(): return getattr(QImageReader, "_allocation_limit", 0)
    @staticmethod
    def supportedImageFormats(): return []
    @staticmethod
    def imageFormat(path):
        class _F(_Enum):
            def format(self): return ""
            def name(self): return b""
        return _F()


class QDesktopServices:
    @staticmethod
    def openUrl(url):
        _send({"t": "openurl", "url": str(url)})
        return True

    @staticmethod
    def setUrlHandler(*a): pass


class QGuiApplication(QApplication):
    @staticmethod
    def primaryScreen():
        return _NoOp()

    @staticmethod
    def screens():
        return []


class QWebEngineView(QWidget):
    def setHtml(self, h): pass
    def setUrl(self, u): pass
    def load(self, u): pass
    def page(self): return _NoOp()


class QSvgRenderer(QObject):
    def __init__(self, *a):
        super().__init__()
    def isValid(self): return False
    def load(self, *a): return False
    def render(self, *a): pass
    def defaultSize(self): return QSize()


class QDoubleValidator(QObject):
    def __init__(self, *a):
        super().__init__()
    def setRange(self, *a): pass
    def setDecimals(self, n): pass
    def setNotation(self, n): pass


class QIntValidator(QDoubleValidator):
    pass


class QRegularExpressionValidator(QDoubleValidator):
    pass
