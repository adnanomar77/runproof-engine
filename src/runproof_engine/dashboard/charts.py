"""Server-side SVG chart generators for the dashboard.

Every chart is produced as plain SVG markup with semantic CSS classes so
that the surrounding page stylesheet can theme it (light/dark) without
shipping any JavaScript chart library or external CDN assets.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from html import escape

STATUS_COLORS = {
    "verified": "#3fb950",
    "verified_with_boundaries": "#2e86de",
    "verified_with_warnings": "#d29922",
    "failed": "#f85149",
    "blocked": "#8b949e",
    "non_reproducible": "#db6d28",
    "unknown": "#6e7681",
}


def _color_for(status: str) -> str:
    return STATUS_COLORS.get(status, STATUS_COLORS["unknown"])


def status_donut(counts: dict[str, int], size: int = 220, stroke: int = 26) -> str:
    """Render a donut chart of run statuses.

    ``counts`` maps a status string to a non-negative integer. A flat
    single-color ring is returned when there is nothing to show so that the
    layout never collapses on an empty workspace.
    """
    total = sum(max(0, value) for value in counts.values())
    radius = (size - stroke) / 2
    center = size / 2
    circumference = 2 * 3.141592653589793 * radius

    if total == 0:
        return (
            f'<svg viewBox="0 0 {size} {size}" class="donut donut--empty" role="img" '
            f'aria-label="No runs recorded">'
            f'<circle cx="{center}" cy="{center}" r="{radius}" fill="none" '
            f'stroke="currentColor" stroke-opacity="0.12" stroke-width="{stroke}"/>'
            f"</svg>"
        )

    segments: list[str] = []
    offset = 0.0
    for status, value in sorted(counts.items(), key=lambda item: -item[1]):
        if value <= 0:
            continue
        fraction = value / total
        dash = circumference * fraction
        gap = circumference - dash
        segments.append(
            f'<circle class="donut__segment" data-status="{escape(status)}" '
            f'cx="{center}" cy="{center}" r="{radius}" fill="none" '
            f'stroke="{_color_for(status)}" stroke-width="{stroke}" '
            f'stroke-dasharray="{dash:.2f} {gap:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" '
            f'transform="rotate(-90 {center} {center})"/>'
        )
        offset += dash

    return (
        f'<svg viewBox="0 0 {size} {size}" class="donut" role="img" '
        f'aria-label="Status distribution">'
        f'{"".join(segments)}'
        f'<text x="{center}" y="{center - 4}" class="donut__total" '
        f'text-anchor="middle">{total}</text>'
        f'<text x="{center}" y="{center + 18}" class="donut__caption" '
        f'text-anchor="middle">runs</text>'
        f"</svg>"
    )


def status_legend(counts: dict[str, int]) -> str:
    """Render an HTML legend that pairs each status with its count."""
    total = sum(max(0, value) for value in counts.values())
    if total == 0:
        return ""
    rows: list[str] = []
    for status, value in sorted(counts.items(), key=lambda item: -item[1]):
        if value <= 0:
            continue
        percent = value / total * 100
        rows.append(
            f'<li class="legend__item">'
            f'<span class="legend__swatch" style="background:{_color_for(status)}"></span>'
            f'<span class="legend__label">{escape(status.replace("_", " "))}</span>'
            f'<span class="legend__count">{value}</span>'
            f'<span class="legend__percent">{percent:.0f}%</span>'
            f"</li>"
        )
    return f'<ul class="legend">{"".join(rows)}</ul>'


def activity_bars(values: Iterable[tuple[str, int]], width: int = 760, height: int = 160) -> str:
    """Render a compact bar chart of run counts per label.

    ``values`` is an iterable of ``(label, count)`` pairs. Bars use the
    current text color with low opacity so that they blend with either
    theme without extra configuration.
    """
    items = list(values)
    if not items:
        return (
            f'<svg viewBox="0 0 {width} {height}" class="bars bars--empty" '
            f'role="img" aria-label="No activity">'
            f"</svg>"
        )
    max_value = max(1, max(count for _, count in items))
    padding_x = 8
    padding_bottom = 26
    chart_height = height - padding_bottom
    slot = (width - padding_x * 2) / len(items)
    bar_width = max(4.0, slot * 0.62)

    parts: list[str] = []
    for index, (label, count) in enumerate(items):
        bar_height = (count / max_value) * (chart_height - 12)
        x = padding_x + slot * index + (slot - bar_width) / 2
        y = chart_height - bar_height
        parts.append(
            f'<rect class="bars__bar" x="{x:.2f}" y="{y:.2f}" '
            f'width="{bar_width:.2f}" height="{bar_height:.2f}" rx="4">'
            f"<title>{escape(label)}: {count}</title></rect>"
        )
        if index % max(1, len(items) // 6) == 0:
            parts.append(
                f'<text class="bars__label" x="{x + bar_width / 2:.2f}" '
                f'y="{height - 6}" text-anchor="middle">{escape(label)}</text>'
            )
    return (
        f'<svg viewBox="0 0 {width} {height}" class="bars" role="img" '
        f'aria-label="Activity over time">{"".join(parts)}</svg>'
    )


def build_status_counts(statuses: Iterable[str]) -> dict[str, int]:
    """Count occurrences of each status."""
    counter = Counter(status or "unknown" for status in statuses)
    return dict(counter)
