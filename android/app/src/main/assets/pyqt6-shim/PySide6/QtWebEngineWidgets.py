"""PySide6.QtWebEngineWidgets facade backed by the PyQt6 shim."""
from PyQt6.QtWebEngineWidgets import *  # noqa: F401,F403
from PyQt6._shim import _install_module_getattr

__getattr__ = _install_module_getattr(globals())