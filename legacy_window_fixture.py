"""
TEST-ONLY FIXTURE (V3.6)

The legacy E4 runner tests were written for the Zach window
(241 s, target "Zach") and read DROP_START / DROP_END /
TARGET_NAME through runner_v3's module globals, which come
from config.py.

When config.py points to a different target/window (e.g.
Marin, 1470 s), those tests would no longer exercise the
behaviour they were written for.

pin_legacy_e4_window() patches ONLY the in-memory module
attributes of the given modules for the current test
process. It never touches config.py on disk and is never
imported by production code.
"""

from datetime import datetime


LEGACY_TARGET_NAME = "Zach"
LEGACY_DROP_START = datetime(2026, 10, 13, 1, 20, 51)
LEGACY_DROP_END = datetime(2026, 10, 13, 1, 24, 52)


def pin_legacy_e4_window(*modules):
    for module in modules:
        for name, value in (
            ("TARGET_NAME", LEGACY_TARGET_NAME),
            ("DROP_START", LEGACY_DROP_START),
            ("DROP_END", LEGACY_DROP_END),
        ):
            if hasattr(module, name):
                setattr(module, name, value)
