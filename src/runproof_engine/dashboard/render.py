"""HTML rendering helpers for the RunProof dashboard.

Every string that comes from a manifest is escaped before being inserted
into markup. No external assets are referenced, so the dashboard renders
identically offline.
"""

from __future__ import annotations

from datetime import datetime
from html import escape

_e = escape

ICONS: dict[str, str] = {
    "overview": (
        '<rect x="3" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="14" width="7" height="7" rx="1.5"/>'
        '<rect x="3" y="14" width="7" height="7" rx="1.5"/>'
    ),
    "runs": (
        '<line x1="8" y1="6" x2="21" y2="6"/>'
        '<line x1="8" y1="12" x2="21" y2="12"/>'
        '<line x1="8" y1="18" x2="21" y2="18"/>'
        '<line x1="3" y1="6" x2="3.01" y2="6"/>'
        '<line x1="3" y1="12" x2="3.01" y2="12"/>'
        '<line x1="3" y1="18" x2="3.01" y2="18"/>'
    ),
    "compare": (
        '<path d="M3 6h18M3 12h18M3 18h12"/>'
        '<circle cx="19" cy="18" r="3"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41'
        'M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'
    ),
    "moon": '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
    "copy": (
        '<rect x="9" y="9" width="13" height="13" rx="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="8"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
    ),
    "layers": (
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 17 12 22 22 17"/>'
        '<polyline points="2 12 12 17 22 12"/>'
    ),
    "alert": (
        '<circle cx="12" cy="12" r="10"/>'
        '<line x1="12" y1="8" x2="12" y2="12"/>'
        '<line x1="12" y1="16" x2="12.01" y2="16"/>'
    ),
    "box": (
        '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8'
        'a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>'
    ),
    "terminal": (
        '<polyline points="4 17 10 11 4 5"/>'
        '<line x1="12" y1="19" x2="20" y2="19"/>'
    ),
    "check": '<polyline points="20 6 9 17 4 12"/>',
}


def icon(name: str, size: int = 16) -> str:
    """Render an inline SVG icon by name."""
    body = ICONS.get(name, ICONS["box"])
    return (
        f'<svg class="icon" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{body}</svg>'
    )


def badge(status: str) -> str:
    """Render a status badge."""
    raw = status or "unknown"
    raw_safe = "".join(ch for ch in raw if ch.isalnum() or ch in "_-").lower() or "unknown"
    label = raw.replace("_", " ")
    return f'<span class="badge badge--{raw_safe}">{_e(label)}</span>'


def format_duration(ms: float | None) -> str:
    """Format a millisecond duration for display."""
    if ms is None:
        return "—"
    if ms < 1000:
        return f"{ms:.0f} ms"
    if ms < 60_000:
        return f"{ms / 1000:.2f} s"
    minutes, remainder = divmod(ms / 1000, 60)
    return f"{int(minutes)}m {remainder:.1f}s"


def format_timestamp(value: str | None) -> str:
    """Format an ISO timestamp into a compact display form."""
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value
    return dt.strftime("%Y-%m-%d %H:%M UTC")


def stat_card(label: str, value: str, delta: str = "") -> str:
    """Render a single stat card."""
    delta_html = f'<div class="stat__delta">{_e(delta)}</div>' if delta else ""
    return (
        '<div class="stat">'
        f'<div class="stat__label">{_e(label)}</div>'
        f'<div class="stat__value">{_e(value)}</div>'
        f"{delta_html}</div>"
    )


def card(title: str, content: str) -> str:
    """Render a card with a title and body."""
    return (
        '<section class="card">'
        f'<h2 class="card__title">{_e(title)}</h2>'
        f"{content}</section>"
    )


def copy_button(value: str, label: str = "Copy") -> str:
    """Render a copy-to-clipboard button."""
    return (
        f'<button type="button" class="copy-button" data-copy="{_e(value)}">'
        f'{icon("copy", 12)}<span>{_e(label)}</span></button>'
    )


def empty_state(icon_name: str, title: str, text: str, action_html: str = "") -> str:
    """Render an empty-state placeholder."""
    return (
        '<div class="empty">'
        f'<div class="empty__icon">{icon(icon_name, 22)}</div>'
        f'<div class="empty__title">{_e(title)}</div>'
        f'<p class="empty__text">{_e(text)}</p>'
        f"{action_html}</div>"
    )


