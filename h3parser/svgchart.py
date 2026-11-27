"""Графики в SVG без внешних зависимостей (только стандартная библиотека).

Одна функция line_chart покрывает и линии, и ступенчатые графики (города,
золото): точка рисуется по индексу дня, значения нормируются на общий максимум.
"""
from xml.sax.saxutils import escape

FONT = "font-family=\"-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif\""


def _nice_max(value):
    if value <= 0:
        return 1
    exp = 0
    v = float(value)
    while v >= 10:
        v /= 10
        exp += 1
    for mult in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if v <= mult:
            return mult * (10 ** exp)
    return 10 ** (exp + 1)


def _fmt(value):
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1000:
        return f"{value / 1000:.0f}k"
    return f"{value:.0f}"


def line_chart(path, labels, series, *, title="", y_label="", markers=(),
               bands=(), width=1100, height=430, legend=True, y_fmt=_fmt):
    n = len(labels)
    left, right, top, bottom = 64, 18, 56, 48
    plot_w = width - left - right
    plot_h = height - top - bottom

    values = [v for s in series for v in s["values"] if v is not None]
    y_max = _nice_max(max(values) if values else 1)

    def x_at(i):
        return left + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)

    def y_at(v):
        return top + plot_h - plot_h * (v / y_max if y_max else 0)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" {FONT}>',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{left}" y="26" font-size="15" fill="#333">{escape(title)}</text>',
    ]

    # подсветка периодов
    for start, end in bands:
        x0, x1 = x_at(start), x_at(end)
        parts.append(
            f'<rect x="{x0:.1f}" y="{top}" width="{max(x1 - x0, 1):.1f}" height="{plot_h}" '
            f'fill="#000000" fill-opacity="0.05"/>')

    # сетка и подписи оси Y
    steps = 5
    for k in range(steps + 1):
        value = y_max * k / steps
        y = y_at(value)
        stroke = "#e6e6e6" if k else "#bdbdbd"
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" '
                     f'stroke="{stroke}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" font-size="11" fill="#777" '
                     f'text-anchor="end">{escape(y_fmt(value))}</text>')

    # подписи оси X
    every = max(1, n // 12)
    for i in range(0, n, every):
        x = x_at(i)
        parts.append(f'<text x="{x:.1f}" y="{top + plot_h + 18}" font-size="10" fill="#777" '
                     f'text-anchor="middle">{escape(str(labels[i]))}</text>')
    if n > 1 and (n - 1) % every:
        x = x_at(n - 1)
        parts.append(f'<text x="{x:.1f}" y="{top + plot_h + 18}" font-size="10" fill="#777" '
                     f'text-anchor="middle">{escape(str(labels[-1]))}</text>')

    # маркеры-события
    for marker in markers:
        idx = marker["index"]
        if not 0 <= idx < n:
            continue
        x = x_at(idx)
        label = marker.get("label", "")
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" '
                     f'stroke="#9e9e9e" stroke-width="1" stroke-dasharray="3 3"/>')
        if label:
            anchor = "end" if x > left + plot_w * 0.6 else "start"
            dx = -4 if anchor == "end" else 4
            parts.append(f'<text x="{x + dx:.1f}" y="{top + 12}" font-size="10" fill="#666" '
                         f'text-anchor="{anchor}">{escape(label)}</text>')

    # линии
    for item in series:
        vals = item["values"]
        pts = [f"{x_at(i):.1f},{y_at(v):.1f}" for i, v in enumerate(vals) if v is not None]
        if not pts:
            continue
        dash = f' stroke-dasharray="{item["dash"]}"' if item.get("dash") else ""
        if item.get("fill"):
            area = (f"M {pts[0]} L " + " L ".join(pts) +
                    f" L {x_at(n - 1):.1f},{y_at(0):.1f} L {x_at(0):.1f},{y_at(0):.1f} Z")
            parts.append(f'<path d="{area}" fill="{item["color"]}" fill-opacity="0.10"/>')
        parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{item["color"]}" '
                     f'stroke-width="{item.get("width", 2)}" stroke-linejoin="round"{dash}/>')

    # оси
    parts.append(f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" '
                 f'y2="{top + plot_h}" stroke="#bdbdbd" stroke-width="1"/>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" '
                 f'stroke="#bdbdbd" stroke-width="1"/>')
    if y_label:
        parts.append(f'<text x="{left}" y="{top - 8}" font-size="11" fill="#777">{escape(y_label)}</text>')

    # легенда
    if legend:
        x = left
        y = top - 26
        for item in series:
            dash = ' stroke-dasharray="4 3"' if item.get("dash") else ""
            parts.append(f'<line x1="{x}" y1="{y}" x2="{x + 18}" y2="{y}" '
                         f'stroke="{item["color"]}" stroke-width="{item.get("width", 2)}"{dash}/>')
            parts.append(f'<text x="{x + 23}" y="{y + 4}" font-size="11" fill="#444">'
                         f'{escape(item["name"])}</text>')
            x += 30 + int(len(item["name"]) * 6.2)

    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    return path
