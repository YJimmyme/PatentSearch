"""純 SVG 圖表產生器（無外部相依，瀏覽器直接渲染、中文無字型問題）。

提供水平長條圖、折線圖、熱力圖三種基本圖型，
輸出為可直接內嵌進 HTML 的 ``<svg>`` 字串。
"""

from __future__ import annotations

import html
from typing import Dict, List, Sequence, Tuple

# 主色與序列色（藍色系為主，輔以對比色）
PRIMARY = "#2563eb"
SERIES_COLORS = ["#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed"]
GRID = "#e5e7eb"
TEXT = "#374151"
TEXT_LIGHT = "#6b7280"

_FONT = ("font-family=\"'Noto Sans TC','Microsoft JhengHei','PingFang TC',"
         "'Segoe UI',sans-serif\"")


def _esc(s) -> str:
    return html.escape(str(s), quote=True)


def _text_w(s: str, font_size: int) -> float:
    """估算字串的顯示寬度（CJK 全形、拉丁半形）。"""
    w = 0.0
    for ch in str(s):
        w += font_size * (1.0 if ord(ch) > 0x2E7F else 0.62)
    return w


def _empty(msg: str = "（無資料）") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="60">'
            f'<text x="16" y="36" fill="{TEXT_LIGHT}" font-size="14" {_FONT}>'
            f'{_esc(msg)}</text></svg>')


def _lerp_color(t: float) -> str:
    """0..1 → 淺藍到深藍的漸層色。"""
    t = max(0.0, min(1.0, t))
    c0 = (239, 246, 255)   # #eff6ff
    c1 = (30, 64, 175)     # #1e40af
    r, g, b = (round(a + (b_ - a) * t) for a, b_ in zip(c0, c1))
    return f"rgb({r},{g},{b})"


def hbar_chart(items: Sequence[Tuple[str, float]], width: int = 760,
               color: str = PRIMARY, value_fmt: str = "{:g}") -> str:
    """水平長條圖。items = [(標籤, 數值), ...]，由上而下依序繪製。"""
    items = [(str(k), v) for k, v in items if v is not None]
    if not items:
        return _empty()
    fs = 13
    row_h, gap, pad = 24, 6, 10
    label_w = min(280, max(_text_w(k, fs) for k, _ in items) + 12)
    value_w = 56
    bar_area = width - label_w - value_w - pad * 2
    vmax = max(v for _, v in items) or 1
    height = pad * 2 + len(items) * (row_h + gap) - gap

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
             f'height="{height}" viewBox="0 0 {width} {height}" role="img">']
    y = pad
    for label, value in items:
        bar_w = max(2, bar_area * value / vmax)
        cy = y + row_h / 2
        parts.append(
            f'<text x="{label_w - 6:.0f}" y="{cy:.0f}" text-anchor="end" '
            f'dominant-baseline="middle" font-size="{fs}" fill="{TEXT}" {_FONT}>'
            f'{_esc(_ellipsis(label, 22))}</text>'
        )
        parts.append(
            f'<rect x="{label_w:.0f}" y="{y}" width="{bar_w:.1f}" '
            f'height="{row_h}" rx="3" fill="{color}" fill-opacity="0.85"/>'
        )
        parts.append(
            f'<text x="{label_w + bar_w + 6:.1f}" y="{cy:.0f}" '
            f'dominant-baseline="middle" font-size="{fs - 1}" '
            f'fill="{TEXT_LIGHT}" {_FONT}>{_esc(value_fmt.format(value))}</text>'
        )
        y += row_h + gap
    parts.append("</svg>")
    return "".join(parts)


