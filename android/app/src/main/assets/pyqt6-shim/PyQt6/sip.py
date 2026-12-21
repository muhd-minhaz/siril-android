"""Stand-in for the ``sip`` helper module that ships with PyQt6.

Mostly used for lifetime checks (``sip.isdeleted``) and occasionally for
``sip.delete``. The shim objects are plain Python objects and never deleted
behind a script's back, so ``isdeleted`` is always false.
"""


def isdeleted(obj):
    return False


def delete(obj):
    return None


def unwrapinstance(obj):
    return obj


def wrapinstance(ptr, base):
    if isinstance(ptr, base):
        return ptr
    try:
        return base()
    except Exception:
        return ptr


def gettype(obj):
    return type(obj)


def transfer(*args, **kwargs):
    return None


# Metaclass hooks probed by qtpy/pyqtgraph style enum promotion. The shim
# classes are ordinary Python classes, so ``type`` is the right stand-in.
wrappertype = type
wrapper = object
simplewrapper = type
