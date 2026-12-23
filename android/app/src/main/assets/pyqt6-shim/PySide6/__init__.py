"""PySide6 compatibility facade for the Siril Android Qt shim.

The Compose UI is backed by the same implementation as the PyQt6 shim;
this package only adds the PySide6 spellings (Signal/Slot/Property,
version metadata and the flat enum access it permits).
"""

__version__ = "6.7.0"
__version_info__ = (6, 7, 0)

_SUBMODULES = (
    "QtCore", "QtGui", "QtWidgets", "QtSvg", "QtNetwork", "QtDBus",
    "QtTest", "QtOpenGL", "QtOpenGLWidgets", "QtPrintSupport",
    "QtStateMachine", "QtWebEngineCore", "QtWebEngineWidgets", "QtXml",
    "QtSql", "QtConcurrent", "QtQml", "QtQuick", "QtQuickWidgets",
    "QtWebChannel", "QtWebSockets", "Qt3DCore", "Qt3DRender", "QtCharts",
    "QtDataVisualization",
)


def __getattr__(name):
    if name in _SUBMODULES:
        import importlib
        mod = importlib.import_module("PySide6." + name)
        globals()[name] = mod
        return mod
    raise AttributeError(f"module 'PySide6' has no attribute {name!r}")