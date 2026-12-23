"""PySide6.QtCore facade backed by the PyQt6 shim."""
from PyQt6.QtCore import *  # noqa: F401,F403
from PyQt6._shim import (
    pyqtSignal, pyqtSlot, pyqtProperty, _install_module_getattr,
)

# PySide6 public decorator spellings.
Signal = pyqtSignal
Slot = pyqtSlot
Property = pyqtProperty
__version__ = "6.7.0"

__getattr__ = _install_module_getattr(globals())