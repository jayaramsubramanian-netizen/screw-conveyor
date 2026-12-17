"""
core/icons.py — professional line-icon set (replaces emoji)
═══════════════════════════════════════════════════════════════════════════
A small library of stroke-based SVG icons rendered to QIcon / QPixmap in any
colour and size. Replaces the emoji that gave the UI a dated look.

    from core import icons
    lbl.setPixmap(icons.pixmap("alert-triangle", theme.WARNING, 18))
    btn.setIcon(icons.icon("moon", theme.TEXT, 20))

Icons share a 24×24 viewBox, 2 px round stroke, no fill — a coherent set.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Each entry is the inner markup of a 24×24 icon; {c} is replaced with colour.
_P = {
    # status
    "alert-triangle": '<path d="M12 3 L22 20 H2 Z"/><line x1="12" y1="9" x2="12" y2="14"/><circle cx="12" cy="17.5" r="0.6" fill="{c}"/>',
    "alert-octagon":  '<path d="M8 3 H16 L21 8 V16 L16 21 H8 L3 16 V8 Z"/><line x1="12" y1="8" x2="12" y2="13"/><circle cx="12" cy="16.5" r="0.6" fill="{c}"/>',
    "x-circle":       '<circle cx="12" cy="12" r="9"/><line x1="9" y1="9" x2="15" y2="15"/><line x1="15" y1="9" x2="9" y2="15"/>',
    "check-circle":   '<circle cx="12" cy="12" r="9"/><path d="M8 12.5 L11 15.5 L16.5 9"/>',
    "info":           '<circle cx="12" cy="12" r="9"/><line x1="12" y1="11" x2="12" y2="16"/><circle cx="12" cy="7.8" r="0.7" fill="{c}"/>',
    "lightbulb":      '<path d="M9 18 H15 M9.5 21 H14.5"/><path d="M12 3 A6 6 0 0 1 16 14 Q15 15 15 17 H9 Q9 15 8 14 A6 6 0 0 1 12 3 Z"/>',
    "zap":            '<path d="M13 2 L4 14 H11 L10 22 L20 10 H13 Z"/>',
    # nav / modules
    "screw":          '<line x1="4" y1="12" x2="20" y2="12"/><path d="M5 9 Q8 7 11 9 T17 9 M5 15 Q8 17 11 15 T17 15"/>',
    "grid":           '<rect x="3.5" y="3.5" width="7" height="7" rx="1"/><rect x="13.5" y="3.5" width="7" height="7" rx="1"/><rect x="3.5" y="13.5" width="7" height="7" rx="1"/><rect x="13.5" y="13.5" width="7" height="7" rx="1"/>',
    "sliders":        '<line x1="4" y1="8" x2="20" y2="8"/><line x1="4" y1="16" x2="20" y2="16"/><circle cx="9" cy="8" r="2.2" fill="{c}"/><circle cx="15" cy="16" r="2.2" fill="{c}"/>',
    "swirl":          '<path d="M12 12 m0 -7 a7 7 0 1 1 -5 12 a4.5 4.5 0 1 1 5 -8 a2.3 2.3 0 1 1 -1.6 4"/>',
    "thermometer":    '<path d="M12 4 a2.5 2.5 0 0 1 2.5 2.5 V14 a4 4 0 1 1 -5 0 V6.5 A2.5 2.5 0 0 1 12 4 Z"/><circle cx="12" cy="17.5" r="1.6" fill="{c}"/>',
    "snowflake":      '<line x1="12" y1="3" x2="12" y2="21"/><line x1="4" y1="7.5" x2="20" y2="16.5"/><line x1="20" y1="7.5" x2="4" y2="16.5"/>',
    "split":          '<line x1="6" y1="12" x2="12" y2="12"/><path d="M12 12 L18 7 M12 12 L18 17"/><circle cx="5" cy="12" r="1.6" fill="{c}"/>',
    "flask":          '<path d="M9 3 H15 M10 3 V9 L5 19 A1.5 1.5 0 0 0 6.4 21 H17.6 A1.5 1.5 0 0 0 19 19 L14 9 V3"/><line x1="8" y1="15" x2="16" y2="15"/>',
    "compress":       '<path d="M4 9 L12 9 L12 4 M20 9 L12 9 M4 15 L12 15 L12 20 M20 15 L12 15"/>',
    "database":       '<ellipse cx="12" cy="6" rx="7.5" ry="3"/><path d="M4.5 6 V18 A7.5 3 0 0 0 19.5 18 V6 M4.5 12 A7.5 3 0 0 0 19.5 12"/>',
    "book":           '<path d="M5 4 H16 A2 2 0 0 1 18 6 V20 H7 A2 2 0 0 1 5 18 Z"/><line x1="9" y1="8" x2="14" y2="8"/>',
    # chrome / actions
    "moon":           '<path d="M20 14 A8 8 0 1 1 10 4 A6.5 6.5 0 0 0 20 14 Z"/>',
    "sun":            '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19"/>',
    "file-text":      '<path d="M7 3 H14 L19 8 V21 H7 Z M14 3 V8 H19"/><line x1="10" y1="13" x2="16" y2="13"/><line x1="10" y1="17" x2="16" y2="17"/>',
    "gauge":          '<path d="M4 15 A8 8 0 0 1 20 15"/><line x1="12" y1="15" x2="16" y2="10"/><circle cx="12" cy="15" r="1.4" fill="{c}"/>',
    "wrench":         '<path d="M15 6 A4 4 0 1 0 19 10 L13 16 L10 17 L9 20 L4 21 L3 20 L4 15 L7 14 L8 11 Z"/>',
    "gear":           '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5 5l2.1 2.1M16.9 16.9L19 19M19 5l-2.1 2.1M7.1 16.9L5 19"/>',
    "ring":           '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3.5"/>',
    "trending-up":    '<path d="M3 17 L9 11 L13 15 L21 7"/><path d="M15 7 H21 V13"/>',
    "bar-chart":      '<line x1="4" y1="20" x2="20" y2="20"/><rect x="6" y="11" width="3" height="7"/><rect x="11" y="7" width="3" height="11"/><rect x="16" y="13" width="3" height="5"/>',
    "tag":            '<path d="M3 11 V4 H10 L21 15 L14 22 L3 11 Z"/><circle cx="7.3" cy="7.3" r="1.2" fill="{c}"/>',
    "shield":         '<path d="M12 3 L20 6 V11 Q20 18 12 21 Q4 18 4 11 V6 Z"/><path d="M9 12 L11 14 L15.5 9.5"/>',
    "flame":          '<path d="M12 3 Q16 8 13 11 Q12 7 9 9 Q5 13 8 18 A5 5 0 0 0 17 16 Q19 11 14.5 6 Q13 4.5 12 3 Z"/>',
    "layers":         '<path d="M12 3 L21 8 L12 13 L3 8 Z"/><path d="M3 12 L12 17 L21 12 M3 16 L12 21 L21 16"/>',
    "link":           '<path d="M9.5 14.5 L14.5 9.5"/><path d="M8 12 L6 14 A3 3 0 0 0 10 18 L12 16"/><path d="M16 8 L18 6 A3 3 0 0 0 14 2 L12 4"/>',
    "box":            '<path d="M12 3 L20 7 V17 L12 21 L4 17 V7 Z"/><path d="M4 7 L12 11 L20 7 M12 11 V21"/>',
    "calculator":     '<rect x="5" y="3" width="14" height="18" rx="2"/><line x1="8" y1="7" x2="16" y2="7"/><line x1="8" y1="11" x2="8" y2="11.01"/><line x1="12" y1="11" x2="12" y2="11.01"/><line x1="16" y1="11" x2="16" y2="11.01"/><line x1="8" y1="15" x2="8" y2="15.01"/><line x1="12" y1="15" x2="12" y2="15.01"/><line x1="16" y1="15" x2="16" y2="15.01"/>',
    "battery":        '<rect x="3" y="8" width="15" height="8" rx="1.5"/><line x1="20" y1="11" x2="20" y2="13"/><rect x="5.5" y="10.5" width="7" height="3" fill="{c}" stroke="none"/>',
    "sparkles":       '<path d="M12 4 L13.2 9 L18 10.5 L13.2 12 L12 17 L10.8 12 L6 10.5 L10.8 9 Z"/><path d="M18 4 L18.6 6 L20.5 6.6 L18.6 7.2 L18 9 L17.4 7.2 L15.5 6.6 L17.4 6 Z"/>',
    "ruler":          '<rect x="3" y="8" width="18" height="8" rx="1" transform="rotate(0 12 12)"/><line x1="7" y1="8" x2="7" y2="11"/><line x1="11" y1="8" x2="11" y2="11"/><line x1="15" y1="8" x2="15" y2="11"/><line x1="19" y1="8" x2="19" y2="11"/>',
    "key":            '<circle cx="8" cy="8" r="4"/><path d="M11 11 L20 20 M17 17 L19 15 M15 15 L17 13"/>',
    "activity":       '<path d="M3 12 H7 L10 4 L14 20 L17 12 H21"/>',
}

_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round">{body}</svg>')


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, size: int = 18, dpr: float = 2.0) -> QPixmap:
    """Render icon `name` in `color` at `size` px (crisp on HiDPI via dpr)."""
    body = _P.get(name)
    if body is None:
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        return pm
    svg = _SVG.format(c=color, body=body.format(c=color))
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = max(1, int(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(p, QRectF(0, 0, px, px))
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icon(name: str, color: str, size: int = 18) -> QIcon:
    return QIcon(pixmap(name, color, size))


def available() -> list[str]:
    return sorted(_P)
