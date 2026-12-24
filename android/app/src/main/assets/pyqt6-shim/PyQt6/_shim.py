"""Minimal PyQt6 compatibility shim for Siril Android.

Implements the Qt Widgets API subset used by Siril community scripts and
forwards the widget tree / changes to the Android app over a localhost JSON
socket. The app renders the tree with Compose (docked panel or Activity) and
sends user events back here.
"""
import os
import json
import socket
import threading
import itertools
import queue
import time
import re as _re
import html as _html
import struct
import zlib

_ids = itertools.count(1)
_img_seq = itertools.count(1)
_conn = None
_lock = threading.Lock()
_events = {}
_widgets = {}
_app = None
_server_port = int(os.getenv('SIRIL_QT_PORT', '0'))
_pending = queue.Queue()
_toplevel = []
_acks = {}
_file_results = {}


def _send(obj):
    global _conn
    if not _server_port:
        return
    with _lock:
        try:
            if _conn is None:
                _conn = socket.create_connection(('127.0.0.1', _server_port), timeout=3)
                # The reader blocks for the lifetime of the script; a connect
                # timeout would otherwise kill it after a few idle seconds.
                _conn.settimeout(None)
                threading.Thread(target=_reader, daemon=True).start()
            _conn.sendall((json.dumps(obj) + '\n').encode('utf-8'))
        except Exception:
            _conn = None


def _reader():
    global _conn
    buf = b''
    while True:
        try:
            chunk = _conn.recv(65536)
            if not chunk:
                break
            buf += chunk
            while b'\n' in buf:
                line, buf = buf.split(b'\n', 1)
                if not line:
                    continue
                # Slots run on the thread that called exec()/processEvents(),
                # like Qt's main thread, so scripts never see widget updates
                # from the socket thread.
                _pending.put(json.loads(line.decode('utf-8')))
        except Exception:
            break
    _conn = None


def _drain_events():
    while True:
        try:
            msg = _pending.get_nowait()
        except queue.Empty:
            return
        if msg.get('t') == 'filedialog_result':
            rid = msg.get('requestId')
            _file_results[rid] = msg.get('paths') or []
            ev = _acks.get(rid)
            if ev is not None:
                ev.set()
            continue
        wid = msg.get('id')
        if msg.get('e') == 'accepted' and wid in _acks:
            _acks[wid].set()
            return
        cb = _events.get((wid, msg.get('e')))
        if cb:
            cb(msg.get('value'))
        else:
            dispatch(wid, msg.get('e'), msg.get('value'))


def _window_count():
    n = 0
    for w in _toplevel:
        if w._props.get('visible', True):
            n += 1
    return n



def dispatch(widget_id, event, value):
    """Generic Qt-signal dispatch for a UI event arriving from Compose."""
    w = _widgets.get(widget_id)
    if w is None:
        return
    if event == 'clicked':
        checked = bool(value)
        if isinstance(w, QCheckBox):
            w.setChecked(checked)
            w.clicked.emit(checked)
        elif hasattr(w, 'setChecked') and w._props.get('checkable'):
            w.setChecked(checked)
            w.clicked.emit(checked)
            w.toggled.emit(checked)
        else:
            w.clicked.emit(checked)
    elif event == 'toggled':
        if hasattr(w, 'setChecked'):
            w.setChecked(bool(value))
        if hasattr(w, 'toggled'):
            w.toggled.emit(bool(value))
        if hasattr(w, 'stateChanged'):
            w.stateChanged.emit(2 if value else 0)
    elif event == 'close':
        w.close()
    elif event == 'valueChanged':
        if hasattr(w, 'setValue'):
            w.setValue(value)
        if hasattr(w, 'valueChanged'):
            w.valueChanged.emit(value)
    elif event == 'currentIndexChanged':
        if hasattr(w, 'setCurrentIndex'):
            w.setCurrentIndex(int(value))
    elif event == 'currentTextChanged':
        if hasattr(w, 'setCurrentText'):
            w.setCurrentText(value)
    elif event == 'textChanged':
        if hasattr(w, 'setText'):
            w.setText(value)
        if hasattr(w, 'textChanged'):
            w.textChanged.emit(value)
    elif event in ('pressed', 'released'):
        sig = getattr(w, event, None)
        if sig is not None:
            sig.emit()
    elif event == 'returnPressed':
        sig = getattr(w, 'returnPressed', None)
        if sig is not None:
            sig.emit()


class Signal:
    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)
        return slot

    def disconnect(self, slot=None):
        if slot is None:
            self._slots = []
        elif slot in self._slots:
            self._slots.remove(slot)

    def emit(self, *args):
        for slot in list(self._slots):
            try:
                slot(*args)
            except TypeError:
                # Qt signals carry the checked/int argument; many slots take
                # none, so retry without it.
                try:
                    slot()
                except Exception:
                    pass
            except Exception:
                pass


def pyqtSignal(*args, **kwargs):
    class _Descriptor:
        def __set_name__(self, owner, name):
            self.name = name

        def __get__(self, obj, owner=None):
            if obj is None:
                return self
            key = ('sig', self.name)
            if not hasattr(obj, '_signals'):
                obj._signals = {}
            if key not in obj._signals:
                obj._signals[key] = Signal()
            return obj._signals[key]

    return _Descriptor()


class _NoOp:
    """Silent stand-in for Qt APIs a script calls but the shim doesn't model."""
    def __call__(self, *a, **k): return None
    def connect(self, *a, **k): return None
    def disconnect(self, *a, **k): return None
    def emit(self, *a, **k): return None
    def __getattr__(self, name): return _NoOp()
    def __bool__(self): return False


_style_singleton = None
_screen_singleton = None


class _Screen:
    """Primary display stand-in used for centring windows.

    The renderer draws in dp, so a nominal 1080x2400 desktop is enough; scripts
    only use it to compute a centre point, not to lay out content.
    """
    def __init__(self, w=1080, h=2400):
        self._w, self._h = w, h

    def geometry(self): return QRect(0, 0, self._w, self._h)
    def availableGeometry(self): return QRect(0, 0, self._w, self._h)
    def size(self): return QSize(self._w, self._h)
    def availableSize(self): return QSize(self._w, self._h)
    def virtualGeometry(self): return self.geometry()
    def logicalDotsPerInch(self): return 96.0
    def physicalDotsPerInch(self): return 96.0
    def devicePixelRatio(self): return 1.0
    def refreshRate(self): return 60.0
    def name(self): return 'android'
    def grabWindow(self, *a): return QPixmap()


def _primary_screen():
    global _screen_singleton
    if _screen_singleton is None:
        try:
            _screen_singleton = _Screen()
        except Exception:
            _screen_singleton = _NoOp()
    return _screen_singleton


class _ModelIndex:
    """Minimal QModelIndex so item-view model callbacks keep working."""
    def __init__(self, row=0, col=0, valid=True, model=None):
        self._row, self._col = int(row), int(col)
        self._valid = bool(valid)
        self._model = model

    def row(self): return self._row
    def column(self): return self._col
    def isValid(self): return self._valid
    def data(self, role=0):
        if self._model is not None:
            return self._model.data(self, role)
        return None
    def sibling(self, row, col): return _ModelIndex(row, col, True, self._model)
    def parent(self): return _ModelIndex(0, 0, False, self._model)
    def internalPointer(self): return None


class _ItemModel:
    """Model exposed by the simple item widgets (QListWidget etc.)."""
    rowsInserted = pyqtSignal(int, int)
    rowsRemoved = pyqtSignal(int, int)
    columnsInserted = pyqtSignal(int, int)
    columnsRemoved = pyqtSignal(int, int)
    dataChanged = pyqtSignal(object, object)
    layoutChanged = pyqtSignal()
    modelReset = pyqtSignal()

    def __init__(self, owner):
        self._signals = {}
        self._owner = owner

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()

    def rowCount(self, parent=None): return self._owner.count()
    def columnCount(self, parent=None): return 1

    def index(self, row, col=0, parent=None):
        return _ModelIndex(row, col, 0 <= int(row) < self.rowCount(), self)

    def data(self, index, role=0):
        try:
            item = self._owner.item(index.row())
        except Exception:
            return None
        if item is None:
            return None
        getter = getattr(item, 'data', None)
        if callable(getter):
            try:
                return getter(role)
            except Exception:
                return None
        return item

    def item(self, row, col=0):
        return self._owner.item(row)

    # Qt's model-reset iterator API; harmless no-ops here.
    def beginResetModel(self): pass
    def endResetModel(self): self.modelReset.emit()


def _make_scrollbar(parent):
    try:
        bar = QScrollBar()
        # Internal helper object: not part of the rendered widget tree.
        bar._props['visible'] = False
        return bar
    except Exception:
        return _NoOp()


def _make_list_item(text):
    """Real QListWidgetItem (defined in _compat) with a text fallback."""
    try:
        return QListWidgetItem(str(text))
    except Exception:
        return _FallbackListItem(str(text))


class _FallbackListItem:
    def __init__(self, text=''):
        self._text = str(text)
    def text(self): return self._text
    def setText(self, t): self._text = str(t)
    def data(self, role=0): return self._text
    def setData(self, *a): pass