def sidebar(active: str, root_path: str) -> str:
    """Render the sidebar navigation."""
    items = [
        ("overview", "Overview", f"{root_path}/"),
        ("runs", "Runs", f"{root_path}/runs"),
        ("compare", "Compare", f"{root_path}/compare"),
    ]
    links: list[str] = []
    for key, label, href in items:
        cls = "sidebar__link"
        if key == active:
            cls = f"{cls} sidebar__link--active"
        links.append(
            f'<a class="{cls}" href="{_e(href)}">{icon(key)}<span>{_e(label)}</span></a>'
        )
    return (
        '<aside class="sidebar">'
        '<div class="sidebar__brand">'
        '<span class="sidebar__brand-mark">RP</span>'
        "<span>RunProof</span>"
        "</div>"
        '<div class="sidebar__section">Analyze</div>'
        f'<nav class="sidebar__nav">{"".join(links)}</nav>'
        '<div class="sidebar__footer">Local dashboard · offline</div>'
        "</aside>"
    )


def topbar(title: str) -> str:
    """Render the top bar."""
    return (
        '<header class="topbar">'
        f'<div class="topbar__title">{_e(title)}</div>'
        '<div class="topbar__actions">'
        '<button type="button" class="topbar__search" data-palette-open>'
        f'{icon("search", 14)}<span>Search runs</span><kbd>Ctrl K</kbd></button>'
        '<button type="button" class="icon-button" data-theme-toggle aria-label="Toggle theme">'
        f'{icon("moon", 16)}</button>'
        "</div></header>"
    )


def palette_html(root_path: str, runs_summary: list[dict] | None = None) -> str:
    """Render the command palette markup."""
    items: list[str] = [
        (f'<li><a class="palette__item" href="{_e(root_path)}/">'
        f'{icon("overview", 14)}<span>Overview</span></a></li>'),
        (f'<li><a class="palette__item" href="{_e(root_path)}/runs">'
        f'{icon("runs", 14)}<span>All runs</span></a></li>'),
        (f'<li><a class="palette__item" href="{_e(root_path)}/compare">'
        f'{icon("compare", 14)}<span>Compare runs</span></a></li>'),
    ]
    for run in (runs_summary or [])[:50]:
        name = str(run.get("name", ""))
        run_id = str(run.get("run_id", ""))
        status = str(run.get("status", ""))
        href = f"{root_path}/runs/{name}/{run_id}"
        items.append(
            f'<li><a class="palette__item" href="{_e(href)}">'
            f'{icon("runs", 14)}<span>{_e(name)}</span>'
            f'<span class="palette__item-hint">{_e(run_id)} · {_e(status)}</span>'
            "</a></li>"
        )
    return (
        '<div class="palette" data-palette role="dialog" aria-modal="true" '
        'aria-label="Command palette">'
        '<div class="palette__panel">'
        '<input class="palette__input" type="text" '
        'placeholder="Search runs, actions..." data-palette-input>'
        f'<ul class="palette__list" data-palette-list>{"".join(items)}</ul>'
        "</div></div>"
    )


def base_page(
    *,
    title: str,
    active: str,
    content: str,
    root_path: str = "",
    runs_summary: list[dict] | None = None,
) -> str:
    """Render a complete HTML document."""
    prefix = _e(root_path)
    return (
        '<!doctype html>\n'
        '<html lang="en" data-theme="dark">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_e(title)} · RunProof</title>\n"
        f'<link rel="stylesheet" href="{prefix}/static/dashboard.css">\n'
        "</head>\n"
        "<body>\n"
        '<div class="shell">\n'
        f"{sidebar(active, root_path)}\n"
        '<main class="main">\n'
        f"{topbar(title)}\n"
        '<section class="content">\n'
        f"{content}\n"
        "</section>\n"
        "</main>\n"
        "</div>\n"
        f"{palette_html(root_path, runs_summary)}\n"
        f'<script src="{prefix}/static/dashboard.js" defer></script>\n'
        "</body>\n"
        "</html>\n"
    )
