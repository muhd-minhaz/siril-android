from ._shim import *  # noqa: F401,F403

# Fall back to tolerant stub classes for Qt names the shim does not model.
from ._shim import _install_module_getattr as _install_getattr
__getattr__ = _install_getattr(globals())
