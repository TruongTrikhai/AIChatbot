"""Provision corrections over the immutable v1 document-level intervals."""

from datetime import date

POINT = "38-2013-QH13_D57_K3_de"
ORIGINAL = POINT + "_v1"
AMENDMENT = "41-2024-QH15_D139_K2_v1"
# 41/2024/QH15 articles 139(2), 140(1), 74/2025/QH15 articles 54-55.
CHANGE = date(2025, 7, 1)
END = date(2026, 1, 1)


def excluded_versions(last_day: int):
    return (ORIGINAL,) if last_day >= CHANGE.toordinal() else ()


def corrected_interval(row, span):
    start, stop = span
    if row.get("version_id") == ORIGINAL:
        stop = min(stop, CHANGE.toordinal())
    return start, stop