def line_chart(x_labels: Sequence, series: Dict[str, Sequence[float]],
               width: int = 760, height: int = 300) -> str:
    """折線圖。series = {"系列名": [對應每個 x 的數值], ...}"""
    x_labels = list(x_labels)
    series = {k: list(v) for k, v in series.items() if any(v)}
    if not x_labels or not series:
        return _empty()
    fs = 12
    pad_l, pad_r, pad_t, pad_b = 46, 16, 30, 34
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    vmax = max(max(v) for v in series.values()) or 1
    vmax = _nice_ceiling(vmax)
    n = len(x_labels)

    def px(i: int) -> float:
        return pad_l + (plot_w * i / max(n - 1, 1))

    def py(v: float) -> float:
        return pad_t + plot_h * (1 - v / vmax)

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
             f'height="{height}" viewBox="0 0 {width} {height}" role="img">']
    # 網格與 Y 軸刻度
    ticks = 4
    for i in range(ticks + 1):
        v = vmax * i / ticks
        yy = py(v)
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" '
                     f'y2="{yy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{yy:.1f}" text-anchor="end" '
                     f'dominant-baseline="middle" font-size="{fs}" '
                     f'fill="{TEXT_LIGHT}" {_FONT}>{v:g}</text>')
    # X 軸標籤（過密時抽樣）
    step = max(1, n // 12)
    for i in range(0, n, step):
        parts.append(f'<text x="{px(i):.1f}" y="{height - pad_b + 18}" '
                     f'text-anchor="middle" font-size="{fs}" '
                     f'fill="{TEXT_LIGHT}" {_FONT}>{_esc(x_labels[i])}</text>')
    # 折線
    for si, (name, values) in enumerate(series.items()):
        color = SERIES_COLORS[si % len(SERIES_COLORS)]
        pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(values))
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" '
                     f'stroke-width="2.5" stroke-linejoin="round"/>')
        for i, v in enumerate(values):
            parts.append(f'<circle cx="{px(i):.1f}" cy="{py(v):.1f}" r="3" '
                         f'fill="{color}"/>')
        # 圖例
        lx = pad_l + si * 140
        parts.append(f'<rect x="{lx}" y="8" width="12" height="12" rx="2" '
                     f'fill="{color}"/>')
        parts.append(f'<text x="{lx + 18}" y="18" font-size="{fs}" '
                     f'fill="{TEXT}" {_FONT}>{_esc(name)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def heatmap(row_labels: Sequence, col_labels: Sequence,
            matrix: Sequence[Sequence[float]], width: int = 760,
            cell_h: int = 30) -> str:
    """熱力圖。matrix[row][col]，顏色深度依數值比例。"""
    rows = [str(r) for r in row_labels]
    cols = [str(c) for c in col_labels]
    if not rows or not cols or not matrix:
        return _empty()
    fs = 12
    label_w = min(240, max(_text_w(r, fs) for r in rows) + 12)
    pad, col_head_h = 8, 56
    cell_w = max(34, (width - label_w - pad * 2) / len(cols))
    total_w = label_w + cell_w * len(cols) + pad * 2
    total_h = col_head_h + cell_h * len(rows) + pad * 2
    vmax = max((v for row in matrix for v in row), default=0) or 1

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" '
             f'height="{total_h:.0f}" viewBox="0 0 {total_w:.0f} {total_h:.0f}" '
             f'role="img">']
    # 欄標題（斜 40 度避免重疊）
    for j, c in enumerate(cols):
        cx = label_w + cell_w * j + cell_w / 2
        parts.append(
            f'<text x="{cx:.1f}" y="{col_head_h - 8}" font-size="{fs}" '
            f'fill="{TEXT}" {_FONT} text-anchor="start" '
            f'transform="rotate(-40 {cx:.1f} {col_head_h - 8})">'
            f'{_esc(_ellipsis(c, 12))}</text>'
        )
    for i, r in enumerate(rows):
        yy = col_head_h + cell_h * i
        parts.append(
            f'<text x="{label_w - 6:.0f}" y="{yy + cell_h / 2:.1f}" '
            f'text-anchor="end" dominant-baseline="middle" font-size="{fs}" '
            f'fill="{TEXT}" {_FONT}>{_esc(_ellipsis(r, 18))}</text>'
        )
        for j in range(len(cols)):
            v = matrix[i][j] if j < len(matrix[i]) else 0
            xx = label_w + cell_w * j
            fill = _lerp_color(v / vmax) if v else "#f9fafb"
            parts.append(
                f'<rect x="{xx:.1f}" y="{yy}" width="{cell_w - 2:.1f}" '
                f'height="{cell_h - 2}" rx="3" fill="{fill}"/>'
            )
            if v:
                tcolor = "#ffffff" if v / vmax > 0.55 else TEXT
                parts.append(
                    f'<text x="{xx + (cell_w - 2) / 2:.1f}" '
                    f'y="{yy + cell_h / 2:.1f}" text-anchor="middle" '
                    f'dominant-baseline="middle" font-size="{fs - 1}" '
                    f'fill="{tcolor}" {_FONT}>{v:g}</text>'
                )
    parts.append("</svg>")
    return "".join(parts)


def _ellipsis(s: str, max_chars: int) -> str:
    s = str(s)
    return s if len(s) <= max_chars else s[: max_chars - 1] + "…"


def _nice_ceiling(v: float) -> float:
    """把最大值往上取到好看的刻度（1/2/5 × 10^n）。"""
    if v <= 4:
        return max(4, v)
    mag = 1
    while v > 10:
        v /= 10.0
        mag *= 10
    for nice in (1, 2, 4, 5, 10):
        if v <= nice:
            return nice * mag
    return 10 * mag
