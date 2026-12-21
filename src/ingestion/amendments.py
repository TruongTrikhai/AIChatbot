"""Reviewed corrections over v1. Preserve original source IDs and immutable index payloads."""

from datetime import date

POINT = "38-2013-QH13_D57_K3_de"
ORIGINAL = POINT + "_v1"
AMENDMENT = "41-2024-QH15_D139_K2_v1"
CHANGE = date(2025, 7, 1)
END = date(2026, 1, 1)
POPULATION = date(2026, 7, 1)
AUTHORITY = date(2026, 9, 26)
RECRUITMENT = date(2026, 11, 15)
OCR_CHANGE = date(2027, 3, 1)

# Art. 139(1-2), 140(1) of 41/2024. Each passage contains the replacement text.
REPLACEMENTS = {ORIGINAL: AMENDMENT}
for clause, point in zip(
    ("42_K7", "43_K1", "44_K2_db", "49_K3", "49_K5", "53_K3"),
    ("a", "b", "c", "d", "dd", "e"),
    strict=True,
):
    REPLACEMENTS[f"84-2015-QH13_D{clause}_v1"] = f"41-2024-QH15_D139_K1_d{point}_v1"

# 18/VBHN-VPQH (2026) is a reading source. It cannot be cited as a v1 primary chunk.
CONSOLIDATED = {
    "45-2019-QH14_D59_K2_da": (END, 56268, "124/2025 Đ43 K1 a"),
    "45-2019-QH14_D61_K3": (END, 58131, "124/2025 Đ43 K1 b"),
    "45-2019-QH14_D139_K1": (POPULATION, 122182, "113/2025 Đ29 K1"),
    "45-2019-QH14_D154_K8a": (END, 136423, "71/2025 Đ49 K4"),
}
VBHN = "18-VBHN-2026"
VBHN_URL = "https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-18-vbhn-vpqh-468971.htm"
STOPS = {vid: CHANGE for vid in REPLACEMENTS}
STOPS.update(
    {pid + "_v1": values[0] for pid, values in CONSOLIDATED.items() if not pid.endswith("_K8a")}
)

# Art. 66(2-3) of 283/2026. The shared paragraph 61(2) names two officials.
# Withhold the inseparable passage during the gap, without dating the other office's powers.
DECREE = "283-2026-ND-CP_D"
STARTS = {
    DECREE + part + "_v1": AUTHORITY
    for part in ("63_K11", "61_K2", "61_K2_da", "61_K2_db", "61_K2_dc", "61_K2_dd", "61_K2_ddd")
}
STARTS.update(
    {
        DECREE + part + "_v1": RECRUITMENT
        for part in (
            "7_K2_de",
            "7_K2_dg",
            "7_K2_dh",
            "14",
            "14_K1",
            "14_K2",
            "14_K3",
            "14_K4",
            "14_K5",
            "14_K5_da",
            "14_K5_db",
        )
    }
)

# 52/2026 arts 1,5 and 57/2026 art 1. OCR is a negative signal only.
# A replaced subtree is withheld. An added child blocks only its old list header,
# so that an exact lookup for an unchanged sibling remains available.
CHANGED = {
    "45-2019-QH14": """
        12_K2 21_K5 52_K2 53_K4 54 56_K5 60_K2 61_K4 73_K4 76_K5 77 92_K2 92_K3
        107_K4 112_K3 116 119_K1 119_K3 119_K4 119_K5 133_K1 142_K1 143_K3 145_K3
        145_K4 146_K2 147_K3 151_K1_db 151_K1_dd 160_K2 177_K3 181_K2 181_K3
        185_K2_da 185_K3_db 202_K3 205_K3 211 213_K2 213_K3 214 215 216
    """,
    "74-2025-QH15": "27_K4 28 51_K2_db 51_K3_dc",
    "84-2015-QH13": """
        6_K4_dc 7_K2_db 7_K2_de 10_K8 10_K10 12_K4 14_K1 14_K4 14_K5 14_K6
        14_K7 14_K8 22_K2 23_K4 24_K3 28_K2 30_K2 32_K3_dd 33 34_K1_db 34_K1_dd
        35 36_K1 36_K2 36_K3 36_K4 36_K5 37_K1 37_K2 37_K3 37_K4 38_K11 39_K5
        40_K2 48_K3 49_K3 49_K5 51_K2 53_K3 57_K4 58_K4 67_K2_dc 68_K3 71_K2
        74_K4_ddd 74_K5_db 77_K4 80_K3 81_K1_da 81_K2 83_K1 83_K2 84_K7 85_K2
        85_K5 85_K8 85_K9 85_K10 87 88_K1 88_K2 89 91_K1_da
    """,
}
FUTURE = {f"{doc}_D{part}" for doc, parts in CHANGED.items() for part in parts.split()}
HEADERS = {
    "45-2019-QH14_D56",
    "45-2019-QH14_D57",
    "45-2019-QH14_D112_K1",
    "84-2015-QH13_D6_K1",
    "84-2015-QH13_D6_K3",
    "84-2015-QH13_D12",
    "84-2015-QH13_D30",
    "84-2015-QH13_D82",
    "84-2015-QH13_D84",
}
FUTURE_QUOTES = {new for old, new in REPLACEMENTS.items() if old[:-3] in FUTURE}
BOUNDARIES = frozenset((*STOPS.values(), *STARTS.values(), OCR_CHANGE))


def held(vid):
    if not vid.endswith("_v1"):
        return False
    pid = vid[:-3]
    if vid in FUTURE_QUOTES or pid in HEADERS:
        return True
    while "_" in pid:
        if pid in FUTURE:
            return True
        pid = pid.rsplit("_", 1)[0]
    return False


def excluded_versions(last_day: int, first_day=None):
    first = last_day if first_day is None else first_day
    blocked = {vid for vid, start in STARTS.items() if first < start.toordinal()}
    blocked.update(vid for vid, stop in STOPS.items() if last_day >= stop.toordinal())
    return frozenset(blocked)


def corrected_interval(row, span):
    start, stop = span
    vid = row.get("version_id", "")
    if vid in STARTS:
        start = max(start, STARTS[vid].toordinal())
    if vid in STOPS:
        stop = min(stop, STOPS[vid].toordinal())
    if held(vid):
        stop = min(stop, OCR_CHANGE.toordinal())
    return start, stop