class _CompatMeta(type):
    """Make class-level enum namespaces permissive.

    Scripts use ``QMessageBox.Icon.Warning``, ``QFileDialog.DialogCode.Accepted``
    and similar nested enums. Those namespaces are not worth enumerating in
    full: any missing class attribute resolves to an int-like ``_EnumVal`` so
    further member lookups and bitwise combinations keep working.
    """
    def __getattr__(cls, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return _EnumVal(0)


class QObject(metaclass=_CompatMeta):
    def __init__(self, parent=None):
        self._parent = parent
        self._object_name = ''
        self._signals = {}
        self._signal_names = []

    def setObjectName(self, name):
        self._object_name = name

    def objectName(self):
        return self._object_name

    def parent(self):
        return self._parent

    def setParent(self, parent):
        self._parent = parent

    def moveToThread(self, thread):
        self.__dict__['_thread'] = thread

    def thread(self):
        return self.__dict__.get('_thread')

    def deleteLater(self):
        pass

    def property(self, name):
        return getattr(self, name, None)

    def setProperty(self, name, value):
        setattr(self, name, value)

    def findChild(self, typ, name=''):
        for w in getattr(self, '_all_widgets', lambda: [])():
            if isinstance(w, typ) and (not name or w.objectName() == name):
                return w
        return None

    def findChildren(self, typ, name=''):
        return [w for w in getattr(self, '_all_widgets', lambda: [])()
                if isinstance(w, typ) and (not name or w.objectName() == name)]

    def __getattr__(self, name):
        # Qt exposes a very wide API surface. Unknown instance methods become
        # silent no-ops so a script keeps running instead of dying inside an
        # unrelated helper (paint helpers, clipboard, accessibility...).
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()


class QThread(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread = None
        self._running = False

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            # Qt emits started() from the new thread before run(); worker
            # objects moved onto the thread run from this signal.
            self.started.emit()
            self.run()
        finally:
            self._running = False
            self.finished.emit()

    def run(self):
        pass

    def quit(self):
        self._running = False

    def exit(self, returnCode=0):
        self._running = False

    def wait(self, ms=None):
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=(ms / 1000.0) if ms else None)

    def isRunning(self):
        return self._running

    def isFinished(self):
        return not self._running

    @staticmethod
    def msleep(ms):
        time.sleep(ms / 1000.0)

    @staticmethod
    def usleep(us):
        time.sleep(us / 1000000.0)

    @staticmethod
    def sleep(sec):
        time.sleep(sec)

    @staticmethod
    def currentThread():
        return threading.current_thread()

    finished = pyqtSignal()
    started = pyqtSignal()


class QTimer(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._t = None
        self.interval = 0
        self._single = False

    def setInterval(self, ms):
        self.interval = ms

    def interval(self):
        return self.interval

    def setSingleShot(self, b):
        self._single = bool(b)

    def isSingleShot(self):
        return self._single

    def start(self, ms=None):
        if ms is not None:
            self.interval = ms
        self.stop()
        self._t = threading.Timer(max(0.001, self.interval / 1000.0), self._fire)
        self._t.daemon = True
        self._t.start()

    def _fire(self):
        if self._t is None:
            return
        if self._single:
            self._t = None
        self.timeout.emit()
        if self._t is not None:
            self.start()

    def stop(self):
        if self._t:
            self._t.cancel()
            self._t = None

    def isActive(self):
        return self._t is not None

    timeout = pyqtSignal()

    @staticmethod
    def singleShot(ms, callback):
        t = threading.Timer(max(0.001, ms / 1000.0), callback)
        t.daemon = True
        t.start()
        return t


class QSettings:
    def __init__(self, *args, **kwargs):
        path = os.getenv('SIRIL_SHM_DIR', '/data/local/tmp')
        self._file = os.path.join(path, 'pyqt-settings.json')
        self._data = {}
        try:
            with open(self._file) as f:
                self._data = json.load(f)
        except Exception:
            pass

    def setValue(self, k, v):
        self._data[k] = v
        try:
            with open(self._file, 'w') as f:
                json.dump(self._data, f)
        except Exception:
            pass

    def value(self, k, default=None, typ=None, type=None):
        return self._data.get(k, default)

    def contains(self, k):
        return k in self._data

    def sync(self):
        pass


class QPointF:
    def __init__(self, x=0, y=0):
        self.x = x
        self.y = y

    def setX(self, x): self.x = x
    def setY(self, y): self.y = y


class _EnumVal(int):
    """Int-like value that tolerates further attribute access.

    Scripts reach nested Qt enums (``QStyle.StandardPixmap.SP_FileIcon``) whose
    intermediate names we do not enumerate. Returning an int subclass keeps the
    value JSON-serialisable and usable wherever Qt expects a number, while
    chained lookups keep working.
    """
    @property
    def value(self):
        return int(self)

    @property
    def name(self):
        return str(int(self))

    def __call__(self, value=0, *args):
        """Allow ``Qt.SomeEnum.Member(...)``-style enum constructors.

        PyQt6 enums are callable (``Qt.ToolBarArea(val)``) and matplotlib's Qt
        backend uses that form. Unknown enum namespaces resolve to _EnumVal,
        so making it callable keeps those expressions working.
        """
        if isinstance(value, int):
            return _EnumVal(int(value))
        try:
            return _EnumVal(int(value))
        except Exception:
            return _EnumVal(0)

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _EnumVal(0)


class _EnumMeta(type):
    def __new__(mcls, name, bases, ns):
        # PyQt6 enum members are not plain ints: they expose ``.value`` and
        # ``__members__``. Wrap integer constants so code such as matplotlib's
        # qt_compat (operator.attrgetter("value")) works against the shim.
        for key, val in list(ns.items()):
            if not key.startswith('_') and type(val) is int:
                ns[key] = _EnumVal(val)
        return super().__new__(mcls, name, bases, ns)

    def __call__(cls, value=0, *args, **kwargs):
        # Enum classes are callable in PyQt6 (Qt.AlignmentFlag(1)). Classes
        # with real behaviour (QKeySequence, QPalette, ...) define __init__ and
        # keep normal construction.
        if cls.__dict__.get('__init__') is not None:
            return super().__call__(value, *args, **kwargs)
        try:
            return _EnumVal(int(value))
        except Exception:
            return _EnumVal(0)

    def __getattr__(cls, name):
        return _EnumVal(0)


class _Enum(metaclass=_EnumMeta):
    pass


class Qt(metaclass=_CompatMeta):
    class AlignmentFlag(_Enum):
        AlignLeft = 1
        AlignRight = 2
        AlignCenter = 4
        AlignHCenter = 8
        AlignVCenter = 16
        AlignTop = 32
        AlignBottom = 64

    class PenStyle(_Enum):
        NoPen = 0
        SolidLine = 1
        DashLine = 2
        DotLine = 3

    class BrushStyle(_Enum):
        NoBrush = 0
        SolidPattern = 1

    class ItemDataRole(_Enum):
        DisplayRole = 0
        UserRole = 256

    class CursorShape(_Enum):
        ArrowCursor = 0
        PointingHandCursor = 1
        SizeAllCursor = 2

    class ScrollBarPolicy(_Enum):
        ScrollBarAsNeeded = 0
        ScrollBarAlwaysOff = 1
        ScrollBarAlwaysOn = 2

    class WindowType(_Enum):
        Widget = 0
        Window = 1
        Dialog = 2
        Sheet = 4
        Drawer = 8
        Popup = 16
        Tool = 32
        ToolTip = 64
        SplashScreen = 128
        Desktop = 256
        SubWindow = 512
        ForeignWindow = 1024
        CoverWindow = 2048
        WindowStaysOnTopHint = 0x00040000
        WindowStaysOnBottomHint = 0x04000000
        WindowTitleHint = 0x00001000
        WindowSystemMenuHint = 0x00002000
        WindowMinimizeButtonHint = 0x00004000
        WindowMaximizeButtonHint = 0x00008000
        WindowCloseButtonHint = 0x08000000
        WindowContextHelpButtonHint = 0x00010000
        WindowMinMaxButtonsHint = 0x0000C000
        WindowShadeButtonHint = 0x00020000
        CustomizeWindowHint = 0x02000000
        FramelessWindowHint = 0x00000800
        NoDropShadowWindowHint = 0x40000000

    class WindowState(_Enum):
        WindowNoState = 0
        WindowMinimized = 1
        WindowMaximized = 2
        WindowFullScreen = 4
        WindowActive = 8

    class TextInteractionFlag(_Enum):
        NoTextInteraction = 0
        TextSelectableByMouse = 1
        TextSelectableByKeyboard = 2
        LinksAccessibleByMouse = 4
        LinksAccessibleByKeyboard = 8
        TextEditable = 16
        TextEditorInteraction = 19
        TextBrowserInteraction = 13

    class TextFormat(_Enum):
        PlainText = 0
        RichText = 1
        AutoText = 2
        MarkdownText = 3

    class TextElideMode(_Enum):
        ElideNone = 0
        ElideLeft = 1
        ElideMiddle = 2
        ElideRight = 3

    class TextFlag(_Enum):
        TextSingleLine = 0x0100
        TextDontClip = 0x0200
        TextExpandTabs = 0x0400
        TextShowMnemonic = 0x0800
        TextWordWrap = 0x1000
        TextWrapAnywhere = 0x2000
        TextDontPrint = 0x4000
        TextHideMnemonic = 0x8000
        TextJustificationForced = 0x10000
        TextForceLeftToRight = 0x20000
        TextForceRightToLeft = 0x40000

    class FocusPolicy(_Enum):
        NoFocus = 0
        TabFocus = 1
        ClickFocus = 2
        StrongFocus = 11
        WheelFocus = 15

    class ItemFlag(_Enum):
        NoItemFlags = 0
        ItemIsSelectable = 1
        ItemIsEditable = 2
        ItemIsDragEnabled = 4
        ItemIsDropEnabled = 8
        ItemIsUserCheckable = 16
        ItemIsEnabled = 32
        ItemIsAutoTristate = 64
        ItemIsTristate = 64
        ItemNeverHasChildren = 128
        ItemIsUserTristate = 256

    class CheckState(_Enum):
        Unchecked = 0
        PartiallyChecked = 1
        Checked = 2

    class Orientation(_Enum):
        Horizontal = 1
        Vertical = 2

    class AspectRatioMode(_Enum):
        IgnoreAspectRatio = 0
        KeepAspectRatio = 1
        KeepAspectRatioByExpanding = 2

    class TransformationMode(_Enum):
        FastTransformation = 0
        SmoothTransformation = 1

    class GlobalColor(_Enum):
        color0 = 0
        color1 = 1
        black = 2
        white = 3
        darkGray = 4
        gray = 5
        lightGray = 6
        red = 7
        green = 8
        blue = 9
        cyan = 10
        magenta = 11
        yellow = 12
        darkRed = 13
        darkGreen = 14
        darkBlue = 15
        darkCyan = 16
        darkMagenta = 17
        darkYellow = 18
        transparent = 19

    class MouseButton(_Enum):
        LeftButton = 1
        RightButton = 2

    class KeyboardModifier(_Enum):
        ControlModifier = 1
        ShiftModifier = 2

    class EventType(_Enum):
        MouseButtonPress = 2
        MouseButtonRelease = 3
        MouseMove = 5
        Wheel = 31

    @staticmethod
    def __getattr__(name):
        return 0


class QSizePolicy:
    class Policy(_Enum):
        Fixed = 0
        Minimum = 1
        Maximum = 4
        Preferred = 5
        MinimumExpanding = 3
        Expanding = 7
        Ignored = 13

    class ControlType(_Enum):
        DefaultType = 1
        ButtonBox = 2
        CheckBox = 3
        ComboBox = 4
        Frame = 5
        GroupBox = 6
        Label = 7
        Line = 8
        LineEdit = 9
        PushButton = 10
        RadioButton = 11
        Slider = 12
        SpinBox = 13
        TabWidget = 14
        ToolButton = 15

    def __init__(self, *a):
        self._h = QSizePolicy.Policy.Preferred
        self._v = QSizePolicy.Policy.Preferred
    def setHorizontalPolicy(self, p): self._h = p
    def setVerticalPolicy(self, p): self._v = p
    def horizontalPolicy(self): return self._h
    def verticalPolicy(self): return self._v
    def setHeightForWidth(self, b): pass
    def setWidthForHeight(self, b): pass


class QTextCursor:
    class MoveOperation(_Enum):
        NoMove = 0
        Start = 1
        Up = 2
        Down = 3
        Left = 4
        Right = 5
        End = 6
        StartOfLine = 7
        EndOfLine = 8
        StartOfBlock = 9
        EndOfBlock = 10
        PreviousBlock = 11
        NextBlock = 12
        PreviousWord = 13
        NextWord = 14

    class SelectionType(_Enum):
        WordUnderCursor = 0
        BlockUnderCursor = 1
        LineUnderCursor = 2
        Document = 3

    def __init__(self, *a):
        self._pos = 0
    def movePosition(self, op, mode=None, n=1): return True
    def position(self): return self._pos
    def setPosition(self, p): self._pos = p
    def select(self, t): pass
    def clearSelection(self): pass
    def insertText(self, t): pass
    def insertBlock(self): pass
    def atEnd(self): return True
    def atStart(self): return False


class QColor:
    _NAMED = {
        'transparent': (0, 0, 0, 0), 'black': (0, 0, 0), 'white': (255, 255, 255),
        'red': (255, 0, 0), 'green': (0, 128, 0), 'blue': (0, 0, 255),
        'yellow': (255, 255, 0), 'cyan': (0, 255, 255), 'magenta': (255, 0, 255),
        'gray': (128, 128, 128), 'grey': (128, 128, 128),
        'lightgray': (211, 211, 211), 'lightgrey': (211, 211, 211),
        'darkgray': (169, 169, 169), 'darkgrey': (169, 169, 169),
        'orange': (255, 165, 0), 'purple': (128, 0, 128),
    }

    def __init__(self, *args):
        if len(args) >= 3:
            self.r, self.g, self.b = int(args[0]), int(args[1]), int(args[2])
            self.a = int(args[3]) if len(args) > 3 else 255
        elif len(args) == 1 and isinstance(args[0], QColor):
            self.r, self.g, self.b, self.a = args[0].r, args[0].g, args[0].b, args[0].a
        elif len(args) == 1 and isinstance(args[0], str):
            raw = args[0].strip()
            low = raw.lower()
            if low in self._NAMED:
                vals = self._NAMED[low]
                self.r, self.g, self.b = vals[:3]
                self.a = vals[3] if len(vals) > 3 else 255
            else:
                s = raw.lstrip('#')
                try:
                    if len(s) == 3:
                        self.r = int(s[0] * 2, 16); self.g = int(s[1] * 2, 16); self.b = int(s[2] * 2, 16)
                        self.a = 255
                    else:
                        self.r = int(s[0:2], 16); self.g = int(s[2:4], 16); self.b = int(s[4:6], 16)
                        self.a = int(s[6:8], 16) if len(s) >= 8 else 255
                except Exception:
                    self.r = self.g = self.b = self.a = 255
        else:
            self.r = self.g = self.b = self.a = 255

    @classmethod
    def fromHsvF(cls, h=0.0, s=0.0, v=0.0, a=1.0):
        import colorsys
        r, g, b = colorsys.hsv_to_rgb(float(h) % 1.0, max(0.0, min(1.0, float(s))),
                                       max(0.0, min(1.0, float(v))))
        return cls(int(round(r * 255)), int(round(g * 255)), int(round(b * 255)),
                   int(round(max(0.0, min(1.0, float(a))) * 255)))

    @classmethod
    def fromRgbF(cls, r=0.0, g=0.0, b=0.0, a=1.0):
        return cls(int(round(float(r) * 255)), int(round(float(g) * 255)),
                   int(round(float(b) * 255)), int(round(float(a) * 255)))

    def setAlpha(self, a): self.a = a
    def alpha(self): return self.a
    def alphaF(self): return self.a / 255.0
    def red(self): return self.r
    def green(self): return self.g
    def blue(self): return self.b
    def redF(self): return self.r / 255.0
    def greenF(self): return self.g / 255.0
    def blueF(self): return self.b / 255.0
    def setRed(self, v): self.r = int(v)
    def setGreen(self, v): self.g = int(v)
    def setBlue(self, v): self.b = int(v)
    def setRgb(self, r, g, b, a=255): self.r, self.g, self.b, self.a = int(r), int(g), int(b), int(a)
    def value(self): return max(self.r, self.g, self.b)
    def valueF(self): return self.value() / 255.0
    def getHsvF(self):
        import colorsys
        h, s, v = colorsys.rgb_to_hsv(self.r / 255.0, self.g / 255.0, self.b / 255.0)
        return (h, s, v, self.a / 255.0)
    def lighter(self, factor=150):
        f = max(1, int(factor))
        return QColor(min(255, self.r * f // 100), min(255, self.g * f // 100),
                      min(255, self.b * f // 100), self.a)
    def darker(self, factor=200):
        f = max(1, int(factor))
        return QColor(self.r * 100 // f, self.g * 100 // f, self.b * 100 // f, self.a)
    def name(self): return '#%02x%02x%02x' % (self.r, self.g, self.b)
    def isValid(self): return True


class QBrush:
    def __init__(self, color=None, style=None):
        self.color = color or QColor(0, 0, 0)
        self.style = style or Qt.BrushStyle.SolidPattern

    def setColor(self, c): self.color = c
    def color(self): return self.color


class QPen:
    def __init__(self, color=None, width=1, style=None):
        self.color = color or QColor(0, 0, 0)
        self.width = width
        self.style = style if style is not None else Qt.PenStyle.SolidLine

    def setColor(self, c): self.color = c
    def setWidth(self, w): self.width = w
    def setStyle(self, s): self.style = s
    def color(self): return self.color
    def width(self): return self.width


class QPainterPath:
    def __init__(self):
        self.ops = []

    def moveTo(self, x, y): self.ops.append(['M', x, y])
    def lineTo(self, x, y): self.ops.append(['L', x, y])
    def closeSubpath(self): self.ops.append(['Z'])
    def quadTo(self, cx, cy, x, y): self.ops.append(['Q', cx, cy, x, y])
    def cubicTo(self, x1, y1, x2, y2, x3, y3): self.ops.append(['C', x1, y1, x2, y2, x3, y3])
    def addRect(self, x, y, w, h):
        self.ops += [['M', x, y], ['L', x + w, y], ['L', x + w, y + h], ['L', x, y + h], ['Z']]

    def addPolygon(self, pts, close=True):
        for i, p in enumerate(pts):
            (self.moveTo if i == 0 else self.lineTo)(p.x(), p.y())
        if close:
            self.closeSubpath()

    def addEllipse(self, *a): pass
    def addRoundedRect(self, *a): pass
    def addText(self, *a): pass
    def addPath(self, *a): pass
    def connectPath(self, *a): pass
    def translate(self, *a): pass
    def elementCount(self): return 0
    def elementAt(self, *a): return None
    def isEmpty(self): return not self.ops
    def boundingRect(self): return QRectF(0, 0, 0, 0)
    def contains(self, *a): return False
    def intersects(self, *a): return False
    def to_json(self): return self.ops

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()


class QImage:
    class Format(_Enum):
        Format_Invalid = 0
        Format_Mono = 1
        Format_MonoLSB = 2
        Format_Indexed8 = 3
        Format_RGB32 = 4
        Format_ARGB32 = 5
        Format_ARGB32_Premultiplied = 6
        Format_RGB888 = 13
        Format_RGBA8888 = 17
        Format_Grayscale8 = 24
        Format_Grayscale16 = 25
        Format_RGBA64 = 26
        Format_RGBA64_Premultiplied = 27

    class AspectRatioMode(_Enum):
        IgnoreAspectRatio = 0
        KeepAspectRatio = 1
        KeepAspectRatioByExpanding = 2

    class Transformation(_Enum):
        FastTransformation = 0
        SmoothTransformation = 1

    def __init__(self, *args, **kwargs):
        # Two Qt constructor families are used by community scripts:
        #   QImage(width, height, format)
        #   QImage(buffer, width, height, bytesPerLine, format)
        # Treating the buffer form as (width, height) used to make width()
        # return the memoryview itself.
        self.data = None
        self.w = 1
        self.h = 1
        self.bpl = 0
        self.fmt = 13
        self.ops = []
        self._flipH = False
        self._flipV = False
        if not args:
            return
        first = args[0]
        if isinstance(first, int):
            self.w = int(first)
            if len(args) > 1 and isinstance(args[1], int):
                self.h = int(args[1])
            return
        self.data = first
        if len(args) > 1 and isinstance(args[1], int):
            self.w = int(args[1])
        if len(args) > 2 and isinstance(args[2], int):
            self.h = int(args[2])
        if len(args) > 3 and isinstance(args[3], int):
            self.bpl = int(args[3])
        if len(args) > 4 and isinstance(args[4], int):
            self.fmt = int(args[4])

    @staticmethod
    def fromData(data, fmt=None):
        q = QImage()
        q.data = data
        return q

    def loadFromData(self, data, fmt=None):
        self.data = data
        return True
    def load(self, path): return True
    def save(self, path, *a): return False
    def fill(self, c): self.ops = []
    def width(self): return self.w
    def height(self): return self.h
    def size(self): return QSize(self.w, self.h)
    def rect(self): return QRect(0, 0, self.w, self.h)
    def isNull(self): return False
    def copy(self, *a):
        n = QImage()
        n.data = self.data
        n.w, n.h, n.bpl, n.fmt = self.w, self.h, self.bpl, self.fmt
        n.ops = list(self.ops)
        n._flipH, n._flipV = self._flipH, self._flipV
        return n
    def flipped(self, orientation):
        # Qt::Orientation bitmask: Horizontal=1 mirrors X, Vertical=2 Y.
        n = self.copy()
        try:
            o = int(orientation)
        except Exception:
            o = 0
        if o & 1:
            n._flipH = not n._flipH
        if o & 2:
            n._flipV = not n._flipV
        return n
    def scaled(self, w, h, *a):
        if isinstance(w, QSize):
            w, h = w.width(), w.height()
        aw, ah = max(1, self.w), max(1, self.h)
        try:
            mode = int(a[0]) if a else 0
        except Exception:
            mode = 0
        if mode == 1:
            s = min(w / aw, h / ah)
        elif mode == 2:
            s = max(w / aw, h / ah)
        else:
            s = None
        n = QImage(w if s is None else max(1, int(aw * s)),
                   h if s is None else max(1, int(ah * s)))
        n.data = self.data
        n.bpl = self.bpl
        n.fmt = self.fmt
        n._flipH, n._flipV = self._flipH, self._flipV
        return n
    def mirrored(self, horizontal=False, vertical=False):
        flags = (1 if horizontal else 0) | (2 if vertical else 0)
        return self.flipped(flags)
    def convertToFormat(self, *a): return self
    def bytesPerLine(self):
        if isinstance(self.data, (bytes, bytearray, memoryview)) and self.h:
            return len(self.data) // self.h
        return 3 * self.w
    def depth(self): return 32
    def setPixelColor(self, *a): pass
    def pixelColor(self, *a): return QColor(0, 0, 0)
    def pixel(self, *a): return 0
    def setPixel(self, *a): pass
    def constBits(self): return b""
    def bits(self): return b""


class QPixmap:
    def __init__(self, *args):
        self._fill = None
        self.image = QImage(1, 1)
        if not args:
            return
        a0 = args[0]
        if isinstance(a0, QPixmap):
            self.image = a0.image
            self._fill = a0._fill
        elif isinstance(a0, QImage):
            self.image = a0
        elif isinstance(a0, int):
            h = args[1] if len(args) > 1 and isinstance(args[1], int) else 1
            self.image = QImage(a0, h)
        # A path string only records the source; nothing is decoded because
        # the Compose renderer draws pixmaps from the embedded QImage buffer.

    @staticmethod
    def fromImage(img, *a):
        p = QPixmap()
        p.image = img if isinstance(img, QImage) else QImage(1, 1)
        return p

    def load(self, path): return True
    def loadFromData(self, data, fmt=None): return True
    def isNull(self): return False
    def width(self): return self.image.w
    def height(self): return self.image.h
    def size(self): return QSize(self.image.w, self.image.h)
    def rect(self): return QRect(0, 0, self.image.w, self.image.h)
    def devicePixelRatio(self): return 1.0
    def setDevicePixelRatio(self, r): pass
    def fill(self, color=None): self._fill = color
    def copy(self, *a): return QPixmap.fromImage(self.image)
    def toImage(self): return self.image
    def scaled(self, w, h, *a):
        if isinstance(w, QSize):
            w, h = w.width(), w.height()
        if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
            return QPixmap.fromImage(self.image.scaled(w, h, *a))
        return QPixmap.fromImage(self.image)


def _png_chunk(tag, payload):
    return (struct.pack('>I', len(payload)) + tag + payload +
            struct.pack('>I', zlib.crc32(tag + payload) & 0xffffffff))


def _qimage_to_png(img, uid=0, max_side=1100):
    """Encode a shim QImage (raw buffer) as a PNG file next to the socket.

    The socket protocol is line-based JSON; pushing a raw preview through it
    would stall the UI on every slider move. Writing a PNG into SIRIL_SHM_DIR
    and sending only its path keeps updates small, and the Compose renderer can
    decode the file directly.
    """
    try:
        import numpy as np
    except Exception:
        return None
    w = int(getattr(img, 'w', 0) or 0)
    h = int(getattr(img, 'h', 0) or 0)
    data = getattr(img, 'data', None)
    if not data or w < 1 or h < 1 or w * h > 200_000_000:
        return None
    fmt = int(getattr(img, 'fmt', 13) or 13)
    bpl = int(getattr(img, 'bpl', 0) or 0)
    ch = {13: 3, 17: 4, 4: 4, 5: 4, 6: 4, 24: 1, 25: 2}.get(fmt, 3)
    if bpl <= 0:
        bpl = w * ch
    try:
        mv = memoryview(data)
        need = bpl * h
        if getattr(mv, 'nbytes', len(mv)) < need:
            return None
        buf = np.frombuffer(mv, dtype=np.uint8, count=need).reshape(h, bpl)
        if bpl == w * ch:
            arr = buf.reshape(h, w, ch)
        else:
            arr = buf[:, :w * ch].reshape(h, w, ch)
    except Exception:
        return None
    try:
        if fmt == 13:
            pass
        elif fmt == 17:
            arr = arr[:, :, :3]
        elif fmt in (4, 5, 6):
            arr = arr[:, :, 2::-1]
        elif fmt == 24:
            arr = np.repeat(arr, 3, axis=2)
        elif fmt == 25:
            a = np.ascontiguousarray(arr).view(np.uint16).reshape(h, w)
            arr = np.repeat(((a >> 8) & 0xFF).astype(np.uint8)[:, :, None], 3, axis=2)
        else:
            return None
        if getattr(img, '_flipH', False):
            arr = arr[:, ::-1]
        if getattr(img, '_flipV', False):
            arr = arr[::-1, :]
        step = max(1, -(-max(w, h) // max_side))
        if step > 1:
            arr = arr[::step, ::step]
        arr = np.ascontiguousarray(arr, dtype=np.uint8)
        hh, ww = arr.shape[:2]
        raw = bytearray()
        for y in range(hh):
            raw.append(0)
            raw += arr[y].tobytes()
        comp = zlib.compress(bytes(raw), 1)
        ihdr = struct.pack('>IIBBBBB', ww, hh, 8, 2, 0, 0, 0)
        png = (b'\x89PNG\r\n\x1a\n' + _png_chunk(b'IHDR', ihdr) +
               _png_chunk(b'IDAT', comp) + _png_chunk(b'IEND', b''))
        shm = os.environ.get('SIRIL_SHM_DIR') or '/data/user/0/org.siril.android/files/shm'
        os.makedirs(shm, exist_ok=True)
        path = os.path.join(shm, 'qtimg_%d.png' % int(uid or 0))
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(png)
        os.replace(tmp, path)
        return path
    except Exception:
        return None


def _painter_color_name(obj):
    try:
        c = obj.color() if hasattr(obj, 'color') else obj
        if hasattr(c, 'name'):
            return c.name()
    except Exception:
        pass
    return '#000000'


class QPainter:
    class RenderHint(_Enum):
        Antialiasing = 1
        TextAntialiasing = 2
        SmoothPixmapTransform = 4
        HighQualityAntialiasing = 8

    class CompositionMode(_Enum):
        SourceOver = 0
        SrcOver = 0
        Copy = 1
        Multiply = 2

    def __init__(self, device=None):
        self.device = device
        self.ops = []
        self.pen = QPen()
        self.brush = QBrush()

    def setRenderHint(self, *a): pass
    def setPen(self, pen):
        if isinstance(pen, QColor):
            self.pen = QPen(pen)
        else:
            self.pen = pen
    def setBrush(self, brush):
        if isinstance(brush, QColor):
            try:
                self.brush = QBrush(brush)
            except Exception:
                self.brush = brush
        else:
            self.brush = brush
    def pen(self): return self.pen
    def brush(self): return self.brush

    @staticmethod
    def _rect_args(a):
        if len(a) == 1:
            r = a[0]
            if hasattr(r, 'x') and callable(r.x):
                return (r.x(), r.y(), r.width(), r.height())
            if all(hasattr(r, n) for n in ('x', 'y', 'w', 'h')):
                return (r.x, r.y, r.w, r.h)
        if len(a) == 2:
            r = a[0]
            if hasattr(r, 'x') and callable(r.x):
                return (r.x(), r.y(), a[1].x() - r.x(), a[1].y() - r.y())
        if len(a) >= 4:
            return (a[0], a[1], a[2], a[3])
        return None

    def drawRect(self, *a):
        rc = self._rect_args(a)
        if rc is None:
            return
        x, y, w, h = rc
        self.ops.append(['rect', x, y, w, h,
                         _painter_color_name(self.pen),
                         _painter_color_name(self.brush)])
    def drawLine(self, *a):
        if len(a) == 2:
            try:
                x1, y1 = a[0].x(), a[0].y()
                x2, y2 = a[1].x(), a[1].y()
            except Exception:
                return
        elif len(a) >= 4:
            x1, y1, x2, y2 = a[0], a[1], a[2], a[3]
        else:
            return
        width = getattr(self.pen, 'width', lambda: 1)()
        self.ops.append(['line', x1, y1, x2, y2,
                         _painter_color_name(self.pen), width])
    def drawText(self, *a):
        text = ''
        x = y = 0
        color = _painter_color_name(self.pen)
        if len(a) >= 3 and isinstance(a[-1], str):
            text = a[-1]
            if hasattr(a[0], 'x') and callable(a[0].x):
                try:
                    x, y = a[0].x(), a[0].y()
                except Exception:
                    x = y = 0
            elif len(a) >= 3:
                x, y = a[0], a[1]
            if len(a) >= 4 and hasattr(a[2], 'name'):
                color = a[2].name()
        elif len(a) >= 3:
            # (x, y, text) where text is not str (rare)
            x, y, text = a[0], a[1], str(a[2])
        elif len(a) == 2:
            text = str(a[1])
            try:
                x, y = a[0].x(), a[0].y()
            except Exception:
                pass
        self.ops.append(['text', x, y, str(text), color])
    def drawPath(self, path):
        try:
            ops = path.to_json()
        except Exception:
            return
        self.ops.append(['path', ops, _painter_color_name(self.pen),
                         _painter_color_name(self.brush),
                         getattr(self.pen, 'style', 1),
                         getattr(self.pen, 'width', 1)])
    def drawPixmap(self, *a): pass
    def drawImage(self, *a): pass
    def drawEllipse(self, *a): pass
    def drawPolygon(self, *a): pass
    def drawPolyline(self, *a): pass
    def drawArc(self, *a): pass
    def drawRoundedRect(self, *a): pass
    def drawConvexPolygon(self, *a): pass
    def fillRect(self, *a): pass
    def fillPath(self, *a): pass
    def translate(self, *a): pass
    def scale(self, *a): pass
    def rotate(self, *a): pass
    def shear(self, *a): pass
    def save(self): pass
    def restore(self): pass
    def setTransform(self, *a): pass
    def resetTransform(self): pass
    def setClipRect(self, *a): pass
    def setClipPath(self, *a): pass
    def setRenderHints(self, *a): pass
    def setOpacity(self, *a): pass
    def setCompositionMode(self, *a): pass
    def setBackground(self, *a): pass
    def begin(self, *a): return True
    def isActive(self): return True
    def end(self): pass

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()

    def flush(self):
        if self.device is not None:
            self.device._painter_ops = list(self.ops)
            _send({'t': 'draw', 'id': getattr(self.device, '_id', 0), 'ops': self.ops})


class QEvent:
    class Type(_Enum):
        None_ = 0
        Timer = 1
        MouseButtonPress = 2
        MouseButtonRelease = 3
        MouseButtonDblClick = 4
        MouseMove = 5
        KeyPress = 6
        KeyRelease = 7
        FocusIn = 8
        FocusOut = 9
        Enter = 10
        Leave = 11
        Paint = 12
        Move = 13
        Resize = 14
        Create = 15
        Destroy = 16
        Show = 17
        Hide = 18
        Close = 19
        Quit = 20
        ParentChange = 21
        WindowActivate = 24
        WindowDeactivate = 25
        ShowToParent = 26
        HideToParent = 27
        Wheel = 31
        WindowTitleChange = 33
        ToolTip = 110
        StatusTip = 111
        WhatsThis = 112
        ShortcutOverride = 51
        DragEnter = 60
        DragMove = 61
        DragLeave = 62
        Drop = 63
        ContextMenu = 82
        HoverEnter = 127
        HoverMove = 129
        HoverLeave = 128
        Polish = 75
        PolishRequest = 74
        UpdateRequest = 77
        ApplicationActivate = 121
        ApplicationDeactivate = 122
        User = 1000

    def __init__(self, typ=0):
        self._type = typ

    def type(self): return self._type
    def accept(self): pass
    def ignore(self): pass


class QMouseEvent(QEvent):
    def __init__(self, typ, pos, *args):
        super().__init__(typ)
        self._pos = pos

    def pos(self): return self._pos
    def position(self): return self._pos
    def button(self): return Qt.MouseButton.LeftButton
    def globalPos(self): return self._pos


class QWheelEvent(QEvent):
    def __init__(self, *args, **kwargs):
        super().__init__(Qt.EventType.Wheel)
        self._delta = 120

    def angleDelta(self):
        return type('D', (), {'y': lambda s: self._delta})()


class QCloseEvent(QEvent):
    def __init__(self, *args, **kwargs):
        super().__init__(Qt.EventType.Close)


class QTextDocument:
    def __init__(self, parent=None):
        self._html = ''

    def setHtml(self, h): self._html = h
    def toHtml(self): return self._html
    def setDefaultFont(self, f): pass


class QClipboard:
    def __init__(self):
        self._text = ''
        self._image = None

    def setText(self, t, mode=None):
        self._text = str(t)

    def text(self, mode=None):
        return self._text

    def setImage(self, img, mode=None):
        self._image = img

    def image(self, mode=None):
        return self._image

    def setPixmap(self, pm, mode=None):
        self._image = getattr(pm, 'image', pm)

    def pixmap(self, mode=None):
        try:
            return QPixmap.fromImage(self._image)
        except Exception:
            return QPixmap()

    def clear(self, mode=None):
        self._text = ''
        self._image = None


_clipboard_singleton = None


class QApplication:
    def __init__(self, argv=None):
        global _app
        _app = self
        self._running = True
        self._shown_any = False
        if _server_port:
            _send({'t': 'hello', 'version': 1})

    def exec(self):
        # Block like Qt's event loop: the script stays alive while its windows
        # are open, and events from the Android UI are dispatched here. When the
        # last top-level window closes the script returns to Siril.
        _drain_events()
        started = time.time()
        while self._running:
            _drain_events()
            if self._shown_any:
                if _window_count() == 0:
                    break
            elif time.time() - started > 2.0:
                break
            time.sleep(0.02)
        _send({'t': 'closed'})
        return 0

    def exec_(self):
        return self.exec()

    def quit(self):
        global _app
        if _app is not None:
            _app._running = False

    @staticmethod
    def exit(returnCode=0):
        """Qt exposes exit() as a static slot, so scripts can call
        ``QApplication.exit(1)`` without an application instance."""
        global _app
        if _app is not None:
            _app._running = False
        return returnCode

    # Qt exposes these as static slots, so scripts call them both as
    # ``QApplication.processEvents()`` and on an instance.
    @staticmethod
    def processEvents(*a):
        _drain_events()

    @staticmethod
    def sendPostedEvents(*a):
        _drain_events()

    @staticmethod
    def instance(): return _app

    @staticmethod
    def clipboard():
        global _clipboard_singleton
        if _clipboard_singleton is None:
            _clipboard_singleton = QClipboard()
        return _clipboard_singleton

    @staticmethod
    def setOverrideCursor(c):
        global _app
        if _app is not None:
            _app.__dict__['_override_cursor'] = c
        return None

    @staticmethod
    def overrideCursor():
        global _app
        return None if _app is None else _app.__dict__.get('_override_cursor')

    @staticmethod
    def restoreOverrideCursor():
        global _app
        if _app is not None:
            _app.__dict__.pop('_override_cursor', None)
        return None

    @staticmethod
    def keyboardModifiers():
        return Qt.KeyboardModifier.NoModifier

    @staticmethod
    def mouseButtons():
        return Qt.MouseButton.NoButton

    @staticmethod
    def setStyle(style='Fusion'):
        global _app
        if _app is not None:
            _app._style = style
        return None

    @staticmethod
    def style():
        global _app
        if _app is not None:
            _app._style_name = getattr(_app, '_style_name', 'Fusion')
        try:
            return globals().get('QStyle', _NoOp)()
        except Exception:
            return _NoOp()

    @staticmethod
    def setPalette(palette):
        global _app
        _app_palette = palette
        if _app is not None:
            _app._palette = palette
        return None

    @staticmethod
    def palette():
        global _app
        if _app is not None and getattr(_app, '_palette', None) is not None:
            return _app._palette
        p = globals().get('_app_palette')
        if p is not None:
            return p
        try:
            return QPalette()
        except Exception:
            return _NoOp()

    @staticmethod
    def primaryScreen():
        return _primary_screen()

    @staticmethod
    def screens():
        return [_primary_screen()]

    @staticmethod
    def desktop():
        s = _primary_screen()
        s.screenGeometry = s.geometry
        s.availableGeometry = s.availableGeometry
        return s

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()
    def setStyleSheet(self, s): pass
    def setApplicationName(self, s): pass
    def setOrganizationName(self, s): pass
    def setApplicationVersion(self, s): pass
    def setQuitOnLastWindowClosed(self, b): pass
    def setWindowIcon(self, i): pass
    def setFont(self, f): pass
    def font(self): return QFont()
    def aboutQt(self): pass


class QLayout(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._margins = (0, 0, 0, 0)
        self._spacing = 0
        # Qt installs a layout on its parent automatically when constructed
        # with a parent widget (QVBoxLayout(widget)).
        if isinstance(parent, QWidget):
            parent._layout = self

    def _adopt(self):
        """Propagate this layout's parent widget to all of its items.

        Scripts routinely build a layout detached and attach it later; until
        then ``widget.parentWidget()`` must not return None, or code that asks
        the parent for its layout crashes.
        """
        for item in self._items:
            if isinstance(item, QWidget):
                if item._parent is None:
                    item._parent = self._parent
            elif isinstance(item, QLayout):
                if item._parent is None:
                    item._parent = self._parent
                item._adopt()

    def addWidget(self, w, *args, **kwargs):
        if self._parent is not None and getattr(w, '_parent', None) is None:
            w._parent = self._parent
        if kwargs.get('stretch') is not None or args:
            w._stretch = kwargs.get('stretch', args[0] if args else 0)
        self._items.append(w)

    def addLayout(self, l, *args, **kwargs):
        if l._parent is None:
            l._parent = self._parent
        l._adopt()
        self._items.append(l)

    def insertWidget(self, index, w, *args, **kwargs):
        if self._parent is not None and getattr(w, '_parent', None) is None:
            w._parent = self._parent
        n = len(self._items)
        if index is None:
            index = n
        index = max(0, min(int(index), n))
        self._items.insert(index, w)

    def insertLayout(self, index, l, *args, **kwargs):
        if l._parent is None:
            l._parent = self._parent
        l._adopt()
        n = len(self._items)
        if index is None:
            index = n
        index = max(0, min(int(index), n))
        self._items.insert(index, l)

    def indexOf(self, w):
        try:
            return self._items.index(w)
        except ValueError:
            return -1

    def removeWidget(self, w):
        try:
            self._items.remove(w)
        except ValueError:
            pass

    def removeItem(self, item):
        try:
            self._items.remove(item)
        except ValueError:
            pass

    def setStretch(self, i, s):
        if 0 <= i < len(self._items):
            try:
                self._items[i]._stretch = s
            except Exception:
                pass

    def setAlignment(self, *a): pass
    def setSizeConstraint(self, c): pass
    def setEnabled(self, b): pass
    def addStretch(self, *a): self._items.append({'type': 'stretch', 'props': {}})
    def addSpacing(self, n): self._items.append({'type': 'spacing', 'props': {'h': n}})
    def addItem(self, item): self._items.append(item)
    def setContentsMargins(self, *a):
        if len(a) == 1 and hasattr(a[0], 'left'):
            m = a[0]
            self._margins = (m.left(), m.top(), m.right(), m.bottom())
        else:
            self._margins = tuple(a[:4]) if len(a) >= 4 else (a[0], a[0], a[0], a[0])
    def contentsMargins(self):
        return QMargins(*self._margins)
    def getContentsMargins(self):
        return tuple(self._margins)
    def horizontalSpacing(self):
        return self._spacing if self._spacing else 6
    def verticalSpacing(self):
        return self._spacing if self._spacing else 6
    def spacing(self):
        return self._spacing
    def setHorizontalSpacing(self, n): self._spacing = n
    def setVerticalSpacing(self, n): self._spacing = n
    def setSpacing(self, n): self._spacing = n
    def count(self): return len(self._items)
    def itemAt(self, i): return self._items[i]
    def takeAt(self, i): return self._items.pop(i)

    def to_json(self):
        return {
            'type': getattr(self, '_layout_type', 'vbox'),
            'props': {'spacing': self._spacing, 'margins': self._margins},
            'children': [_item_json(i) for i in self._items]
        }


class QVBoxLayout(QLayout):
    _layout_type = 'vbox'


class QHBoxLayout(QLayout):
    _layout_type = 'hbox'


class QGridLayout(QLayout):
    _layout_type = 'grid'

    def addWidget(self, w, row, col, *a, **k):
        if self._parent is not None and getattr(w, '_parent', None) is None:
            w._parent = self._parent
        w._grid = (row, col)
        self._items.append(w)

    def addLayout(self, l, row, col, *a, **k):
        if l._parent is None:
            l._parent = self._parent
        l._adopt()
        l._grid = (row, col)
        self._items.append(l)


def _item_json(item):
    if isinstance(item, dict):
        return item
    if hasattr(item, 'to_json'):
        j = item.to_json()
        g = getattr(item, '_grid', None)
        if g is not None and isinstance(j, dict):
            try:
                j['gridRow'], j['gridCol'] = int(g[0]), int(g[1])
            except Exception:
                pass
        return j
    return {'type': 'spacer', 'props': {}}


class QWidget(QObject):
    def __init__(self, parent=None, *args, **kwargs):
        super().__init__(parent)
        self._id = next(_ids)
        self._props = {'visible': True, 'enabled': True}
        self._layout = None
        self._children = []
        self._painter_ops = []
        self._signals = {}
        _widgets[self._id] = self
        if parent is not None and isinstance(parent, QWidget):
            parent._children.append(self)

    def to_json(self):
        children = []
        if self._layout is not None:
            children.append(self._layout.to_json())
        for c in self._children:
            if isinstance(c, QWidget) and c._props.get('visible', True):
                children.append(c.to_json())
        return {'id': self._id, 'type': getattr(self, '_widget_type', 'widget'),
                'qt': type(self).__name__,
                'props': dict(self._props), 'children': children}

    def _set(self, key, value, send=True):
        if self._props.get(key) == value:
            return
        self._props[key] = value
        if send:
            _send({'t': 'update', 'id': self._id, 'props': {key: value}})

    def setLayout(self, layout):
        self._layout = layout
        layout._parent = self
        try:
            layout._adopt()
        except Exception:
            pass
        _send({'t': 'tree', 'root': self.to_json()})

    def layout(self): return self._layout

    def viewport(self): return self

    def setObjectName(self, name):
        super().setObjectName(name)
        self._set('objectName', name)

    def setStyleSheet(self, s): self._set('style', s)
    def setToolTip(self, s): self._set('tooltip', s)
    def setWindowTitle(self, s): self._set('title', s)
    def windowTitle(self): return self._props.get('title', '')
    def setWindowModality(self, m): pass
    def windowFlags(self): return self._props.get('windowFlags', 0)
    def setWindowFlags(self, f): self._props['windowFlags'] = int(f)
    def setWindowFlag(self, flag, on=True):
        flags = int(self._props.get('windowFlags', 0))
        self._props['windowFlags'] = (flags | int(flag)) if on else (flags & ~int(flag))
    def setWindowState(self, s): self._props['windowState'] = int(s)
    def windowState(self): return self._props.get('windowState', 0)
    def setWindowOpacity(self, o): self._props['opacity'] = o
    def setMinimumWidth(self, w): self._set('minWidth', w)
    def setMinimumHeight(self, h): self._set('minHeight', h)
    def setMaximumWidth(self, w): self._set('maxWidth', w)
    def setMaximumHeight(self, h): self._set('maxHeight', h)
    def setFixedWidth(self, w): self._set('width', w)
    def setFixedHeight(self, h): self._set('height', h)
    def setFixedSize(self, w, h=None):
        if h is None and hasattr(w, 'width'):
            w, h = w.width(), w.height()
        self._set('width', w)
        self._set('height', h)

    def resize(self, w, h=None):
        if h is None and hasattr(w, 'width'):
            w, h = w.width(), w.height()
        self._set('width', w)
        self._set('height', h)

    def move(self, x, y=None): pass
    def setGeometry(self, *a): pass
    def size(self): return QSize(self._props.get('width', 0) or 0,
                                 self._props.get('height', 0) or 0)
    def rect(self): return QRect(0, 0, self._props.get('width', 0) or 0,
                                 self._props.get('height', 0) or 0)
    def width(self): return self._props.get('width', 0)
    def height(self): return self._props.get('height', 0)
    def pos(self): return type('P', (), {'x': lambda s: 0, 'y': lambda s: 0})()
    def setVisible(self, v): self._set('visible', bool(v))
    def setHidden(self, h): self.setVisible(not h)
    def show(self):
        self._set('visible', True, send=False)
        root = self
        while root._parent is not None and isinstance(root._parent, QWidget):
            root = root._parent
        if root not in _toplevel:
            _toplevel.append(root)
        if _app is not None:
            _app._shown_any = True
        _send({'t': 'show', 'root': root.to_json(), 'title': root._props.get('title', ''),
               'windowId': root._id})
    def hide(self): self.setVisible(False)
    def isVisible(self): return self._props.get('visible', True)
    def setEnabled(self, e): self._set('enabled', bool(e))
    def isEnabled(self): return self._props.get('enabled', True)
    def setSizePolicy(self, *a): pass
    def setMouseTracking(self, b): pass
    def setCursor(self, c): pass
    def setAttribute(self, *a): pass
    def installEventFilter(self, f): pass
    def removeEventFilter(self, f): pass
    def setFocus(self): pass
    def hasFocus(self): return False
    def setFocusPolicy(self, p): pass
    def ensurePolished(self): pass

    # --- style / font / palette -------------------------------------------
    # Scripts measure text with ``widget.fontMetrics().horizontalAdvance()``
    # and draw custom spin boxes with ``widget.style().subControlRect()``.
    # Both must return real objects, not None, or the GUI dies during __init__.
    def font(self):
        f = self.__dict__.get('_font')
        return f if f is not None else QFont()

    def setFont(self, f):
        self.__dict__['_font'] = f

    def fontMetrics(self):
        try:
            return QFontMetrics(self.font())
        except Exception:
            return _NoOp()

    def frameWidth(self):
        return 1

    def lineWidth(self):
        return 1

    def contentsRect(self):
        return QRect(0, 0, 100, 100)

    def style(self):
        global _style_singleton
        if _style_singleton is None:
            try:
                _style_singleton = QStyle()
            except Exception:
                _style_singleton = _NoOp()
        return _style_singleton

    def palette(self):
        try:
            p = self.__dict__.get('_palette')
            return p if p is not None else QPalette()
        except Exception:
            return _NoOp()

    def setPalette(self, p):
        self.__dict__['_palette'] = p

    def window(self):
        w = self
        while isinstance(w._parent, QWidget):
            w = w._parent
        return w

    def devicePixelRatio(self): return 1.0
    def devicePixelRatioF(self): return 1.0
    def screen(self): return _primary_screen()
    def winId(self): return self._id

    # --- scroll areas ------------------------------------------------------
    # QGraphicsView / QTextEdit / QScrollArea inherit these from
    # QAbstractScrollArea in Qt. Scripts connect to ``valueChanged`` to track
    # panning, so the bars must be live objects.
    def horizontalScrollBar(self):
        bar = self.__dict__.get('_hbar')
        if bar is None:
            bar = _make_scrollbar(self)
            self.__dict__['_hbar'] = bar
        return bar

    def verticalScrollBar(self):
        bar = self.__dict__.get('_vbar')
        if bar is None:
            bar = _make_scrollbar(self)
            self.__dict__['_vbar'] = bar
        return bar

    def setHorizontalScrollBarPolicy(self, p): pass
    def setVerticalScrollBarPolicy(self, p): pass
    def setViewportMargins(self, *a): pass
    def update(self):
        _send({'t': 'draw', 'id': self._id, 'ops': self._painter_ops})
    def repaint(self): self.update()
    def close(self):
        handler = self.__dict__.get('closeEvent')
        if callable(handler):
            try:
                handler(QCloseEvent())
            except TypeError:
                try:
                    handler(self, QCloseEvent())
                except Exception:
                    pass
            except Exception:
                pass
        self._set('visible', False)
        _send({'t': 'tree', 'root': self.to_json()})
    def raise_(self): pass
    def lower(self): pass
    def mapToGlobal(self, p): return p
    def contentsRect(self): return self
    def frameGeometry(self): return self
    def parentWidget(self): return self._parent if isinstance(self._parent, QWidget) else None
    def _all_widgets(self):
        out = []
        def walk(w):
            for c in w._children:
                if isinstance(c, QWidget):
                    out.append(c); walk(c)
            if w._layout:
                def wl(l):
                    for i in l._items:
                        if isinstance(i, QWidget):
                            out.append(i); walk(i)
                        elif isinstance(i, QLayout):
                            wl(i)
                wl(w._layout)
        walk(self)
        return out


class QFrame(QWidget):
    _widget_type = 'frame'

    class Shape(_Enum):
        NoFrame = 0
        Box = 1
        Panel = 2
        WinPanel = 3
        HLine = 4
        VLine = 5
        StyledPanel = 6

    class Shadow(_Enum):
        Plain = 0
        Raised = 1
        Sunken = 2

    def setFrameShape(self, s): pass
    def setFrameShadow(self, s): pass
    def setLineWidth(self, w): pass


def _plain_rich_text(value):
    """Turn a Qt rich-text label into something our text renderer shows.

    Community scripts frequently build labels from HTML (``<b>``, ``<br>``,
    inline CSS). The Compose renderer only draws plain strings, so strip the
    markup while keeping the visual line breaks and decoded entities.
    """
    s = str(value)
    if not _re.search(r'<\s*/?\s*[A-Za-z!][^>]*>', s):
        return s
    s = _re.sub(r'<\s*(style|script)\b[^>]*>.*?<\s*/\s*\1\s*>', '', s,
                flags=_re.S | _re.I)
    s = _re.sub(r'<\s*br\s*/?\s*>|<\s*/\s*(?:p|div|h[1-6]|li|tr|table|ul|ol|'
                r'blockquote|pre)\s*>', '\n', s, flags=_re.I)
    s = _re.sub(r'<\s*/?\s*[A-Za-z!][^>]*>', '', s)
    s = _html.unescape(s).replace('\xa0', ' ')
    s = _re.sub(r'[ \t]+\n', '\n', s)
    s = _re.sub(r'\n{3,}', '\n\n', s)
    return s.strip('\n')


class QLabel(QWidget):
    _widget_type = 'label'

    def __init__(self, text='', parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set('text', _plain_rich_text(text), send=False)

    def setText(self, t):
        self._set('text', _plain_rich_text(t))
        self._set('showText', True)
    def text(self): return self._props.get('text', '')
    def setTextFormat(self, f): pass
    def setOpenExternalLinks(self, b): pass
    def setAlignment(self, a): self._set('align', a)
    def setWordWrap(self, w): self._set('wrap', w)
    def setPixmap(self, p):
        img = getattr(p, 'image', None)
        if img is not None:
            path = _qimage_to_png(img, self._id)
            if path:
                self._set('pixmapPath', path)
                self._set('pixmapRevision', next(_img_seq))
                self._set('pixmapW', int(getattr(img, 'w', 0) or 0))
                self._set('pixmapH', int(getattr(img, 'h', 0) or 0))
                # QLabel shows the pixmap instead of its text.
                self._set('showText', False)
        self._set('pixmap', img is not None)
    def setScaledContents(self, b): pass


class QPushButton(QWidget):
    _widget_type = 'button'
    clicked = pyqtSignal(bool)
    pressed = pyqtSignal()
    released = pyqtSignal()

    def __init__(self, text='', parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set('text', str(text), send=False)
        self._set('checkable', False, send=False)

    def setText(self, t): self._set('text', str(t))
    def text(self): return self._props.get('text', '')
    def setCheckable(self, b): self._set('checkable', b)
    def setChecked(self, b): self._set('checked', b)
    def isChecked(self): return self._props.get('checked', False)
    def toggle(self): self.setChecked(not self.isChecked())
    def click(self):
        if self._props.get('checkable'):
            self.toggle()
        self.clicked.emit(self.isChecked())


class QCheckBox(QWidget):
    _widget_type = 'checkbox'
    stateChanged = pyqtSignal(int)
    toggled = pyqtSignal(bool)
    clicked = pyqtSignal(bool)

    def __init__(self, text='', parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set('text', str(text), send=False)
        self._set('checked', False, send=False)
        self._set('checkable', True, send=False)

    def setText(self, t): self._set('text', str(t))
    def text(self): return self._props.get('text', '')
    def setChecked(self, b):
        self._set('checked', bool(b))
        self.toggled.emit(bool(b)); self.stateChanged.emit(2 if b else 0)
    def isChecked(self): return self._props.get('checked', False)
    def checkState(self): return 2 if self.isChecked() else 0
    def setCheckState(self, s): self.setChecked(s == 2)


class QRadioButton(QCheckBox):
    _widget_type = 'radio'

    def setChecked(self, b):
        if b:
            # Qt auto-excludes radio siblings and QButtonGroup members.
            group = getattr(self, '_group', None)
            if group is not None:
                for other in group._buttons:
                    if other is not self and other.isChecked():
                        QCheckBox.setChecked(other, False)
            parent = self.parentWidget()
            if parent is not None:
                for other in parent._all_widgets():
                    if isinstance(other, QRadioButton) and other is not self and other.isChecked():
                        QCheckBox.setChecked(other, False)
        QCheckBox.setChecked(self, b)


class QButtonGroup(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons = []
        self.idClicked = pyqtSignal(int)
        self.buttonClicked = pyqtSignal(object)

    def addButton(self, b, ident=-1):
        self._buttons.append(b)
        b.setCheckable(True)
        b._group = self
        b._group_id = ident

    def removeButton(self, b):
        if b in self._buttons:
            self._buttons.remove(b)

    def buttons(self): return self._buttons
    def checkedButton(self):
        return next((b for b in self._buttons if b.isChecked()), None)
    def checkedId(self):
        b = self.checkedButton()
        return getattr(b, '_group_id', -1) if b else -1
    def setExclusive(self, b): pass
    def button(self, ident):
        return next((b for b in self._buttons if getattr(b, '_group_id', -1) == ident), None)


class _ComboItem:
    """Lightweight QStandardItem stand-in returned by QComboBox.item()."""
    def __init__(self, text=''):
        self._text = str(text)
        self._enabled = True
        self._data = {}

    def text(self): return self._text
    def setText(self, t): self._text = str(t)
    def setEnabled(self, b): self._enabled = bool(b)
    def isEnabled(self): return self._enabled
    def setData(self, value, role=0): self._data[role] = value
    def data(self, role=0): return self._data.get(role, self._text if role in (0, None) else None)


class QComboBox(QWidget):
    _widget_type = 'combo'
    currentIndexChanged = pyqtSignal(int)
    currentTextChanged = pyqtSignal(str)
    activated = pyqtSignal(int)

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._items = []
        self._set('currentIndex', -1, send=False)

    def addItem(self, text, data=None):
        if isinstance(text, _ComboItem):
            obj = text
        else:
            obj = _ComboItem(text)
            if data is not None:
                obj.setData(data, 0x0100)
        self._items.append(obj)
        self._set('items', [o.text() for o in self._items])
        if self._props.get('currentIndex', -1) < 0:
            self.setCurrentIndex(0)

    def addItems(self, items):
        for i in items:
            self.addItem(i)

    def insertItem(self, index, text, data=None):
        obj = text if isinstance(text, _ComboItem) else _ComboItem(text)
        index = max(0, min(int(index), len(self._items)))
        self._items.insert(index, obj)
        self._set('items', [o.text() for o in self._items])

    def insertItems(self, index, items):
        for offset, item in enumerate(items):
            self.insertItem(index + offset, item)

    def removeItem(self, index):
        if 0 <= index < len(self._items):
            self._items.pop(index)
            self._set('items', [o.text() for o in self._items])

    def clear(self):
        self._items = []
        self._set('items', [])
        self._set('currentIndex', -1)

    def item(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def model(self):
        m = self.__dict__.get('_model')
        if m is None:
            m = _ItemModel(self)
            self.__dict__['_model'] = m
        return m

    def itemCount(self): return len(self._items)
    def count(self): return len(self._items)
    def itemText(self, i): return self._items[i].text() if 0 <= i < len(self._items) else ''

    def setItemText(self, i, t):
        if 0 <= i < len(self._items):
            self._items[i].setText(t)
            self._set('items', [o.text() for o in self._items])

    def setItemEnabled(self, i, enabled):
        if 0 <= i < len(self._items):
            self._items[i].setEnabled(enabled)

    def currentText(self):
        i = self._props.get('currentIndex', -1)
        return self.itemText(i)
    def currentIndex(self): return self._props.get('currentIndex', -1)
    def setCurrentIndex(self, i):
        try:
            i = int(i)
        except (TypeError, ValueError):
            return
        if i < 0 or i >= len(self._items):
            return
        self._set('currentIndex', i)
        self.currentIndexChanged.emit(i)
        self.currentTextChanged.emit(self.itemText(i))
    def setCurrentText(self, t):
        idx = self.findText(t)
        if idx >= 0:
            self.setCurrentIndex(idx)
    def findText(self, t, *a):
        for i, item in enumerate(self._items):
            if item.text() == t:
                return i
        return -1
    def findData(self, data, role=0x0100, *a):
        for i, item in enumerate(self._items):
            try:
                if item.data(role) == data:
                    return i
            except Exception:
                continue
        return -1
    def itemData(self, i):
        obj = self.item(i)
        return obj.data(0x0100) if obj is not None else None
    def currentData(self):
        return self.itemData(self.currentIndex())
    def setItemData(self, i, v, role=0x0100):
        obj = self.item(i)
        if obj is not None:
            obj.setData(v, role)
    def setEditable(self, b): self._set('editable', b)
    def setMaxVisibleItems(self, n): pass


class QLineEdit(QWidget):
    _widget_type = 'textfield'
    textChanged = pyqtSignal(str)
    returnPressed = pyqtSignal()

    def __init__(self, text='', parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set('text', str(text), send=False)

    def setText(self, t):
        self._set('text', str(t))
        self.textChanged.emit(str(t))
    def text(self): return self._props.get('text', '')
    def setPlaceholderText(self, t): self._set('placeholder', t)
    def setReadOnly(self, r): self._set('readOnly', r)
    def setAlignment(self, a): pass
    def setMaxLength(self, n): self._set('maxLength', n)
    def selectAll(self): pass
    def clear(self): self.setText('')


class QTextEdit(QLineEdit):
    _widget_type = 'textarea'
    def __init__(self, text='', parent=None, *a, **k):
        super().__init__(text, parent, *a, **k)
        self._doc = QTextDocument(self)
    def setHtml(self, h):
        self._doc.setHtml(h)
        self.setText(_plain_rich_text(h))
    def setMarkdown(self, m): self.setText(_plain_rich_text(m))
    def toHtml(self): return self.text()
    def setPlainText(self, t): self.setText(t)
    def toPlainText(self): return self.text()
    def append(self, t):
        cur = self.text()
        self.setText(cur + ('\n' if cur else '') + str(t))
    def insertPlainText(self, t): self.append(t)
    def moveCursor(self, op, mode=None): pass
    def setTextCursor(self, c): pass
    def textCursor(self): return QTextCursor()
    def document(self): return self._doc
    def setDocument(self, d): self._doc = d
    def ensureCursorVisible(self): pass
    def setLineWrapMode(self, m): pass
    def setWordWrapMode(self, m): pass
    def clear(self): self.setPlainText('')


class QAbstractSpinBox(QWidget):
    textChanged = pyqtSignal(str)

    def setRange(self, lo, hi): self._set('min', lo); self._set('max', hi)
    def setMinimum(self, v): self._set('min', v)
    def setMaximum(self, v): self._set('max', v)
    def minimum(self): return self._props.get('min', 0)
    def maximum(self): return self._props.get('max', 99)
    def setSingleStep(self, s): self._set('step', s)
    def setDecimals(self, d): self._set('decimals', d)
    def setSuffix(self, s): self._set('suffix', s)
    def setValue(self, v): self._set('value', v)
    def value(self): return self._props.get('value', 0)
    def setAlignment(self, a): pass
    def setReadOnly(self, r): self._set('readOnly', r)
    valueChanged = pyqtSignal(float)


class QDoubleSpinBox(QAbstractSpinBox):
    _widget_type = 'spinbox'


class QSpinBox(QAbstractSpinBox):
    _widget_type = 'spinbox'


class QSlider(QWidget):
    _widget_type = 'slider'
    valueChanged = pyqtSignal(int)
    sliderMoved = pyqtSignal(int)

    def __init__(self, orientation=None, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set('orientation', int(orientation or Qt.Orientation.Horizontal), send=False)
        self._set('min', 0, send=False)
        self._set('max', 99, send=False)
        self._set('value', 0, send=False)

    def setRange(self, lo, hi): self._set('min', lo); self._set('max', hi)
    def setMinimum(self, v): self._set('min', v)
    def setMaximum(self, v): self._set('max', v)
    def minimum(self): return self._props.get('min', 0)
    def maximum(self): return self._props.get('max', 99)
    def setSingleStep(self, s): self._set('step', s)
    def setValue(self, v):
        self._set('value', v)
        self.valueChanged.emit(v)
    def value(self): return self._props.get('value', 0)
    def setOrientation(self, o): self._set('orientation', o)
    def setTickPosition(self, t): pass
    def setTickInterval(self, i): pass
    def setPageStep(self, s): pass


class QProgressBar(QWidget):
    _widget_type = 'progress'

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set('value', 0, send=False)
        self._set('min', 0, send=False)
        self._set('max', 100, send=False)

    def setRange(self, lo, hi): self._set('min', lo); self._set('max', hi)
    def setMinimum(self, v): self._set('min', v)
    def setMaximum(self, v): self._set('max', v)
    def setValue(self, v): self._set('value', v)
    def value(self): return self._props.get('value', 0)
    def setFormat(self, f): self._set('format', f)
    def setTextVisible(self, b): pass


class QGroupBox(QWidget):
    _widget_type = 'group'

    def __init__(self, title='', parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._set('text', _plain_rich_text(title), send=False)

    def setTitle(self, t): self._set('text', _plain_rich_text(t))
    def title(self): return self._props.get('text', '')
    def setCheckable(self, b): self._set('checkable', b)
    def isChecked(self): return self._props.get('checked', True)


class QStackedWidget(QWidget):
    _widget_type = 'stack'

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pages = []
        self._set('currentIndex', 0, send=False)

    def addWidget(self, w):
        self._pages.append(w)
        self._children.append(w)
        self._send_tree()

    def _send_tree(self):
        _send({'t': 'tree', 'root': self.to_json()})

    def count(self): return len(self._pages)
    def widget(self, i): return self._pages[i] if 0 <= i < len(self._pages) else None
    def currentIndex(self): return self._props.get('currentIndex', 0)
    def setCurrentIndex(self, i):
        self._set('currentIndex', i)
    def currentWidget(self): return self.widget(self.currentIndex())
    def indexOf(self, w): return self._pages.index(w) if w in self._pages else -1


class QStackedLayout(QLayout):
    """Layout form of QStackedWidget: one page visible at a time.

    Some scripts (SkyWrapped) build a page container as a layout instead of a
    widget and swap pages with ``setCurrentIndex``. The renderer draws the
    "stack" node exactly like a QStackedWidget, and the index travels as an
    ``update`` event so the parent window does not have to be rebuilt.
    """
    _layout_type = 'stack'
    currentChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._id = next(_ids)
        self._current = 0

    def to_json(self):
        tree = super().to_json()
        tree['id'] = self._id
        tree['props']['currentIndex'] = self._current
        return tree

    def addWidget(self, w):
        super().addWidget(w)
        if len(self._items) == 1:
            self._current = 0

    def count(self): return len(self._items)
    def widget(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None
    def indexOf(self, w):
        try:
            return self._items.index(w)
        except ValueError:
            return -1
    def currentIndex(self): return self._current
    def currentWidget(self): return self.widget(self._current)

    def setCurrentIndex(self, i):
        i = int(i)
        if not 0 <= i < len(self._items) or i == self._current:
            return
        self._current = i
        _send({'t': 'update', 'id': self._id,
               'props': {'currentIndex': i}})
        self.currentChanged.emit(i)

    def setCurrentWidget(self, w):
        self.setCurrentIndex(self.indexOf(w))

    def stackingMode(self): return 0
    def setStackingMode(self, m): pass


class QGraphicsItem(QObject):
    class GraphicsItemFlag(_Enum):
        ItemIsMovable = 1
        ItemIsSelectable = 2
        ItemIsFocusable = 4
        ItemClipsToShape = 8
        ItemClipsChildrenToShape = 16
        ItemIgnoresTransformations = 32
        ItemIgnoresParentOpacity = 64
        ItemDoesntPropagateOpacityToChildren = 128
        ItemStacksBehindParent = 256
        ItemHasNoContents = 512
        ItemSendsGeometryChanges = 1024
        ItemAcceptsInputMethod = 2048
        ItemIsPanel = 4096
        ItemSendsScenePositionChanges = 8192
        ItemContainsChildItems = 16384

    class GraphicsItemChange(_Enum):
        ItemEnabledChange = 1
        ItemEnabledHasChanged = 2
        ItemVisibleChange = 3
        ItemVisibleHasChanged = 4
        ItemPositionChange = 5
        ItemPositionHasChanged = 6
        ItemSelectionChange = 7
        ItemSelectionHasChanged = 8
        ItemZValueChange = 9
        ItemZValueHasChanged = 10
        ItemOpacityChange = 11
        ItemOpacityHasChanged = 12
        ItemRotationChange = 13
        ItemRotationHasChanged = 14
        ItemScaleChange = 15
        ItemScaleHasChanged = 16
        ItemTransformChange = 17
        ItemTransformHasChanged = 18
        ItemSelectedChange = 27
        ItemSelectedHasChanged = 28

    def __init__(self):
        super().__init__()
        self._id = next(_ids)

    def setPos(self, x, y): pass
    def setZValue(self, z): pass
    def setFlag(self, f, enabled=True): pass
    def boundingRect(self): return self
    def width(self): return 0
    def height(self): return 0
    def pos(self): return QPointF()


class QGraphicsPixmapItem(QGraphicsItem):
    def __init__(self, pixmap=None):
        super().__init__()
        self.pixmap = pixmap
        self._scene = None

    def setPixmap(self, p):
        self.pixmap = p
        scene = self._scene
        if scene is not None:
            scene._pixmap_changed(self)
    def pixmap(self): return self.pixmap
    def setTransformationMode(self, m): pass
    def setScale(self, s): pass


class QGraphicsScene(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._views = []

    def addItem(self, item):
        item._scene = self
        self._items.append(item)
        return item

    def addPixmap(self, p):
        it = QGraphicsPixmapItem(p)
        self.addItem(it)
        return it

    def addLine(self, *a):
        it = QGraphicsLineItem(*a)
        self.addItem(it)
        return it

    def addRect(self, *a):
        it = QGraphicsRectItem(*a)
        self.addItem(it)
        return it

    def addEllipse(self, *a):
        it = QGraphicsEllipseItem(*a)
        self.addItem(it)
        return it

    def addPath(self, *a):
        it = QGraphicsPathItem(*a)
        self.addItem(it)
        return it

    def addPolygon(self, *a):
        it = QGraphicsPolygonItem(*a)
        self.addItem(it)
        return it

    def addSimpleText(self, text, *a):
        it = QGraphicsSimpleTextItem(text, *a)
        self.addItem(it)
        return it

    def addText(self, text, *a):
        it = QGraphicsSimpleTextItem(text, *a)
        self.addItem(it)
        return it

    def items(self): return self._items
    def clear(self): self._items = []

    def _pixmap_changed(self, item):
        """Forward the newest scene pixmap to every view showing this scene.

        Community scripts draw their live preview into a QGraphicsScene. The
        Compose renderer draws it as a plain image, so the raw QImage is
        encoded once and its path pushed as a view property.
        """
        img = getattr(getattr(item, 'pixmap', None), 'image', None)
        if img is None:
            return
        for view in list(self._views):
            path = _qimage_to_png(img, getattr(view, '_id', 0))
            if path:
                view._set('pixmapPath', path)
                view._set('pixmapRevision', next(_img_seq))
                view._set('pixmapW', int(getattr(img, 'w', 0) or 0))
                view._set('pixmapH', int(getattr(img, 'h', 0) or 0))


class QGraphicsView(QWidget):
    _widget_type = 'graphics'
    customContextMenuRequested = pyqtSignal(object)

    def __init__(self, scene=None, parent=None):
        # Qt's signature is QGraphicsView(parent=None); the scene is normally
        # installed with setScene(). Some scripts pass a scene positionally,
        # so accept that only when it really is a QGraphicsScene.
        if isinstance(scene, QGraphicsScene):
            super().__init__(parent)
            self._scene = None
            self.setScene(scene)
        else:
            super().__init__(scene if scene is not None else parent)
            self._scene = None

    def setScene(self, s):
        if not isinstance(s, QGraphicsScene):
            self._scene = s
            _send({'t': 'tree', 'root': self.to_json()})
            return
        self._scene = s
        if self not in s._views:
            s._views.append(self)
            for it in s._items:
                if isinstance(it, QGraphicsPixmapItem) and it.pixmap is not None:
                    s._pixmap_changed(it)
                    break
        _send({'t': 'tree', 'root': self.to_json()})

    def scene(self): return self._scene
    def setRenderHint(self, h, enabled=True): pass
    def setTransformationAnchor(self, a): pass
    def setResizeAnchor(self, a): pass
    def setDragMode(self, d): pass
    def setAlignment(self, a): pass
    def fitInView(self, *a): pass
    def scale(self, sx, sy): pass
    def translate(self, dx, dy): pass
    def resetTransform(self): pass
    def transform(self): return self
    def mapToScene(self, p): return p
    def mapFromScene(self, p): return p
    def viewport(self): return self
    def centerOn(self, *a): pass
    def zoom_in(self): pass
    def zoom_out(self): pass
    def fit_to_view(self): pass
    def zoom_1_1(self): pass


class QMainWindow(QWidget):
    _widget_type = 'window'

    def setCentralWidget(self, w):
        self._central = w
        self._children.append(w)
        _send({'t': 'tree', 'root': self.to_json()})

    def centralWidget(self): return getattr(self, '_central', None)
    def setMenuBar(self, m):
        self.__dict__['_menubar'] = m
    def menuBar(self):
        mb = self.__dict__.get('_menubar')
        if mb is None:
            mb = QMenuBar(self)
            mb._props['visible'] = False
            self.__dict__['_menubar'] = mb
        return mb
    def statusBar(self):
        sb = self.__dict__.get('_statusbar')
        if sb is None:
            sb = QStatusBar(self)
            sb._props['visible'] = False
            self.__dict__['_statusbar'] = sb
        return sb
    def addDockWidget(self, *a): pass
    def showMaximized(self): self.show()
    def showMinimized(self): self.show()
    def showFullScreen(self): self.show()
    def restoreGeometry(self, g): pass
    def saveGeometry(self): return b''


class _MessageBoxButton:
    def __init__(self, text='', role=0):
        self._text = str(text)
        self._role = role

    def text(self):
        return self._text

    def setText(self, text):
        self._text = str(text)


class QMessageBox(metaclass=_CompatMeta):
    # Qt bitmask values; nested enums below expose the same members.
    About = 1
    Information = 1
    Warning = 2
    Critical = 3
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

    class Icon(_Enum):
        NoIcon = 0
        Question = 4
        Information = 1
        Warning = 2
        Critical = 3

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

    @staticmethod
    def about(parent, title, text): _send({'t': 'message', 'title': title, 'text': text, 'kind': 'about'})
    @staticmethod
    def information(parent, title, text, *a):
        _send({'t': 'message', 'title': title, 'text': text, 'kind': 'info'})
        return QMessageBox.Ok
    @staticmethod
    def warning(parent, title, text, *a):
        _send({'t': 'message', 'title': title, 'text': text, 'kind': 'warning'})
        return QMessageBox.Ok
    @staticmethod
    def critical(parent, title, text, *a):
        _send({'t': 'message', 'title': title, 'text': text, 'kind': 'critical'})
        return QMessageBox.Ok
    @staticmethod
    def question(parent, title, text, *a):
        _send({'t': 'message', 'title': title, 'text': text, 'kind': 'question'})
        return QMessageBox.Yes

    def __init__(self, parent=None):
        self._title = ''
        self._text = ''
        self._info = ''
        self._buttons = []
        self._default = None
        self._clicked = None

    def setWindowTitle(self, t): self._title = t
    def setText(self, t): self._text = str(t)
    def setInformativeText(self, t): self._info = str(t)
    def setDetailedText(self, t): pass
    def setTextFormat(self, f): pass
    def setIcon(self, i): self._icon = i
    def setIconPixmap(self, p): pass
    def setStandardButtons(self, b): self._standard = b
    def setDefaultButton(self, b): self._default = b
    def addButton(self, *args):
        if len(args) >= 2:
            text, role = args[0], args[1]
        elif args:
            # addButton(StandardButton) or addButton(button)
            b = args[0]
            if isinstance(b, _MessageBoxButton):
                return b
            text, role = str(b), 0
        else:
            text, role = '', 0
        btn = _MessageBoxButton(text, role)
        self._buttons.append(btn)
        return btn

    def clickedButton(self):
        if self._clicked is not None:
            return self._clicked
        if self._buttons:
            return self._buttons[0]
        return None

    def defaultButton(self):
        return self._default

    def exec(self):
        if not _server_port:
            return self._answer()
        mid = next(_ids)
        ev = threading.Event()
        _acks[mid] = ev
        body = self._text + (('\n\n' + self._info) if self._info else '')
        _send({'t': 'message', 'id': mid, 'title': self._title,
               'text': body, 'kind': 'question'})
        # Pump while waiting: exec() may be called from a slot, i.e. from
        # inside the event loop itself.
        started = time.time()
        while not ev.is_set() and time.time() - started < 900:
            _drain_events()
            time.sleep(0.02)
        _acks.pop(mid, None)
        return self._answer()

    def _answer(self):
        if self._default is not None:
            if not isinstance(self._default, int):
                self._clicked = self._default
                return 0
            return int(self._default)
        if self._buttons:
            self._clicked = self._buttons[0]
            return 0
        return QMessageBox.Ok

    def exec_(self):
        return self.exec()

    def open(self):
        self.show()

    def done(self, r):
        self._result = r

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return _NoOp()


class QTabWidget(QWidget):
    _widget_type = 'tabs'
    currentChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tabs = []
        self._set('currentIndex', 0, send=False)

    def addTab(self, w, label):
        self._tabs.append(w)
        self._children.append(w)
        self._props.setdefault('tabLabels', []).append(str(label))
        self._send_tabs()
    def insertTab(self, i, w, label):
        self._tabs.insert(i, w)
        self._props.setdefault('tabLabels', []).insert(i, str(label))
        self._send_tabs()
    def _send_tabs(self):
        self._set('tabLabels', list(self._props.get('tabLabels', [])))
        _send({'t': 'tree', 'root': self.to_json()})
    def count(self): return len(self._tabs)
    def tabText(self, i): return self._props.get('tabLabels', [])[i]
    def currentIndex(self): return self._props.get('currentIndex', 0)
    def setCurrentIndex(self, i):
        self._set('currentIndex', i)
        self.currentChanged.emit(i)
    def widget(self, i): return self._tabs[i] if 0 <= i < len(self._tabs) else None
    def currentWidget(self): return self.widget(self.currentIndex())
    def setTabPosition(self, p): pass
    def setMovable(self, m): pass


class QScrollArea(QWidget):
    _widget_type = 'scroll'

    def __init__(self, parent=None):
        super().__init__(parent)
        self._inner = None
        self._viewport = QWidget()

    def setWidget(self, w):
        self._inner = w
        self._children.append(w)
        _send({'t': 'tree', 'root': self.to_json()})
    def widget(self): return self._inner
    def viewport(self): return self._viewport
    def horizontalScrollBar(self): return QScrollBar()
    def verticalScrollBar(self): return QScrollBar()
    def setWidgetResizable(self, b): self._set('resizable', b)
    def setHorizontalScrollBarPolicy(self, p): pass
    def setVerticalScrollBarPolicy(self, p): pass
    def ensureWidgetVisible(self, w): pass


class QSplitter(QWidget):
    _widget_type = 'split'

    def __init__(self, orientation=None, parent=None):
        super().__init__(parent)
        self._set('orientation', int(orientation or Qt.Orientation.Horizontal), send=False)
    def addWidget(self, w):
        self._children.append(w)
        _send({'t': 'tree', 'root': self.to_json()})
    def setStretchFactor(self, i, f): pass
    def setSizes(self, sizes): self._set('sizes', sizes)
    def sizes(self): return self._props.get('sizes', [])
    def count(self): return len(self._children)


class QToolBar(QWidget):
    _widget_type = 'toolbar'

    def __init__(self, parent=None, *a, **k):
        super().__init__(parent, *a, **k)
        self._tool_actions = []

    def addAction(self, *args):
        if len(args) == 1 and isinstance(args[0], QAction):
            act = args[0]
        elif len(args) >= 2:
            # (icon, text[, slot]) or (text, slot)
            if isinstance(args[0], str) and callable(args[1]):
                text, slot = args[0], args[1]
            else:
                text = str(args[1])
                slot = args[2] if len(args) > 2 else None
            act = QAction(text)
            if slot is not None:
                try:
                    act.triggered.connect(slot)
                except Exception:
                    pass
        elif args:
            act = QAction(str(args[0]))
        else:
            act = QAction("")
        self._tool_actions.append(act)
        self._children.append(act)
        return act
    def insertAction(self, before, action):
        try:
            idx = self._tool_actions.index(before)
            self._tool_actions.insert(idx, action)
        except ValueError:
            self._tool_actions.insert(0, action)
        self._children.append(action)
        return action
    def actions(self):
        return list(self._tool_actions)
    def addSeparator(self):
        act = QAction("")
        act._separator = True
        self._tool_actions.append(act)
        return act
    def addWidget(self, w):
        act = QAction("")
        self._tool_actions.append(act)
        self._children.append(w)
        return act
    def insertWidget(self, before, w):
        act = QAction("")
        try:
            idx = self._tool_actions.index(before)
            self._tool_actions.insert(idx, act)
        except (ValueError, TypeError):
            self._tool_actions.append(act)
        self._children.append(w)
        return act
    def setMovable(self, b): pass
    def setOrientation(self, o): pass
    def setIconSize(self, *a): pass
    def setToolButtonStyle(self, *a): pass
    def widgetForAction(self, a): return None
    def clear(self):
        self._tool_actions = []
        self._children = []


class QAction(QObject):
    triggered = pyqtSignal(bool)
    toggled = pyqtSignal(bool)
    changed = pyqtSignal()
    hovered = pyqtSignal()

    def __init__(self, text='', parent=None, checkable=False, *a, **k):
        super().__init__(parent)
        self._text = str(text)
        self._checkable = bool(checkable or k.get('checkable', False))
        self._checked = bool(k.get('checked', False))
        self._enabled = bool(k.get('enabled', True))
        self._visible = True
        self._data = None
        self._shortcut = None
        if k.get('icon') is not None:
            self._icon = k.get('icon')
        if k.get('toolTip'):
            self._tip = k['toolTip']
    def setText(self, t): self._text = str(t)
    def text(self): return self._text
    def setIcon(self, i): self._icon = i
    def icon(self): return getattr(self, '_icon', QIcon())
    def setIconText(self, t): self._text = str(t)
    def setCheckable(self, b): self._checkable = bool(b)
    def isCheckable(self): return self._checkable
    def setChecked(self, b):
        b = bool(b)
        changed = b != self._checked
        self._checked = b
        if changed:
            try:
                self.toggled.emit(b)
            except Exception:
                pass
    def isChecked(self): return self._checked
    def toggle(self): self.setChecked(not self._checked)
    def setToolTip(self, t): self._tip = str(t)
    def toolTip(self): return getattr(self, '_tip', '')
    def setStatusTip(self, t): pass
    def setEnabled(self, e): self._enabled = bool(e)
    def isEnabled(self): return self._enabled
    def setVisible(self, v): self._visible = bool(v)
    def isVisible(self): return self._visible
    def setShortcut(self, s): self._shortcut = s
    def shortcut(self): return self._shortcut
    def setShortcutContext(self, c): pass
    def setData(self, d): self._data = d
    def data(self): return self._data
    def setMenu(self, m): self._menu = m
    def menu(self): return getattr(self, '_menu', None)
    def setSeparator(self, b): pass
    def trigger(self): self.triggered.emit(self._checked)
    def activate(self, *a): self.triggered.emit(self._checked)


class QMenuBar(QWidget):
    _widget_type = 'menubar'
    def __init__(self, parent=None):
        super().__init__(parent)
        self._actions = []
    def addMenu(self, title):
        if isinstance(title, QMenu):
            m = title
            act = QAction(m._props.get('text', ''))
        elif isinstance(title, QAction):
            m = QMenu(title.text(), self)
            act = title
        else:
            m = QMenu(title, self)
            act = QAction(str(title))
        act.setMenu(m)
        self._actions.append(act)
        self._children.append(m)
        return m
    def addAction(self, *args):
        if len(args) == 1 and isinstance(args[0], QAction):
            act = args[0]
        else:
            text = args[0] if args else ""
            act = QAction(str(text))
            if len(args) > 1 and callable(args[1]):
                try:
                    act.triggered.connect(args[1])
                except Exception:
                    pass
        self._actions.append(act)
        return act
    def actions(self):
        return list(self._actions)
    def clear(self):
        self._actions = []


class QMenu(QWidget):
    _widget_type = 'menu'

    def __init__(self, title='', parent=None):
        super().__init__(parent)
        self._actions = []
        self._set('text', str(title), send=False)
    def addAction(self, *args):
        if len(args) == 1 and isinstance(args[0], QAction):
            act = args[0]
        elif len(args) == 1 and isinstance(args[0], str):
            act = QAction(args[0])
        else:
            # (icon, text[, slot]) or (text, slot)
            if len(args) >= 2 and isinstance(args[0], str) and callable(args[1]):
                act = QAction(args[0])
                try:
                    act.triggered.connect(args[1])
                except Exception:
                    pass
            elif len(args) >= 2:
                text = args[1] if not isinstance(args[0], str) else args[0]
                act = QAction(text)
                slot = args[2] if len(args) > 2 else (args[1] if callable(args[1]) else None)
                if slot is not None:
                    try:
                        act.triggered.connect(slot)
                    except Exception:
                        pass
            else:
                act = QAction(str(args[0]) if args else "")
        self._actions.append(act)
        self._children.append(act)
        return act
    def addMenu(self, title):
        m = title if isinstance(title, QMenu) else QMenu(str(title), self)
        self._children.append(m)
        return m
    def addSeparator(self):
        act = QAction("")
        act._separator = True
        self._actions.append(act)
        return act
    def insertAction(self, before, action):
        try:
            idx = self._actions.index(before)
            self._actions.insert(idx, action)
        except ValueError:
            self._actions.insert(0, action)
        self._children.append(action)
        return action
    def insertSeparator(self, before):
        return self.insertAction(before, self.addSeparator())
    def insertMenu(self, before, menu):
        m = menu if isinstance(menu, QMenu) else QMenu(str(menu), self)
        act = QAction(m._props.get('text', ''))
        act.setMenu(m)
        self.insertAction(before, act)
        return m
    def removeAction(self, action):
        try:
            self._actions.remove(action)
        except ValueError:
            pass
    def actions(self):
        return list(self._actions)
    def clear(self):
        self._actions = []
    def exec(self, *a): return None
    def popup(self, *a): pass


class QListWidget(QWidget):
    _widget_type = 'list'
    currentRowChanged = pyqtSignal(int)
    currentItemChanged = pyqtSignal(object, object)
    itemClicked = pyqtSignal(object)
    itemSelectionChanged = pyqtSignal()

    # Nested enum namespaces scripts reach for through QListView.
    class ViewMode:
        ListMode = 0
        IconMode = 1
    class Flow:
        LeftToRight = 0
        TopToBottom = 1
    class Movement:
        Static = 0
        Free = 1
        Snap = 2
    class ResizeMode:
        Fixed = 0
        Adjust = 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        self._item_objs = []
        self._set('currentRow', -1, send=False)
    def addItem(self, item):
        # Scripts pass either a string or a QListWidgetItem; keep both the
        # renderer's plain text list and the item object in sync.
        if isinstance(item, str) or not hasattr(item, 'text'):
            obj = _make_list_item(item)
        else:
            obj = item
        self._item_objs.append(obj)
        self._items.append(str(item if isinstance(item, str) else obj.text()))
        self._set('items', list(self._items))
        try:
            self._model_signal('rowsInserted', len(self._items) - 1, len(self._items) - 1)
        except Exception:
            pass
    def addItems(self, items):
        for i in items: self.addItem(i)
    def clear(self):
        self._items = []
        self._item_objs = []
        self._set('items', [])
        self._model_signal('modelReset')
    def count(self): return len(self._items)

    def sizeHintForRow(self, row):
        return 24

    def sizeHintForColumn(self, col):
        return 120

    def setUniformItemSizes(self, b):
        self._uniform = bool(b)

    def item(self, i):
        if not (0 <= i < len(self._item_objs)):
            return None
        obj = self._item_objs[i]
        # Keep the renderer's text list in sync when a script edits the item.
        if hasattr(obj, 'setText') and not getattr(obj, '_shim_hooked', False):
            try:
                _orig_set = obj.setText

                def set_text(t, _orig=_orig_set, _i=i):
                    _orig(t)
                    self._items[_i] = str(t)
                    self._set('items', list(self._items))

                obj.setText = set_text
                obj._shim_hooked = True
            except Exception:
                pass
        return obj

    def takeItem(self, row):
        if 0 <= row < len(self._items):
            self._items.pop(row)
            obj = self._item_objs.pop(row)
            self._set('items', list(self._items))
            self._model_signal('rowsRemoved', row, row)
            return obj
        return None
    def row(self, item):
        try:
            return self._item_objs.index(item)
        except ValueError:
            return -1
    def model(self):
        m = self.__dict__.get('_model')
        if m is None:
            m = _ItemModel(self)
            self.__dict__['_model'] = m
        return m
    def setModel(self, m):
        self.__dict__['_model'] = m
    def _model_signal(self, name, *a):
        m = self.__dict__.get('_model')
        if m is not None:
            sig = getattr(m, name)
            sig.emit(*a)
    def itemDelegate(self): return _NoOp()
    def setItemDelegate(self, d): pass
    def currentItem(self):
        i = self._props.get('currentRow', -1)
        return self.item(i)
    def currentRow(self): return self._props.get('currentRow', -1)
    def setCurrentRow(self, i):
        self._set('currentRow', i)
        self.currentRowChanged.emit(i)
    def setSelectionMode(self, m): pass
    def selectedItems(self):
        i = self._props.get('currentRow', -1)
        it = self.item(i)
        return [it] if it is not None else []
    def setCurrentItem(self, item):
        self.setCurrentRow(self.row(item))


class QListView(QListWidget):
    """Item view.

    Scripts mostly use it for its enums (ViewMode/Flow/Movement) and as a
    base class; the renderer draws it exactly like a QListWidget.
    """


class QDialog(QWidget):
    _widget_type = 'dialog'
    accepted = pyqtSignal()
    rejected = pyqtSignal()
    Accepted = 1
    Rejected = 0

    class DialogCode(_Enum):
        Rejected = 0
        Accepted = 1

    def exec(self):
        # Modal dialogs keep the script inside a nested event loop until the
        # window is closed, like Qt does.
        self._result = 1
        self._set('visible', True, send=False)
        self.show()
        started = time.time()
        while self._props.get('visible', True):
            _drain_events()
            if time.time() - started > 3600:
                break
            time.sleep(0.02)
        return getattr(self, '_result', 1)

    def exec_(self):
        return self.exec()

    def accept(self):
        self._result = 1
        self.accepted.emit()
        self.close()

    def reject(self):
        self._result = 0
        self.rejected.emit()
        self.close()

    def setModal(self, m): pass
    def setResult(self, r): self._result = r
    def result(self): return getattr(self, '_result', 1)


def _request_files(mode, caption='', directory='', filter_text='', multiple=False):
    """Show the host file picker and block until it answers.

    Android cannot hand a content:// URI to Python, so the host resolves the
    choice to a real filesystem path (or copies it into the app sandbox).
    Events keep being pumped meanwhile so the script's own windows stay
    responsive while the picker is open.
    """
    if not _server_port:
        return []
    rid = next(_ids)
    done = threading.Event()
    _acks[rid] = done
    _file_results.pop(rid, None)
    _send({'t': 'filedialog', 'mode': mode, 'caption': str(caption),
           'directory': str(directory or ''), 'filter': str(filter_text or ''),
           'multiple': bool(multiple), 'requestId': rid})
    deadline = time.time() + 900
    while not done.is_set():
        _drain_events()
        if time.time() > deadline:
            break
        # Keep the GUI loop alive: process pending events, then idle briefly.
        try:
            app = _app
            if app is not None:
                app.processEvents()
        except Exception:
            pass
        time.sleep(0.02)
    _acks.pop(rid, None)
    return list(_file_results.pop(rid, []) or [])


class QFileDialog(metaclass=_CompatMeta):
    class FileMode(_Enum):
        AnyFile = 0
        ExistingFile = 1
        Directory = 2
        ExistingFiles = 3

    class AcceptMode(_Enum):
        AcceptOpen = 0
        AcceptSave = 1

    class Option(_Enum):
        ShowDirsOnly = 1
        DontResolveSymlinks = 2
        ReadOnly = 4
        DontConfirmOverwrite = 8
        DontUseNativeDialog = 16

    class DialogCode(_Enum):
        Rejected = 0
        Accepted = 1

    def __init__(self, parent=None, caption='', directory='', filter=''):
        self._parent = parent
        self._caption = caption
        self._directory = directory
        self._filter = filter
        self._mode = QFileDialog.FileMode.AnyFile
        self._accept = QFileDialog.AcceptMode.AcceptOpen
        self._selected = []

    def setWindowTitle(self, t): self._caption = t
    def setDirectory(self, d): self._directory = str(d)
    def setNameFilter(self, f): self._filter = f
    def setNameFilters(self, f): self._filter = (f[0] if f else '')
    def setFileMode(self, m): self._mode = m
    def setAcceptMode(self, m): self._accept = m
    def setOption(self, *a): pass
    def setDefaultSuffix(self, s): pass
    def setLabelText(self, *a): pass
    def selectFile(self, p): self._selected = [str(p)]
    def selectedFiles(self): return list(self._selected)

    def exec(self):
        kind = ('dir' if int(self._mode) == 2 else
                'save' if int(self._accept) == 1 else 'open')
        multi = int(self._mode) == 3
        self._selected = _request_files(kind, self._caption, self._directory,
                                        self._filter, multi)
        return 1 if self._selected else 0

    def exec_(self):
        return self.exec()

    @staticmethod
    def getOpenFileName(parent=None, caption='', directory='', filter='', *a, **k):
        paths = _request_files('open', caption, directory, filter, False)
        return (paths[0] if paths else '', filter)

    @staticmethod
    def getOpenFileNames(parent=None, caption='', directory='', filter='', *a, **k):
        paths = _request_files('open', caption, directory, filter, True)
        return (paths, filter)

    @staticmethod
    def getSaveFileName(parent=None, caption='', directory='', filter='', *a, **k):
        paths = _request_files('save', caption, directory, filter, False)
        return (paths[0] if paths else '', filter)

    @staticmethod
    def getExistingDirectory(parent=None, caption='', directory='', *a, **k):
        paths = _request_files('dir', caption, directory, '', False)
        return paths[0] if paths else ''


class QColorDialog(metaclass=_CompatMeta):
    @staticmethod
    def getColor(initial=None, parent=None, title=''):
        return initial or QColor(255, 255, 255)


class QFont(metaclass=_CompatMeta):
    def __init__(self, family='', pointSize=10, *a):
        self._family = family
        self._point_size = pointSize
        self._bold = False
        self._italic = False
        self._underline = False
        self._strikeout = False
        self._pixel_size = -1
    def setFamily(self, f): self._family = f
    def family(self): return self._family
    def setPointSize(self, s): self._point_size = s
    def pointSize(self): return self._point_size
    def setPointSizeF(self, s): self._point_size = s
    def pointSizeF(self): return float(self._point_size)
    def setPixelSize(self, s): self._pixel_size = s
    def pixelSize(self): return self._pixel_size
    def setBold(self, b): self._bold = b
    def bold(self): return self._bold
    def setItalic(self, b): self._italic = b
    def italic(self): return self._italic
    def setUnderline(self, b): self._underline = b
    def underline(self): return self._underline
    def setStrikeOut(self, b): self._strikeout = b
    def strikeOut(self): return self._strikeout
    def setWeight(self, w): self._bold = bool(w)
    def weight(self): return 75 if self._bold else 50
    def setStyleName(self, s): pass
    def setFamily(self, f): self._family = f


class QIcon:
    def __init__(self, *a):
        self._source = a[0] if a else None

    def isNull(self): return False
    def pixmap(self, *a): return QPixmap()
    def addPixmap(self, *a): pass
    def setThemeName(self, n): pass
    def themeName(self): return ''
    def actualSize(self, *a):
        try:
            return QSize(16, 16)
        except Exception:
            return None

    @staticmethod
    def fromTheme(name, fallback=None):
        return QIcon(name)


def _install_flat_aliases(cls, namespaces):
    """Add Qt5-style flat enum members (``Qt.AlignCenter``).

    PyQt6 moved every enum into a nested namespace, but a lot of community
    scripts still use the flat spelling. Aliasing keeps both forms working
    without an explicit ``_EnumVal`` fallback that would silently return 0.
    """
    for ns in namespaces:
        inner = vars(cls).get(ns)
        if not isinstance(inner, type):
            continue
        for name, value in list(vars(inner).items()):
            if name.startswith('_') or name.startswith('py'):
                continue
            if name not in vars(cls):
                try:
                    setattr(cls, name, value)
                except Exception:
                    pass


_install_flat_aliases(Qt, [n for n, v in vars(Qt).items() if isinstance(v, type)])
_install_flat_aliases(QImage, ['Format', 'AspectRatioMode', 'Transformation'])
_install_flat_aliases(QFrame, ['Shape', 'Shadow'])
_install_flat_aliases(QSizePolicy, ['Policy'])
_install_flat_aliases(QTextCursor, ['MoveOperation', 'SelectionType'])
_install_flat_aliases(QPainter, ['RenderHint', 'CompositionMode'])


# Extended API surface (value types, item views, extra dialogs). Imported last
# because _compat builds on the classes defined above.
from ._compat import *  # noqa: E402,F401
from ._compat import _install_module_getattr  # noqa: E402,F401

# Only export classes/functions defined here (or re-exported deliberately):
# a plain dir() would also leak os/json/socket/... into scripts that do
# `from PyQt6.QtWidgets import *`.
__all__ = [n for n, v in list(globals().items())
           if not n.startswith('_') and (isinstance(v, type) or callable(v)
                                         or n in ('PYQT_VERSION_STR', 'QT_VERSION_STR',
                                                  'PYQT_VERSION'))]

