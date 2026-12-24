"""Import-level sanity test for the PyQt6 shim (runs on a desktop Python).

Checks that every name scripts import at module level exists, that all
emulated PyQt6 submodules import, and that a small widget tree can be built
without a connected Android UI.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHIM_ROOT = os.path.join(HERE, "..", "android", "app", "src", "main", "assets",
                         "pyqt6-shim")
sys.path.insert(0, os.path.abspath(SHIM_ROOT))

# Names collected by tools/script_compat_sweep.py from the script repository.
SCRIPT_NAMES = """
PYQT_VERSION_STR QAbstractItemView QAbstractTableModel QByteArray QColorSpace
QConicalGradient QCursor QDesktopServices QDialogButtonBox QDockWidget
QDoubleValidator QDrag QDragEnterEvent QDropEvent QEventLoop QFileSystemModel
QFontComboBox QFontMetrics QFontMetricsF QFormLayout QGraphicsEllipseItem
QGraphicsLineItem QGraphicsObject QGraphicsPathItem QGraphicsRectItem
QGuiApplication QHeaderView QImageReader QInputDialog QKeyEvent QKeySequence
QLineF QLinearGradient QListWidgetItem QMimeData QModelIndex QPainterPathStroker
QPalette QPlainTextEdit QPoint QPolygon QPolygonF QProgressDialog
QRadialGradient QRect QRectF QResizeEvent QScrollBar QShortcut QSize
QSortFilterProxyModel QSpacerItem QStatusBar QStyle QStyleFactory QStyleOption
QStyleOptionGraphicsItem QStyleOptionSlider QStyleOptionSpinBox
QStyledItemDelegate QSvgRenderer QTabBar QTableView QTableWidget
QTableWidgetItem QTextBrowser QToolButton QToolTip QTransform QTreeView
QTreeWidget QTreeWidgetItem QUndoCommand QUndoStack QUrl QVariantAnimation
QWebEngineView pyqtSlot
""".split()

SUBMODULES = ["QtCore", "QtGui", "QtWidgets", "QtSvg", "QtNetwork", "QtTest",
              "QtDBus", "QtWebEngineWidgets", "QtOpenGL", "QtPrintSupport"]


def main():
    import PyQt6
    from PyQt6 import QtCore, QtGui, QtWidgets

    failures = []

    # Scripts call ensure_installed("PyQt6", ">=6.4"); the dist-info version
    # must match the shim's reported Qt/PyQt version.
    try:
        from importlib import metadata as _metadata
        shim_version = tuple(int(p) for p in
                             _metadata.version("PyQt6").split(".")[:2])
        if shim_version < (6, 4):
            failures.append(f"PyQt6 metadata version too old: {shim_version}")
    except Exception as e:
        failures.append(f"PyQt6 metadata check: {type(e).__name__}: {e}")
    ns = {}
    for mod in SUBMODULES:
        try:
            __import__("PyQt6." + mod)
        except Exception as e:
            failures.append(f"import PyQt6.{mod}: {type(e).__name__}: {e}")

    for name in SCRIPT_NAMES:
        if not hasattr(QtWidgets, name):
            failures.append(f"missing from PyQt6.QtWidgets: {name}")

    # star-import must not leak stdlib modules
    star = {}
    exec("from PyQt6.QtWidgets import *", star)
    for leaked in ("os", "sys", "json", "socket", "threading", "time"):
        if leaked in star:
            failures.append(f"star import leaked module: {leaked}")

    # Build a representative widget tree (no socket server attached).
    app = QtWidgets.QApplication([])
    win = QtWidgets.QMainWindow()
    win.setWindowTitle("test")
    central = QtWidgets.QWidget()
    win.setCentralWidget(central)
    v = QtWidgets.QVBoxLayout()
    tabs = QtWidgets.QTabWidget()

    page = QtWidgets.QWidget()
    form = QtWidgets.QFormLayout()
    combo = QtWidgets.QComboBox()
    combo.addItems(["a", "b"])
    form.addRow("Mode", combo)
    spin = QtWidgets.QSpinBox()
    spin.setRange(0, 10)
    form.addRow("Count", spin)
    tool = QtWidgets.QToolButton()
    tool.setText("go")
    form.addRow(tool)
    page.setLayout(form)
    tabs.addTab(page, "Settings")

    tree = QtWidgets.QTreeWidget()
    tree.setHeaderLabels(["Name", "Value"])
    top = QtWidgets.QTreeWidgetItem(["root", "1"])
    top.addChild(QtWidgets.QTreeWidgetItem(["child", "2"]))
    tree.addTopLevelItem(top)
    tabs.addTab(tree, "Tree")

    table = QtWidgets.QTableWidget(2, 2)
    table.setHorizontalHeaderLabels(["A", "B"])
    table.setItem(0, 0, QtWidgets.QTableWidgetItem("x"))
    tabs.addTab(table, "Table")

    box = QtWidgets.QDialogButtonBox(
        QtWidgets.QDialogButtonBox.StandardButton.Ok
        | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
    assert box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok) is not None

    v.addWidget(tabs)
    v.addWidget(box)
    central.setLayout(v)

    status = QtWidgets.QStatusBar()
    status.showMessage("ready")

    # nested enum access must not explode
    _ = QtWidgets.QStyle.StandardPixmap.SP_FileIcon
    _ = QtGui.QImage.Format.Format_RGB32

    # --- widget API behaviour used by community script GUIs ----------------
    # Font metrics, QStyle, scroll bars and item models must return real
    # objects: scripts call them during __init__ and a None kills the GUI.
    metrics = QtWidgets.QLabel("x").fontMetrics()
    if not isinstance(metrics.horizontalAdvance("Region Strength"), int):
        failures.append("fontMetrics().horizontalAdvance() is not an int")
    icon = QtWidgets.QWidget().style().standardIcon(
        QtWidgets.QStyle.StandardPixmap.SP_DialogOkButton)
    if icon is None or icon.isNull():
        failures.append("style().standardIcon() returned a null icon")

    scroll_host = QtWidgets.QWidget()
    bar = scroll_host.verticalScrollBar()
    seen_values = []
    bar.valueChanged.connect(seen_values.append)
    bar.setRange(0, 500)
    bar.setValue(42)
    if bar.value() != 42 or bar.minimum() != 0 or bar.maximum() != 500:
        failures.append("scroll bar range/value not tracked")
    if seen_values != [42]:
        failures.append("scroll bar valueChanged did not fire")
    if any(c is bar for c in scroll_host._children):
        failures.append("internal scroll bar leaked into the widget tree")

    listw = QtWidgets.QListWidget()
    model = listw.model()
    inserted = []
    model.rowsInserted.connect(lambda first, last: inserted.append((first, last)))
    listw.addItem("one")
    listw.addItem(QtWidgets.QListWidgetItem("two"))
    if model.rowCount() != 2 or inserted != [(0, 0), (1, 1)]:
        failures.append("QListWidget model rowsInserted/rowCount mismatch")
    if listw.item(0).text() != "one":
        failures.append("QListWidget.item() does not return a text item")
    listw.item(1).setText("TWO")
    if listw._props.get("items") != ["one", "TWO"]:
        failures.append("QListWidgetItem.setText does not update the render props")
    if listw.takeItem(0).text() != "one" or model.rowCount() != 1:
        failures.append("QListWidget.takeItem broken")

    # A detached layout attached later must still propagate parents so that
    # ``widget.parentWidget().layout()`` works (osc-multi-night-stacking).
    outer = QtWidgets.QVBoxLayout()
    form2 = QtWidgets.QFormLayout()
    check = QtWidgets.QCheckBox("stack")
    form2.addRow("Option", check)
    outer.addLayout(form2)
    host = QtWidgets.QWidget()
    host.setLayout(outer)
    if check.parentWidget() is not host or host.layout() is not outer:
        failures.append("nested layout did not propagate parentWidget()")
    side = QtWidgets.QHBoxLayout(host)
    side.insertWidget(side.indexOf(check), QtWidgets.QLabel("x"))
    if side.count() != 1:
        failures.append("insertWidget(indexOf(...)) with -1 index failed")

    # Qt static application helpers.
    QtWidgets.QApplication.processEvents()
    QtGui.QGuiApplication.processEvents()
    centre = QtWidgets.QApplication.primaryScreen().availableGeometry().center()
    if not (hasattr(centre, "x") and isinstance(centre.x(), int)):
        failures.append("primaryScreen().availableGeometry().center() broken")

    # Combo box model: scripts disable individual entries (Starless) and read
    # the model back (Workflow_Companion).
    cmb = QtWidgets.QComboBox()
    cmb.addItems(["a", "b", "c"])
    cmodel = cmb.model()
    if cmodel.rowCount() != 3 or cmb.findText("c") != 2:
        failures.append("QComboBox model/findText mismatch")
    entry = cmodel.item(0)
    if entry is None or entry.text() != "a":
        failures.append("QComboBox.model().item() missing")
    entry.setEnabled(False)
    if entry.isEnabled():
        failures.append("QComboBox item setEnabled ignored")
    cmb.setItemText(1, "B")
    if cmb.itemText(1) != "B" or cmb._props.get("items") != ["a", "B", "c"]:
        failures.append("QComboBox.setItemText not reflected in props")

    # --- PySide6 facade ----------------------------------------------------
    # Many community scripts import PySide6 (Signal/Slot/Property spellings);
    # the facade must re-export the same classes so probes and runtime behave
    # identically, and report metadata that satisfies ensure_installed().
    try:
        import PySide6
        from importlib import metadata as _metadata
        from PySide6 import QtCore as PQtCore
        from PySide6 import QtGui as PQtGui
        from PySide6 import QtWidgets as PQtWidgets
        import shiboken6

        if PySide6.__version__ != "6.7.0":
            failures.append(f"PySide6 version: {PySide6.__version__!r}")
        for dist in ("PySide6", "shiboken6"):
            ver = tuple(int(p) for p in
                        _metadata.version(dist).split(".")[:2])
            if ver < (6, 4):
                failures.append(f"{dist} metadata version too old: {ver}")
        for sub in PySide6._SUBMODULES:
            try:
                __import__("PySide6." + sub)
            except Exception as e:
                failures.append(f"import PySide6.{sub}: "
                                f"{type(e).__name__}: {e}")
        if (PQtCore.Signal is not QtCore.pyqtSignal
                or PQtCore.Slot is not QtCore.pyqtSlot
                or PQtCore.Property is not QtCore.pyqtProperty):
            failures.append("PySide6 Signal/Slot/Property aliases mismatch")
        if (PQtWidgets.QMessageBox is not QtWidgets.QMessageBox
                or PQtGui.QImage is not QtGui.QImage):
            failures.append("PySide6 facade does not re-export shim classes")
        if shiboken6.isValid(None) or not shiboken6.isValid(object()):
            failures.append("shiboken6.isValid wrong")

        class _FacadeObject(PQtCore.QObject):
            sig = PQtCore.Signal(int)

            def __init__(self):
                super().__init__()
                self.got = []
                self.sig.connect(self.got.append)

            @PQtCore.Slot(int)
            def on_sig(self, value):
                self.got.append(value)

            @PQtCore.Property(int)
            def value(self):
                return 1

        fobj = _FacadeObject()
        if not callable(fobj.on_sig) or fobj.value != 1:
            failures.append("PySide6 Slot/Property decorators returned None")
        fobj.sig.emit(7)
        if fobj.got != [7]:
            failures.append("PySide6 Signal connect/emit broken")

        events = []

        class _FacadeThread(PQtCore.QThread):
            def run(self):
                events.append("run")

        fthread = _FacadeThread()
        fthread.started.connect(lambda: events.append("started"))
        fthread.finished.connect(lambda: events.append("finished"))
        fthread.start()
        fthread.wait(3000)
        if events != ["started", "run", "finished"]:
            failures.append(f"PySide6 QThread lifecycle: {events}")

        if PQtWidgets.QListWidget().viewport() is None:
            failures.append("viewport() returned None")

        fmb = PQtWidgets.QMessageBox()
        fmb.setStandardButtons(
            PQtWidgets.QMessageBox.StandardButton.Yes
            | PQtWidgets.QMessageBox.StandardButton.No)
        fmb.setDefaultButton(PQtWidgets.QMessageBox.StandardButton.No)
        custom = fmb.addButton(
            "Custom", PQtWidgets.QMessageBox.ButtonRole.AcceptRole)
        if (fmb.clickedButton() is not custom
                or fmb.defaultButton() != PQtWidgets.QMessageBox.StandardButton.No
                or fmb.exec() != int(PQtWidgets.QMessageBox.StandardButton.No)):
            failures.append("QMessageBox buttons/exec return values broken")
        fbox = PQtWidgets.QDialogButtonBox()
        fbox.setStandardButtons(
            PQtWidgets.QDialogButtonBox.StandardButton.Ok
            | PQtWidgets.QDialogButtonBox.StandardButton.Cancel)
        if fbox.button(PQtWidgets.QDialogButtonBox.StandardButton.Ok) is None:
            failures.append("QDialogButtonBox bitmask buttons broken")

        ev = PQtCore.QEvent(PQtCore.QEvent.Type.Timer)
        if ev.type() != int(PQtCore.QEvent.Type.Timer):
            failures.append("QEvent(Type) not stored")
        ftimer = PQtCore.QTimer()
        ftimer.setSingleShot(True)
        if not ftimer.isSingleShot():
            failures.append("QTimer single-shot flag not stored")

        fimage = PQtGui.QImage()
        fimage._flipH = True
        flipped = fimage.flipped(QtCore.Qt.Orientation.Horizontal)
        if flipped is fimage or getattr(flipped, "_flipH", False):
            failures.append("QImage.flipped did not toggle the flip flag")

        clipboard = PQtWidgets.QApplication.clipboard()
        clipboard.setText("clip")
        if PQtGui.QClipboard is None or clipboard.text() != "clip":
            failures.append("QApplication.clipboard() broken")
    except Exception as e:
        failures.append(f"PySide6 facade: {type(e).__name__}: {e}")

    import json
    payload = json.dumps(win.to_json())
    if len(payload) < 50:
        failures.append("tree json unexpectedly small")

    if failures:
        print("FAILED")
        for f in failures:
            print(" -", f)
        return 1
    print(f"OK: {len(SCRIPT_NAMES)} script names present, "
          f"{len(SUBMODULES)} submodules, tree json {len(payload)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
