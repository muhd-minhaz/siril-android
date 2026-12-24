"""Additional PyQt6 compatibility classes used by Siril community scripts.

Everything here is imported into ``_shim`` (see the end of that module) so the
public surface matches what scripts import at module level. Widgets that only
need to exist are either lightweight value objects or no-op subclasses; the
ones the renderer understands reuse the existing widget types.
"""
import datetime as _datetime
import os as _os
import tempfile as _tempfile

from ._shim import (
    QWidget, QLayout, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QCheckBox, QLineEdit, QTextEdit, QComboBox, QSpinBox,
    QDoubleSpinBox, QSlider, QProgressBar, QGroupBox, QObject, QFont,
    QColor, QImage, QPixmap, QIcon, QDialog, Qt, _Enum, _EnumVal, _NoOp,
    pyqtSignal, _send, _ids, _widgets, _drain_events, _server_port,
    QListWidget, QGraphicsItem, QEvent, QCloseEvent, QTabWidget, QApplication,
    QMainWindow, QMouseEvent, QWheelEvent, Signal,
)

PYQT_VERSION_STR = "6.7.0"
QT_VERSION_STR = "6.7.0"
PYQT_VERSION = 0x060700


class _QVersionNumber:
    def __init__(self, parts=(6, 7, 0)):
        self._parts = tuple(parts)

    def segments(self):
        return self._parts

    def majorVersion(self): return self._parts[0]
    def minorVersion(self): return self._parts[1]
    def microVersion(self): return self._parts[2]

    def toString(self):
        return ".".join(str(p) for p in self._parts)

    def isNull(self):
        return not any(self._parts)


class QLibraryInfo:
    """Qt build/paths probe used by matplotlib and a few scripts."""

    class LibraryPath(_Enum):
        PrefixPath = 0
        DocumentationPath = 1
        HeadersPath = 2
        LibrariesPath = 3
        LibraryExecutablesPath = 4
        BinariesPath = 5
        PluginsPath = 6
        QmlImportsPath = 7
        Qml2ImportsPath = 7
        ArchDataPath = 8
        DataPath = 9
        TranslationsPath = 10
        ExamplesPath = 11
        TestsPath = 12
        SettingsPath = 13

    @staticmethod
    def version():
        return _QVersionNumber((6, 7, 0))

    @staticmethod
    def build():
        return "Qt 6.7.0 (shim)"

    @staticmethod
    def location(path):
        return ""

    @staticmethod
    def path(path):
        return ""

    @staticmethod
    def isDebugBuild():
        return False

    @staticmethod
    def libraryPaths():
        return []

    @staticmethod
    def setLibraryPaths(paths):
        return None


def pyqtSlot(*args, **kwargs):
    if (len(args) == 1 and callable(args[0]) and not kwargs
            and not isinstance(args[0], type)):
        return args[0]

    def wrap(fn):
        return fn
    return wrap


def pyqtProperty(*args, **kwargs):
    if (len(args) == 1 and callable(args[0]) and not kwargs
            and not isinstance(args[0], type)):
        return property(args[0])

    def wrap(fn):
        return property(fn)
    return wrap


# PySide6 spells the same decorators as classes; scripts decorate slots and
# properties with @Slot(...) / @Property(...), so expose real decorators
# instead of the generic tolerant stubs.
Slot = pyqtSlot
Property = pyqtProperty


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


class QMargins:
    def __init__(self, l=0, t=0, r=None, b=None):
        self._l, self._t = int(l), int(t)
        self._r = self._l if r is None else int(r)
        self._b = self._t if b is None else int(b)
    def left(self): return self._l
    def top(self): return self._t
    def right(self): return self._r
    def bottom(self): return self._b
    def setLeft(self, v): self._l = int(v)
    def setTop(self, v): self._t = int(v)
    def setRight(self, v): self._r = int(v)
    def setBottom(self, v): self._b = int(v)
    def isNull(self): return not (self._l or self._t or self._r or self._b)
    def __iter__(self):
        return iter((self._l, self._t, self._r, self._b))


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


