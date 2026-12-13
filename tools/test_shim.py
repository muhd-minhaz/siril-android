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
