"""Pure-Python India Post DIGIPIN 4x4 hierarchical grid encoder/decoder.

Covers lat 2.5N-38.5N, lon 63.5E-99.5E at 10 levels (~3.8m x 3.8m at level 10).
"""

GRID = [
    ["F", "C", "9", "8"],
    ["J", "3", "2", "7"],
    ["K", "4", "5", "6"],
    ["L", "M", "P", "T"],
]

LAT_MIN, LAT_MAX = 2.5, 38.5
LNG_MIN, LNG_MAX = 63.5, 99.5

_POS = {
    GRID[r][c]: (r, c)
    for r in range(4)
    for c in range(4)
}


def encode(lat: float, lng: float, precision: int = 10) -> str:
    """Encode (lat, lng) into a DIGIPIN code of length `precision` (1..10)."""
    if not (LAT_MIN <= lat <= LAT_MAX and LNG_MIN <= lng <= LNG_MAX):
        raise ValueError(f"Coordinates ({lat}, {lng}) outside India DIGIPIN bounds")
    if not (1 <= precision <= 10):
        raise ValueError("precision must be in 1..10")

    min_lat, max_lat = LAT_MIN, LAT_MAX
    min_lng, max_lng = LNG_MIN, LNG_MAX
    chars: list[str] = []

    for _ in range(precision):
        lat_div = (max_lat - min_lat) / 4.0
        lng_div = (max_lng - min_lng) / 4.0

        # Row 0 is the northernmost band
        row = int((max_lat - lat) / lat_div)
        col = int((lng - min_lng) / lng_div)
        row = min(max(row, 0), 3)
        col = min(max(col, 0), 3)

        chars.append(GRID[row][col])
        max_lat = max_lat - row * lat_div
        min_lat = max_lat - lat_div
        min_lng = min_lng + col * lng_div
        max_lng = min_lng + lng_div

    return "".join(chars)


def decode_center(code: str) -> tuple[float, float]:
    """Return center (lat, lng) of a DIGIPIN cell (hyphens ignored)."""
    clean = code.replace("-", "").upper()
    if not clean or any(ch not in _POS for ch in clean):
        raise ValueError(f"Invalid DIGIPIN code: {code}")

    min_lat, max_lat = LAT_MIN, LAT_MAX
    min_lng, max_lng = LNG_MIN, LNG_MAX

    for ch in clean:
        row, col = _POS[ch]
        lat_div = (max_lat - min_lat) / 4.0
        lng_div = (max_lng - min_lng) / 4.0
        max_lat = max_lat - row * lat_div
        min_lat = max_lat - lat_div
        min_lng = min_lng + col * lng_div
        max_lng = min_lng + lng_div

    return ((min_lat + max_lat) / 2.0, (min_lng + max_lng) / 2.0)


def format_digipin(code: str) -> str:
    """Format 10-char DIGIPIN as XXX-XXX-XXXX for readability."""
    clean = code.replace("-", "").upper()
    if len(clean) == 10:
        return f"{clean[:3]}-{clean[3:6]}-{clean[6:]}"
    return clean