class QPalette:
    class ColorGroup(_Enum):
        Active = 0
        Disabled = 1
        Inactive = 2
        Normal = 0
        All = 3

    class ColorRole(_Enum):
        WindowText = 0
        Button = 1
        Light = 2
        Midlight = 3
        Dark = 4
        Mid = 5
        Text = 6
        BrightText = 7
        ButtonText = 8
        Base = 9
        Window = 10
        Shadow = 11
        Highlight = 12
        HighlightedText = 13
        Link = 14
        LinkVisited = 15
        AlternateBase = 16
        NoRole = 17
        ToolTipBase = 18
        ToolTipText = 19
        PlaceholderText = 20
        Accent = 21

    def __init__(self, *a):
        self._colors = {}
        if a and isinstance(a[0], QColor):
            self._colors[(int(self.ColorGroup.Active), int(self.ColorRole.Window))] = a[0]

    @staticmethod
    def _role(r):
        return int(r.value()) if hasattr(r, 'value') and callable(getattr(r, 'value')) else (
            int(r) if isinstance(r, int) else 0)

    def setColor(self, *a):
        if len(a) >= 3:
            group = self._role(a[0])
            role = self._role(a[1])
            color = a[2]
        elif len(a) == 2:
            group = int(self.ColorGroup.Active)
            role = self._role(a[0])
            color = a[1]
        else:
            return
        if not isinstance(color, QColor):
            try:
                color = QColor(color)
            except Exception:
                pass
        self._colors[(group, role)] = color

    def color(self, *a):
        if len(a) >= 2:
            key = (self._role(a[0]), self._role(a[1]))
        elif len(a) == 1:
            key = (int(self.ColorGroup.Active), self._role(a[0]))
        else:
            key = (int(self.ColorGroup.Active), int(self.ColorRole.Window))
        c = self._colors.get(key)
        if c is not None:
            return c
        # Fall back to the active group for a missing group-specific entry.
        if key[0] != int(self.ColorGroup.Active):
            c = self._colors.get((int(self.ColorGroup.Active), key[1]))
            if c is not None:
                return c
        return QColor(0, 0, 0, 0)

    def setBrush(self, *a):
        if len(a) >= 2:
            color = a[-1].color() if hasattr(a[-1], 'color') else a[-1]
            self.setColor(*a[:-1], color)

    def resolve(self, *a):
        return self

    def isBrushSet(self, *a):
        return False


class QRawFont:
    def __init__(self, *a): pass


class QOpenGLWidget(QWidget):
    def __init__(self, parent=None, *a, **k):
        super().__init__(parent)


