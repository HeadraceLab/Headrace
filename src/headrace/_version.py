"""The version of Headrace, defined once: a leaf module that imports nothing, so a module that reads the version does
not import the package's __init__.py (the package re-exports it as headrace.__version__)."""

__version__ = "0.1.0"
