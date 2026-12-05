"""Cards: small structured answers drawn beside the companion.

A card is a tidy little panel — a checklist, a table, a bar chart, a timeline
or a flow diagram — instead of a wall of text. The model proposes one with the
``show_card`` tool; this module validates it and renders a plain-text fallback
for the chat transcript.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CARD_KINDS = ("text", "checklist", "table", "bars", "timeline", "flow")

MAX_TITLE = 120
MAX_ITEMS = 40
MAX_COLUMNS = 8
MAX_ROWS = 60


@dataclass
class TextCard:
    title: str = ""
    text: str = ""
    kind: str = field(default="text", init=False)


@dataclass
class ChecklistCard:
    title: str = ""
    items: list[dict] = field(default_factory=list)
    kind: str = field(default="checklist", init=False)


@dataclass
class TableCard:
    title: str = ""
    columns: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    kind: str = field(default="table", init=False)


@dataclass
class BarsCard:
    title: str = ""
    items: list[dict] = field(default_factory=list)
    unit: str = ""
    kind: str = field(default="bars", init=False)


@dataclass
class TimelineCard:
    title: str = ""
    items: list[dict] = field(default_factory=list)
    kind: str = field(default="timeline", init=False)


@dataclass
class FlowCard:
    title: str = ""
    nodes: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)
    kind: str = field(default="flow", init=False)


Card = TextCard | ChecklistCard | TableCard | BarsCard | TimelineCard | FlowCard
_INDEX = {cls.kind: cls for cls in (TextCard, ChecklistCard, TableCard, BarsCard, TimelineCard, FlowCard)}


def _one_line(value: Any, limit: int = MAX_TITLE) -> str:
    return " ".join(str(value or "").split())[:limit]


def _items(raw: Any, limit: int = MAX_ITEMS) -> list:
    return list(raw) if isinstance(raw, list) else []


def card_from_dict(data: dict) -> Card:
    """Validate and normalise a card payload from the model."""
    if not isinstance(data, dict):
        raise ValueError("A card has to be an object.")
    kind = _one_line(data.get("kind"), 20).lower()
    if kind not in _INDEX:
        raise ValueError(f"Card kind must be one of {', '.join(CARD_KINDS)}.")
    title = _one_line(data.get("title"), MAX_TITLE)

    if kind == "text":
        text = str(data.get("text") or "").strip()[:8000]
        if not text:
            raise ValueError("A text card needs text.")
        return TextCard(title=title, text=text)

    if kind == "checklist":
        items = []
        for raw in _items(data.get("items")):
            text = _one_line(raw.get("text") if isinstance(raw, dict) else raw, 300)
            if text:
                items.append({"text": text, "done": bool(raw.get("done")) if isinstance(raw, dict) else False})
        if not items:
            raise ValueError("A checklist needs items.")
        return ChecklistCard(title=title, items=items)

    if kind == "table":
        columns = [_one_line(c, 80) for c in _items(data.get("columns"), MAX_COLUMNS)][:MAX_COLUMNS]
        if not columns:
            raise ValueError("A table needs column names.")
        rows = []
        for raw in _items(data.get("rows"), MAX_ROWS)[:MAX_ROWS]:
            if not isinstance(raw, list):
                continue
            cells = [_one_line(c, 300) for c in raw][: len(columns)]
            if cells:
                cells += [""] * (len(columns) - len(cells))
                rows.append(cells)
        return TableCard(title=title, columns=columns, rows=rows)

    if kind == "bars":
        items = []
        for raw in _items(data.get("items")):
            if not isinstance(raw, dict):
                continue
            label = _one_line(raw.get("label"), 80)
            try:
                value = float(raw.get("value"))
            except (TypeError, ValueError):
                continue
            if label:
                items.append({"label": label, "value": value, "max": raw.get("max")})
        if not items:
            raise ValueError("A bar chart needs items with values.")
        return BarsCard(title=title, items=items, unit=_one_line(data.get("unit"), 16))

    if kind == "timeline":
        items = []
        for raw in _items(data.get("items")):
            if not isinstance(raw, dict):
                continue
            label = _one_line(raw.get("title"), 120)
            if label:
                items.append(
                    {
                        "title": label,
                        "detail": _one_line(raw.get("detail"), 300),
                        "when": _one_line(raw.get("when"), 60),
                    }
                )
        if not items:
            raise ValueError("A timeline needs items.")
        return TimelineCard(title=title, items=items)

    nodes = []
    for raw in _items(data.get("nodes")):
        if not isinstance(raw, dict):
            continue
        node_id = _one_line(raw.get("id"), 40)
        label = _one_line(raw.get("label"), 120)
        if node_id and label:
            nodes.append({"id": node_id, "label": label, "note": _one_line(raw.get("note"), 200)})
    if not nodes:
        raise ValueError("A flow needs nodes.")
    edges = []
    ids = {n["id"] for n in nodes}
    for raw in _items(data.get("edges"), 80):
        if not isinstance(raw, dict):
            continue
        a, b = _one_line(raw.get("from"), 40), _one_line(raw.get("to"), 40)
        if a in ids and b in ids:
            edges.append({"from": a, "to": b, "label": _one_line(raw.get("label"), 60)})
    return FlowCard(title=title, nodes=nodes, edges=edges)


def card_to_dict(card: Card) -> dict:
    from dataclasses import asdict

    return asdict(card)


def card_to_text(card: Card) -> str:
    lines = [f"**{card.title}**"] if card.title else []
    if isinstance(card, TextCard):
        lines.append(card.text)
    elif isinstance(card, ChecklistCard):
        lines += [f"- [{'x' if it.get('done') else ' '}] {it['text']}" for it in card.items]
    elif isinstance(card, TableCard):
        lines.append(" | ".join(card.columns))
        lines.append(" | ".join("---" for _ in card.columns))
        lines += [" | ".join(row) for row in card.rows]
    elif isinstance(card, BarsCard):
        for it in card.items:
            bar = "█" * max(1, min(20, round(20 * it["value"] / max(1.0, float(it.get("max") or 0 or _max_of(card))))))
            lines.append(f"- {it['label']}: {it['value']:g}{card.unit} {bar}")
    elif isinstance(card, TimelineCard):
        for it in card.items:
            when = f"{it['when']} — " if it.get("when") else ""
            detail = f" ({it['detail']})" if it.get("detail") else ""
            lines.append(f"- {when}{it['title']}{detail}")
    elif isinstance(card, FlowCard):
        by_id = {n["id"]: n["label"] for n in card.nodes}
        for n in card.nodes:
            lines.append(f"- {n['label']}" + (f": {n['note']}" if n.get("note") else ""))
        for e in card.edges:
            arrow = f" —{e['label']}→ " if e.get("label") else " → "
            lines.append(f"  {by_id.get(e['from'], e['from'])}{arrow}{by_id.get(e['to'], e['to'])}")
    return "\n".join(lines)


def _max_of(card: BarsCard) -> float:
    return max([it["value"] for it in card.items] or [1.0])


__all__ = [
    "CARD_KINDS",
    "BarsCard",
    "Card",
    "ChecklistCard",
    "FlowCard",
    "TableCard",
    "TextCard",
    "TimelineCard",
    "card_from_dict",
    "card_to_dict",
    "card_to_text",
]
