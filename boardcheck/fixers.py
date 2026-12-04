"""安全的文件级修复。

只做"机械且可逆"的两类修复，且默认 dry-run：
- remove-dangling-wire：删除悬空导线（WIRE 组 + 其 LINE 段 + 挂在该组上的 ATTR）；
- mark-no-connect：给悬空引脚补 NO_CONNECT 属性（等价于在编辑器里点"不连接"）。

修复直接改 `.esch2` 文本，改前自动备份；改完可用
`lceda-pro format validate --file <path>` 校验，再让编辑器重新加载。
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from .eprj3 import Page, Project, Record, parse_source_file
from .nets import build_nets

__all__ = ["Change", "plan_fixes", "apply_fixes", "find_dangling_wires", "find_floating_pins"]


@dataclass
class Change:
    kind: str
    summary: str
    source: Path
    remove_ids: list[str] = field(default_factory=list)
    add_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "summary": self.summary,
            "source": str(self.source),
            "remove": len(self.remove_ids),
            "add": len(self.add_lines),
        }


def find_dangling_wires(page: Page) -> list[str]:
    counts: dict[tuple[float, float], int] = {}
    for wire in page.wires:
        for x1, y1, x2, y2 in wire.segments:
            for pt in ((round(x1, 2), round(y1, 2)), (round(x2, 2), round(y2, 2))):
                counts[pt] = counts.get(pt, 0) + 1
    pin_points = {(round(p.x, 2), round(p.y, 2)) for p in page.pins}
    out: list[str] = []
    for wire in page.wires:
        dangling = False
        for x1, y1, x2, y2 in wire.segments:
            for x, y in ((x1, y1), (x2, y2)):
                pt = (round(x, 2), round(y, 2))
                if counts.get(pt, 0) <= 1 and pt not in pin_points:
                    dangling = True
        if dangling and wire.ident not in out:
            out.append(wire.ident)
    return out


def find_floating_pins(page: Page) -> list:
    connected = {p.ident for net in page.nets() for p in net.pins}
    return [p for p in page.pins if p.ident not in connected and not p.no_connect]


def _max_ticket(records: list[Record]) -> int:
    return max([r.ticket or 0 for r in records] + [1])


def _new_id(existing: set[str]) -> str:
    while True:
        candidate = secrets.token_hex(8)
        if candidate not in existing:
            return candidate


def _no_connect_line(pin, ticket: int, ident: str) -> str:
    body = {
        "x": pin.x,
        "y": pin.y,
        "rotation": 0,
        "color": None,
        "fontFamily": None,
        "fontSize": None,
        "fontWeight": None,
        "italic": None,
        "underline": None,
        "strikeout": None,
        "align": "LEFT_BOTTOM",
        "value": "yes",
        "keyVisible": False,
        "valueVisible": True,
        "key": "NO_CONNECT",
        "fillColor": None,
        "parentId": pin.ident,
        "zIndex": ticket,
        "locked": False,
        "yAxisDirection": "up",
    }
    head = {"type": "ATTR", "ticket": ticket, "id": ident}
    return json.dumps(head, ensure_ascii=False) + "||" + json.dumps(body, ensure_ascii=False) + "|"


def plan_fixes(project: Project, kinds: set[str] | None = None) -> list[Change]:
    """根据工程当前状态生成修复计划（不落盘）。"""
    kinds = kinds or {"remove-dangling-wire", "mark-no-connect"}
    changes: list[Change] = []
    for sch in project.schematics:
        for page in sch.pages:
            if not page.wires:
                continue
            source = page.source
            if source is None or not source.exists():
                continue

            dangling = find_dangling_wires(page) if "remove-dangling-wire" in kinds else []
            if dangling:
                for wire_id in dangling:
                    changes.append(
                        Change(
                            kind="remove-dangling-wire",
                            summary=f"{sch.name}/{page.name}: 删除悬空导线组 {wire_id}",
                            source=source,
                            remove_ids=[wire_id],
                        )
                    )

            if "mark-no-connect" in kinds:
                # 先把待删的导线排除，再判断谁最终会悬空
                remaining = [w for w in page.wires if w.ident not in set(dangling)]
                connected = {p.ident for net in build_nets(page.pins, remaining) for p in net.pins}
                pins = [p for p in page.pins if p.ident not in connected and not p.no_connect]
                if pins:
                    records = [r for doc in parse_source_file(source) for r in doc.records]
                    ticket = _max_ticket(records) + 1
                    existing = {str(r.id) for r in records if r.id}
                    lines = []
                    for i, pin in enumerate(pins):
                        ident = _new_id(existing)
                        existing.add(ident)
                        lines.append(_no_connect_line(pin, ticket + i, ident))
                    names = ", ".join(p.label for p in pins)
                    changes.append(
                        Change(
                            kind="mark-no-connect",
                            summary=f"{sch.name}/{page.name}: 给 {names} 补 No-Connect",
                            source=source,
                            add_lines=lines,
                        )
                    )
    return changes


def apply_fixes(changes: list[Change], backup: bool = True) -> dict:
    """按计划改文件；同一个文件的多条改动合并成一次写入。"""
    by_file: dict[Path, list[Change]] = {}
    for change in changes:
        by_file.setdefault(change.source, []).append(change)

    touched: list[str] = []
    for source, items in by_file.items():
        text = source.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        remove_ids = {rid for item in items for rid in item.remove_ids}

        kept: list[str] = []
        for line in lines:
            rec = Record.from_line(line)
            if rec is None:
                kept.append(line)
                continue
            drop = False
            if rec.id and str(rec.id) in remove_ids:
                drop = True
            # 挂在这些导线组上的 ATTR（网络名等）一起删掉
            parent = rec.body.get("parentId") or rec.body.get("lineGroup")
            if parent and str(parent) in remove_ids:
                drop = True
            if not drop:
                kept.append(line)

        added = [line for item in items for line in item.add_lines]
        if backup:
            source.with_suffix(source.suffix + ".bak").write_text(text, encoding="utf-8")
        source.write_text("\n".join(kept + added) + "\n", encoding="utf-8")
        touched.append(str(source))

    return {
        "files": touched,
        "changes": [c.to_dict() for c in changes],
        "removedLines": sum(len(c.remove_ids) for c in changes),
        "addedLines": sum(len(c.add_lines) for c in changes),
    }