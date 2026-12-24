"""Minimal shiboken6 stand-in for the PySide6 facade."""

__version__ = "6.7.0"


def isValid(obj):
    return obj is not None


def delete(obj):
    return None


def wrapInstance(ptr, base):
    if isinstance(ptr, base):
        return ptr
    try:
        return base()
    except Exception:
        return ptr


def getCppPointer(obj):
    return (0,)


def createdByPython(obj):
    return True


def ownedByPython(obj):
    return True


def dump(obj):
    return str(obj)


class Shiboken:
    @staticmethod
    def getCppPointer(obj):
        return (0,)

    @staticmethod
    def isValid(obj):
        return obj is not None

    @staticmethod
    def delete(obj):
        return None

    @staticmethod
    def wrapInstance(ptr, base):
        return wrapInstance(ptr, base)

    @staticmethod
    def createdByPython(obj):
        return True

    @staticmethod
    def ownedByPython(obj):
        return True