class QActionGroup(QObject):
    triggered = pyqtSignal(object)
    hovered = pyqtSignal(object)
    toggled = pyqtSignal(object, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._actions = []
        self._exclusive = True

    def addAction(self, action):
        if action not in self._actions:
            self._actions.append(action)
        return action

    def removeAction(self, action):
        try:
            self._actions.remove(action)
        except ValueError:
            pass

    def actions(self):
        return list(self._actions)

    def setExclusive(self, b):
        self._exclusive = bool(b)

    def isExclusive(self):
        return self._exclusive

    def setEnabled(self, b):
        for a in self._actions:
            try:
                a.setEnabled(b)
            except Exception:
                pass

    def checkedAction(self):
        for a in self._actions:
            try:
                if a.isChecked():
                    return a
            except Exception:
                pass
        return None


class QFileSystemModel(QObject):
    directoryLoaded = pyqtSignal(str)
    fileInfoChanged = pyqtSignal(object)
    rootPathChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

    def setRootPath(self, path):
        return QModelIndex()

    def rootPath(self):
        return ''

    def index(self, *a):
        return QModelIndex()

    def filePath(self, *a):
        return ''

    def fileName(self, *a):
        return ''

    def isDir(self, *a):
        return False

    def setFilter(self, *a):
        pass

    def setNameFilters(self, *a):
        pass

    def setNameFilterDisables(self, *a):
        pass

    def setReadOnly(self, *a):
        pass


class QShortcut(QObject):
    activated = pyqtSignal()
    activatedAmbiguously = pyqtSignal()

    def __init__(self, *a, **k):
        super().__init__(a[-1] if a and isinstance(a[-1], QObject) else None)
        self._key = a[0] if a else k.get('key')
        self._context = None
        self._enabled = True

    def setKey(self, key):
        self._key = key

    def key(self):
        return self._key

    def setContext(self, ctx):
        self._context = ctx

    def context(self):
        return self._context

    def setEnabled(self, b):
        self._enabled = bool(b)

    def isEnabled(self):
        return self._enabled

    def setAutoRepeat(self, b):
        pass

    def setWhatsThis(self, s):
        pass

    def setShortcut(self, seq):
        self._key = seq


class QUndoCommand:
    def __init__(self, text='', parent=None):
        self._text = str(text)

    def redo(self):
        pass

    def undo(self):
        pass

    def text(self):
        return self._text

    def id(self):
        return -1

    def mergeWith(self, other):
        return False

    def setObsolete(self, b):
        pass


class QUndoStack(QObject):
    canUndoChanged = pyqtSignal(bool)
    canRedoChanged = pyqtSignal(bool)
    undoTextChanged = pyqtSignal(str)
    redoTextChanged = pyqtSignal(str)
    indexChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stack = []
        self._index = 0

    def push(self, cmd):
        del self._stack[self._index:]
        self._stack.append(cmd)
        self._index += 1
        try:
            cmd.redo()
        except Exception:
            pass

    def canUndo(self):
        return self._index > 0

    def canRedo(self):
        return self._index < len(self._stack)

    def undo(self):
        if self._index > 0:
            self._index -= 1
            self._stack[self._index].undo()

    def redo(self):
        if self._index < len(self._stack):
            self._stack[self._index].redo()
            self._index += 1

    def clear(self):
        self._stack = []
        self._index = 0

    def count(self):
        return len(self._stack)

    def index(self):
        return self._index

    def setUndoLimit(self, n):
        pass

    def createUndoAction(self, parent=None, prefix=''):
        return QAction(prefix or 'Undo')

    def createRedoAction(self, parent=None, prefix=''):
        return QAction(prefix or 'Redo')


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
    def width(self, text): return int(len(str(text)) * 7 * max(1, self._font.pointSize()) / 10)
    def horizontalAdvance(self, text): return self.width(text)
    def height(self): return int(self._font.pointSize() * 1.4) + 4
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
        self._tip = ""
    def setText(self, t): self._text = str(t)
    def text(self): return self._text
    def setData(self, role, v): self._data[role] = v
    def data(self, role): return self._data.get(role)
    def setToolTip(self, t): self._tip = str(t)
    def toolTip(self): return self._tip
    def setStatusTip(self, t): self._tip = str(t)
    def setWhatsThis(self, t): pass
    def setSizeHint(self, s): pass
    def setFlags(self, f): pass
    def flags(self): return 0
    def setBackground(self, b): pass
    def background(self): return None
    def setForeground(self, b): pass
    def foreground(self): return None
    def setIcon(self, i): pass
    def setCheckState(self, s): pass
    def checkState(self): return 0
    def setTextAlignment(self, a): pass
    def setFont(self, f): pass
    def clone(self):
        copy = QTableWidgetItem(self._text)
        copy._data = dict(self._data)
        return copy


class _SelectionModel(QObject):
    currentRowChanged = pyqtSignal(object, object)
    currentColumnChanged = pyqtSignal(object, object)
    currentChanged = pyqtSignal(object, object)
    selectionChanged = pyqtSignal(object, object)

    def __init__(self, parent=None):
        super().__init__()
        self._table = parent

    def currentIndex(self):
        return QModelIndex()

    def selectedRows(self, *a):
        return []

    def selectedColumns(self, *a):
        return []

    def selectedIndexes(self):
        return []

    def selectedCells(self):
        return []

    def select(self, *a):
        pass

    def clear(self):
        pass

    def clearSelection(self):
        pass

    def clearCurrentIndex(self):
        pass

    def hasSelection(self):
        return False

    def setCurrentIndex(self, *a):
        pass


class QTableWidget(QWidget):
    _widget_type = "table"
    itemClicked = pyqtSignal(object)
    itemDoubleClicked = pyqtSignal(object)
    itemSelectionChanged = pyqtSignal()
    cellClicked = pyqtSignal(int, int)
    cellDoubleClicked = pyqtSignal(int, int)
    cellChanged = pyqtSignal(int, int)
    cellActivated = pyqtSignal(int, int)
    currentCellChanged = pyqtSignal(int, int, int, int)

    def __init__(self, rows=0, cols=0, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._rows = []
        self._headers = []
        self._header = QHeaderView()
        self._vheader = QHeaderView()
        self._selection_model = _SelectionModel(self)
        self._current_row = 0
        self._current_col = 0
        self.setRowCount(rows)
        self.setColumnCount(cols)

    def selectionModel(self):
        return self._selection_model

    def setSelectionModel(self, model):
        self._selection_model = model

    def currentRow(self):
        return self._current_row

    def currentColumn(self):
        return self._current_col

    def currentItem(self):
        return self.item(self._current_row, self._current_col)

    def setCurrentCell(self, r, c, *a):
        r, c = int(r), int(c)
        old_r, old_c = self._current_row, self._current_col
        self._current_row, self._current_col = r, c
        try:
            self.currentCellChanged.emit(r, c, old_r, old_c)
            self._selection_model.currentRowChanged.emit(r, old_r)
            self._selection_model.currentColumnChanged.emit(c, old_c)
        except Exception:
            pass

    def setCurrentItem(self, item):
        for r, row in enumerate(self._rows):
            for c, it in enumerate(row):
                if it is item:
                    self.setCurrentCell(r, c)
                    return

    def selectedItems(self):
        return []

    def selectedRanges(self):
        return []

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
    clicked = pyqtSignal(object)
    doubleClicked = pyqtSignal(object)
    customContextMenuRequested = pyqtSignal(object)

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._model = None
        self._selection_model = _SelectionModel(self)
        self._header = QHeaderView()
        self._vheader = QHeaderView()

    def setModel(self, m):
        self._model = m

    def model(self):
        return self._model

    def selectionModel(self):
        return self._selection_model

    def setSelectionModel(self, model):
        self._selection_model = model

    def setSortingEnabled(self, b): pass
    def horizontalHeader(self): return self._header
    def verticalHeader(self): return self._vheader
    def setSelectionBehavior(self, b): pass
    def setSelectionMode(self, m): pass
    def setAlternatingRowColors(self, b): pass
    def resizeColumnsToContents(self): pass
    def resizeRowsToContents(self): pass
    def setColumnWidth(self, *a): pass
    def selectRow(self, r): pass
    def scrollTo(self, *a): pass
    def setContextMenuPolicy(self, p): pass


class QRubberBand(QWidget):
    class Shape(_Enum):
        Rectangle = 0
        VerticalLine = 1
        HorizontalLine = 2

    def __init__(self, shape=None, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._shape = shape

    def setGeometry(self, *a):
        if len(a) == 1 and hasattr(a[0], "x"):
            r = a[0]
            self._set("geometry", [int(getattr(r, "x", 0) or 0),
                                   int(getattr(r, "y", 0) or 0),
                                   int(getattr(r, "w", 0) or 0),
                                   int(getattr(r, "h", 0) or 0)])
        elif len(a) == 4:
            self._set("geometry", [int(x) for x in a])

    def shape(self):
        return self._shape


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


class QGraphicsPolygonItem(QGraphicsEllipseItem):
    def setPolygon(self, p): self._polygon = p
    def polygon(self): return getattr(self, "_polygon", None)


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


class QScreen(QObject):
    def __init__(self, *a):
        super().__init__()
        self._w, self._h = 1080, 2400

    def geometry(self):
        return QRect(0, 0, self._w, self._h)

    def availableGeometry(self):
        return QRect(0, 0, self._w, self._h)

    def size(self):
        return QSize(self._w, self._h)

    def availableSize(self):
        return QSize(self._w, self._h)

    def virtualGeometry(self):
        return self.geometry()

    def virtualSize(self):
        return self.size()

    def devicePixelRatio(self):
        return 1.0

    def logicalDotsPerInch(self):
        return 96.0

    def physicalDotsPerInch(self):
        return 96.0

    def refreshRate(self):
        return 60.0

    def name(self):
        return "android"

    def grabWindow(self, *a):
        return QPixmap()


class QGuiApplication(QApplication):
    @staticmethod
    def primaryScreen():
        global _qscreen_singleton
        try:
            return _qscreen_singleton
        except NameError:
            _qscreen_singleton = QScreen()
            return _qscreen_singleton

    @staticmethod
    def screens():
        return [QGuiApplication.primaryScreen()]

    @staticmethod
    def screenAt(point):
        return QGuiApplication.primaryScreen()

    @staticmethod
    def desktopSettingsAware():
        return False


class QWebEngineView(QWidget):
    def setHtml(self, h): pass
    def setUrl(self, u): pass
    def load(self, u): pass
    def page(self): return _NoOp()


class QSinglePointEvent(QMouseEvent):
    def position(self):
        return QPointF()


class QPointerEvent(QSinglePointEvent):
    pass


class QNativeGestureEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QEnterEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QTabletEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QHoverEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QContextMenuEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QInputMethodEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QFocusEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QPaintEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QMoveEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QShowEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QHideEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QActionEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QDragMoveEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QScrollEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QTouchEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QGestureEvent(QEvent):
    def __init__(self, *a):
        super().__init__(0)


class QSvgRenderer(QObject):
    def __init__(self, *a):
        super().__init__()
    def isValid(self): return False
    def load(self, *a): return False
    def render(self, *a): pass
    def defaultSize(self): return QSize()


class QIconEngine(QObject):
    def __init__(self, *a):
        super().__init__()
    def paint(self, *a): pass
    def pixmap(self, *a): return QPixmap()
    def clone(self): return None
    def isNull(self): return True
    def iconName(self): return ""
    def write(self, *a): return False
    def read(self, *a): return False
    def addFile(self, *a): pass
    def addPixmap(self, *a): pass
    def actualSize(self, *a): return QSize(16, 16)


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


# ---------------------------------------------------------------------------
# QtCore value types and application bases used by qtpy / matplotlib / scripts
# ---------------------------------------------------------------------------
# PyQt6 exposes the bound-signal wrapper type as ``pyqtBoundSignal`` and an
# enum decorator as ``pyqtEnum``.  qtpy imports both from PyQt6.QtCore.
pyqtBoundSignal = Signal
pyqtBoundSignal.__name__ = "pyqtBoundSignal"


def pyqtEnum(cls=None):
    """PyQt6's enum-registering decorator; a no-op for the shim."""
    if cls is None:
        return lambda c: c
    return cls


# QCoreApplication sits between QObject and QApplication in Qt.  Qt scripts
# and qtpy patch ``QCoreApplication.exec_`` / ``instance()``; sharing the
# QApplication implementation keeps the two consistent.
QCoreApplication = QApplication


class QTime:
    def __init__(self, *args):
        if len(args) == 1 and isinstance(args[0], _datetime.time):
            t = args[0]
        elif len(args) >= 2:
            h, m = int(args[0]), int(args[1])
            s = int(args[2]) if len(args) > 2 else 0
            ms = int(args[3]) if len(args) > 3 else 0
            t = _datetime.time(h % 24, m % 60, s % 60, ms * 1000)
        else:
            t = _datetime.time(0, 0, 0)
        self._t = t

    @staticmethod
    def currentTime():
        return QTime(_datetime.datetime.now().time())

    @staticmethod
    def fromString(s, fmt=None):
        s = str(s)
        for cand in (s, s.split(".")[0]):
            try:
                return QTime(_datetime.time.fromisoformat(cand))
            except Exception:
                pass
        for pat in ("%H:%M:%S", "%H:%M"):
            try:
                return QTime(_datetime.datetime.strptime(s, pat).time())
            except Exception:
                pass
        return QTime()

    def hour(self): return self._t.hour
    def minute(self): return self._t.minute
    def second(self): return self._t.second
    def msec(self): return self._t.microsecond // 1000
    def isValid(self): return True
    def isNull(self): return False
    def toPyTime(self): return self._t
    def toPython(self): return self._t

    def toString(self, fmt=None):
        if isinstance(fmt, str) and fmt:
            out = fmt
            for tok, rep in (
                ("HH", f"{self._t.hour:02d}"), ("hh", f"{self._t.hour:02d}"),
                ("mm", f"{self._t.minute:02d}"),
                ("ss", f"{self._t.second:02d}"),
                ("zzz", f"{self._t.microsecond // 1000:03d}"),
            ):
                out = out.replace(tok, rep)
            return out
        base = f"{self._t.hour:02d}:{self._t.minute:02d}:{self._t.second:02d}"
        if self._t.microsecond:
            base += f".{self._t.microsecond // 1000:03d}"
        return base

    def addSecs(self, n):
        t = (_datetime.datetime.combine(_datetime.date.today(), self._t)
             + _datetime.timedelta(seconds=int(n))).time()
        return QTime(t)

    def addMSecs(self, n):
        return self.addSecs(int(n) / 1000.0)

    def secsTo(self, other):
        return int((_datetime.datetime.combine(_datetime.date.today(), other._t) -
                    _datetime.datetime.combine(_datetime.date.today(), self._t)).total_seconds())

    def msecsTo(self, other):
        return self.secsTo(other) * 1000

    def __eq__(self, o):
        return isinstance(o, QTime) and self._t == o._t
    def __lt__(self, o):
        return isinstance(o, QTime) and self._t < o._t
    def __hash__(self):
        return hash(self._t)
    def __repr__(self):
        return f"QTime({self.toString()})"


class QDate:
    def __init__(self, *args):
        if len(args) == 1 and isinstance(args[0], _datetime.date):
            d = args[0]
        elif len(args) >= 3:
            d = _datetime.date(int(args[0]), int(args[1]), int(args[2]))
        else:
            d = _datetime.date.today()
        self._d = d

    @staticmethod
    def currentDate():
        return QDate(_datetime.date.today())

    @staticmethod
    def fromString(s, fmt=None):
        s = str(s)
        if isinstance(fmt, str) and fmt:
            pat = (fmt.replace("yyyy", "%Y").replace("MM", "%m")
                      .replace("dd", "%d").replace("M", "%m").replace("d", "%d"))
            try:
                return QDate(_datetime.datetime.strptime(s, pat).date())
            except Exception:
                pass
        try:
            return QDate(_datetime.date.fromisoformat(s[:10]))
        except Exception:
            pass
        for pat in ("%d.%m.%Y", "%m/%d/%Y", "%Y/%m/%d"):
            try:
                return QDate(_datetime.datetime.strptime(s, pat).date())
            except Exception:
                pass
        return QDate()

    def year(self): return self._d.year
    def month(self): return self._d.month
    def day(self): return self._d.day
    def dayOfWeek(self): return self._d.isoweekday()
    def dayOfYear(self): return self._d.timetuple().tm_yday
    def daysInMonth(self):
        import calendar
        return calendar.monthrange(self._d.year, self._d.month)[1]
    def isValid(self): return True
    def isNull(self): return False
    def toPyDate(self): return self._d
    def toPython(self): return self._d

    def toString(self, fmt=None):
        if isinstance(fmt, str) and fmt:
            out = fmt
            for tok, rep in (
                ("yyyy", f"{self._d.year:04d}"), ("yy", f"{self._d.year % 100:02d}"),
                ("MMMM", self._d.strftime("%B")), ("MMM", self._d.strftime("%b")),
                ("MM", f"{self._d.month:02d}"), ("M", str(self._d.month)),
                ("dddd", self._d.strftime("%A")), ("ddd", self._d.strftime("%a")),
                ("dd", f"{self._d.day:02d}"), ("d", str(self._d.day)),
            ):
                out = out.replace(tok, rep)
            return out
        return self._d.isoformat()

    def addDays(self, n): return QDate(self._d + _datetime.timedelta(days=int(n)))
    def addMonths(self, n):
        y = self._d.year + (self._d.month - 1 + int(n)) // 12
        m = (self._d.month - 1 + int(n)) % 12 + 1
        import calendar
        d = min(self._d.day, calendar.monthrange(y, m)[1])
        return QDate(_datetime.date(y, m, d))
    def addYears(self, n):
        y = self._d.year + int(n)
        import calendar
        d = min(self._d.day, calendar.monthrange(y, self._d.month)[1])
        return QDate(_datetime.date(y, self._d.month, d))
    def daysTo(self, other): return (other._d - self._d).days
    def __eq__(self, o):
        return isinstance(o, QDate) and self._d == o._d
    def __lt__(self, o):
        return isinstance(o, QDate) and self._d < o._d
    def __hash__(self):
        return hash(self._d)
    def __repr__(self):
        return f"QDate({self.toString()})"


class QDateTime:
    def __init__(self, *args):
        if len(args) == 1 and isinstance(args[0], _datetime.datetime):
            dt = args[0]
        elif len(args) == 2 and isinstance(args[0], QDate) and isinstance(args[1], QTime):
            dt = _datetime.datetime.combine(args[0]._d, args[1]._t)
        elif len(args) >= 3 and isinstance(args[0], QDate) and isinstance(args[1], QTime):
            dt = _datetime.datetime.combine(args[0]._d, args[1]._t)
        else:
            dt = _datetime.datetime.now()
        self._dt = dt

    @staticmethod
    def currentDateTime():
        return QDateTime(_datetime.datetime.now())

    @staticmethod
    def currentDateTimeUtc():
        return QDateTime(_datetime.datetime.utcnow())

    @staticmethod
    def fromString(s, fmt=None):
        s = str(s)
        try:
            return QDateTime(_datetime.datetime.fromisoformat(s.replace("Z", "+00:00")))
        except Exception:
            pass
        for pat in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d.%m.%Y %H:%M:%S"):
            try:
                return QDateTime(_datetime.datetime.strptime(s, pat))
            except Exception:
                pass
        return QDateTime()

    @staticmethod
    def fromMSecsSinceEpoch(ms):
        return QDateTime(_datetime.datetime.fromtimestamp(int(ms) / 1000.0))

    @staticmethod
    def fromSecsSinceEpoch(s):
        return QDateTime(_datetime.datetime.fromtimestamp(int(s)))

    def date(self): return QDate(self._dt.date())
    def time(self): return QTime(self._dt.time())
    def toPyDateTime(self): return self._dt
    def toPython(self): return self._dt
    def toMSecsSinceEpoch(self): return int(self._dt.timestamp() * 1000)
    def toSecsSinceEpoch(self): return int(self._dt.timestamp())
    def isValid(self): return True
    def isNull(self): return False
    def addSecs(self, n): return QDateTime(self._dt + _datetime.timedelta(seconds=int(n)))
    def addDays(self, n): return QDateTime(self._dt + _datetime.timedelta(days=int(n)))
    def secsTo(self, other): return int((other._dt - self._dt).total_seconds())
    def msecsTo(self, other): return self.secsTo(other) * 1000
    def toString(self, fmt=None):
        if isinstance(fmt, str) and fmt:
            out = fmt
            reps = (
                ("yyyy", f"{self._dt.year:04d}"), ("MM", f"{self._dt.month:02d}"),
                ("dd", f"{self._dt.day:02d}"), ("HH", f"{self._dt.hour:02d}"),
                ("mm", f"{self._dt.minute:02d}"), ("ss", f"{self._dt.second:02d}"),
                ("zzz", f"{self._dt.microsecond // 1000:03d}"),
            )
            for tok, rep in reps:
                out = out.replace(tok, rep)
            return out
        return self._dt.isoformat(sep="T")
    def __eq__(self, o):
        return isinstance(o, QDateTime) and self._dt == o._dt
    def __lt__(self, o):
        return isinstance(o, QDateTime) and self._dt < o._dt
    def __hash__(self):
        return hash(self._dt)
    def __repr__(self):
        return f"QDateTime({self.toString()})"


class QTextStreamManipulator:
    def __init__(self, *args, **kwargs):
        pass
    def exec_(self, *args, **kwargs): return None
    def exec(self, *args, **kwargs): return None


class QStandardPaths:
    class StandardLocation(_Enum):
        DesktopLocation = 0
        DocumentsLocation = 1
        FontsLocation = 2
        ApplicationsLocation = 3
        MusicLocation = 4
        MoviesLocation = 5
        PicturesLocation = 6
        TempLocation = 7
        HomeLocation = 8
        DataLocation = 9
        CacheLocation = 10
        GenericDataLocation = 11
        RuntimeLocation = 12
        ConfigLocation = 13
        DownloadLocation = 14
        GenericCacheLocation = 15
        GenericConfigLocation = 16
        AppDataLocation = 17
        AppLocalDataLocation = 18

    @staticmethod
    def writableLocation(loc):
        if int(loc) in (QStandardPaths.StandardLocation.TempLocation,
                        QStandardPaths.StandardLocation.CacheLocation,
                        QStandardPaths.StandardLocation.GenericCacheLocation):
            return _tempfile.gettempdir()
        return _os.path.expanduser("~")

    @staticmethod
    def standardLocations(loc):
        return [QStandardPaths.writableLocation(loc)]

    @staticmethod
    def locate(loc, name):
        cand = _os.path.join(QStandardPaths.writableLocation(loc), str(name))
        return cand if _os.path.exists(cand) else ""

    @staticmethod
    def findExecutable(name, paths=None):
        return ""

    @staticmethod
    def displayName(loc):
        return str(loc)

    @staticmethod
    def setTestModeEnabled(enabled):
        pass

    @staticmethod
    def isTestModeEnabled():
        return False


class QSizeF:
    def __init__(self, w=0.0, h=0.0):
        if isinstance(w, QSize):
            self._w, self._h = float(w.width()), float(w.height())
        else:
            self._w, self._h = float(w), float(h)
    def width(self): return self._w
    def height(self): return self._h
    def setWidth(self, w): self._w = float(w)
    def setHeight(self, h): self._h = float(h)
    def isEmpty(self): return self._w <= 0 or self._h <= 0
    def isNull(self): return self._w == 0 and self._h == 0
    def isValid(self): return self._w >= 0 and self._h >= 0
    def toSize(self): return QSize(int(self._w), int(self._h))
    def expandedTo(self, other):
        return QSizeF(max(self._w, other._w), max(self._h, other._h))
    def boundedTo(self, other):
        return QSizeF(min(self._w, other._w), min(self._h, other._h))
    def scale(self, *a):
        if len(a) == 2 and isinstance(a[1], int) and not hasattr(a[0], 'width'):
            return None
        return None
    def __eq__(self, o):
        return isinstance(o, QSizeF) and (self._w, self._h) == (o._w, o._h)
    def __repr__(self):
        return f"QSizeF({self._w},{self._h})"


class QPersistentModelIndex:
    def __init__(self, *args):
        self._index = args[0] if args else None
    def isValid(self): return self._index is not None
    def row(self): return getattr(self._index, 'row', lambda: 0)()
    def column(self): return getattr(self._index, 'column', lambda: 0)()
    def data(self, *a): return None


class QVariant:
    def __init__(self, value=None):
        self._value = value
    def value(self): return self._value
    def toString(self): return str(self._value) if self._value is not None else ""
    def toInt(self):
        try:
            return int(self._value)
        except Exception:
            return 0
    def toFloat(self):
        try:
            return float(self._value)
        except Exception:
            return 0.0
    def toBool(self): return bool(self._value)
    def isNull(self): return self._value is None
    def isValid(self): return self._value is not None


class QTextOption:
    class WrapMode(_Enum):
        NoWrap = 0
        WordWrap = 1
        ManualWrap = 2
        WrapAnywhere = 3
        WrapAtWordBoundaryOrAnywhere = 4

    def __init__(self, *args):
        self._wrap = 0
        self._align = 0
        self._tab = 80.0
    def setWrapMode(self, m): self._wrap = m
    def wrapMode(self): return self._wrap
    def setAlignment(self, a): self._align = a
    def alignment(self): return self._align
    def setTabStopDistance(self, d): self._tab = float(d)
    def tabStopDistance(self): return self._tab
    def setUseDesignMetrics(self, b): pass
    def useDesignMetrics(self): return False
    def setTextDirection(self, d): pass


class QPrintPreviewWidget(QWidget):
    def __init__(self, *a, **k):
        super().__init__()
    def print_(self, *a, **k): return None
    def print(self, *a, **k): return None


class QPrintDialog(QDialog):
    def exec(self, *a, **k): return 0
    def exec_(self, *a, **k): return 0


class QPageSetupDialog(QDialog):
    def exec(self, *a, **k): return 0
    def exec_(self, *a, **k): return 0


class QPrintPreviewDialog(QDialog):
    def exec(self, *a, **k): return 0
    def exec_(self, *a, **k): return 0


class QPrinter(QObject):
    class OutputFormat(_Enum):
        NativeFormat = 0
        PdfFormat = 1
        PostScriptFormat = 2

    class PrinterMode(_Enum):
        ScreenResolution = 0
        HighResolution = 1

    def __init__(self, *a, **k):
        super().__init__()

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()


class QAbstractPrintDialog(QDialog):
    class PrintDialogOption(_Enum):
        None_ = 0


class QPrinterInfo:
    def __init__(self, *a, **k):
        pass
    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()
    @staticmethod
    def availablePrinters():
        return []
    @staticmethod
    def defaultPrinter():
        return QPrinterInfo()


# ---------------------------------------------------------------------------
# Tolerant stub classes for names the shim does not model yet.  The Qt
# submodules install a module-level __getattr__ so ``from PyQt6.QtX import
# QSomething`` keeps working instead of raising ImportError during qtpy /
# library probing.
# ---------------------------------------------------------------------------
class _StubMeta(type):
    def __getattr__(cls, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _EnumVal(0)


class _QtStub(metaclass=_StubMeta):
    def __init__(self, *args, **kwargs):
        pass
    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()
    def __call__(self, *args, **kwargs):
        return None
    def __bool__(self):
        return False
    def __iter__(self):
        return iter(())


_stub_classes = {}


def _install_module_getattr(mod_globals):
    def __getattr__(name):
        if name.startswith('_'):
            raise AttributeError(name)
        cls = _stub_classes.get(name)
        if cls is None:
            cls = _StubMeta(name, (_QtStub,), {})
            _stub_classes[name] = cls
        mod_globals[name] = cls
        return cls
    return __getattr__


for _opengl_name in (
    "QOpenGLBuffer", "QOpenGLContext", "QOpenGLContextGroup",
    "QOpenGLDebugLogger", "QOpenGLDebugMessage", "QOpenGLFramebufferObject",
    "QOpenGLFramebufferObjectFormat", "QOpenGLPixelTransferOptions",
    "QOpenGLShader", "QOpenGLShaderProgram", "QOpenGLTexture",
    "QOpenGLTextureBlitter", "QOpenGLVersionProfile",
    "QOpenGLVertexArrayObject", "QOpenGLWindow",
):
    globals()[_opengl_name] = _StubMeta(_opengl_name, (_QtStub,), {})
del _opengl_name
