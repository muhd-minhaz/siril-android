"""Version information for sirilpy package."""

# Version of the sirilpy module bundled with this build. Kept in sync with
# siril/python_module/pyproject.toml. The module is shipped as a plain
# directory (no dist-info metadata), so importlib.metadata lookup fails and
# the hard-coded fallback below is what scripts actually see.
_FALLBACK_VERSION = "1.0.26"

try:  # import from the packaging specification
    from importlib.metadata import metadata, PackageNotFoundError
    meta = metadata("sirilpy")
    __version__ = meta.get("version", _FALLBACK_VERSION)
    __author__ = meta.get("author", "unknown")
    __license__ = meta.get("license", "unknown")
    if not __version__ or __version__ == "unknown":
        __version__ = _FALLBACK_VERSION
except (ImportError, PackageNotFoundError):
    # Specific exceptions rather than general Exception
    __version__ = _FALLBACK_VERSION
    __author__ = "unknown"
    __license__ = "unknown"

__copyright__ = " (c) Team free-astro 2024-2025"  # not a standard metadata
