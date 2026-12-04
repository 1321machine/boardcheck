"""原理图连通性：引脚 / 导线 / 网络 的离线重建。

.eprj3 不在文件里存"网表"，只存图元：
- PIN 记录在 SYMBOL 文档里，坐标相对符号原点；
- WIRE 是导线组，LINE 是组内线段（端点必须完全一致才连通）；
- 网络名是挂在 WIRE 组上的 ATTR（key=NET）；
- No-Connect 是挂在引脚上的 ATTR（key=NO_CONNECT）。

本模块把它们还原成 Net（一组引脚 + 网络名），供规则使用。
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = ["Pin", "Wire", "Net", "build_nets"]

EPS = 0.01


@dataclass
class Pin:
    ident: str  # <componentId>-<pinRecordId>
    component: str  # 器件图元 ID
    designator: str | None
    number: str | None
    x: float
    y: float
    no_connect: bool = False

    @property
    def label(self) -> str:
        return f"{self.designator or self.component}.{self.number}"


@dataclass
class Wire:
    ident: str
    net_name: str | None
    segments: list[tuple[float, float, float, float]] = field(default_factory=list)

    def endpoints(self) -> list[tuple[float, float]]:
        pts: list[tuple[float, float]] = []
        for x1, y1, x2, y2 in self.segments:
            pts.append((x1, y1))
            pts.append((x2, y2))
        return pts


@dataclass
class Net:
    key: tuple[float, float]
    pins: list[Pin] = field(default_factory=list)
    name: str | None = None
    wires: list[str] = field(default_factory=list)

    @property
    def display(self) -> str:
        if self.name:
            return self.name
        if self.pins:
            return "未命名网络(" + ", ".join(p.label for p in self.pins) + ")"
        return "未命名网络"


class _DSU:
    def __init__(self) -> None:
        self.parent: dict[tuple[float, float], tuple[float, float]] = {}

    def add(self, p: tuple[float, float]) -> None:
        self.parent.setdefault(p, p)

    def find(self, p: tuple[float, float]) -> tuple[float, float]:
        self.add(p)
        while self.parent[p] != p:
            self.parent[p] = self.parent[self.parent[p]]
            p = self.parent[p]
        return p

    def union(self, a: tuple[float, float], b: tuple[float, float]) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _q(x: float, y: float) -> tuple[float, float]:
    return (round(x / EPS) * EPS, round(y / EPS) * EPS)


def build_nets(pins: list[Pin], wires: list[Wire]) -> list[Net]:
    """把引脚与导线按"端点坐标完全一致"合并成网络。

    只有落在导线端点上的引脚才属于某个网络；完全没接线的引脚不产生网络，
    由"引脚悬空"规则负责报告。
    """
    dsu = _DSU()
    wire_points: set[tuple[float, float]] = set()
    for wire in wires:
        for x1, y1, x2, y2 in wire.segments:
            a, b = _q(x1, y1), _q(x2, y2)
            dsu.union(a, b)
            wire_points.add(a)
            wire_points.add(b)

    # 引脚只认端点重合（与编辑器一致：导线中段穿过引脚不连通）
    # 标了 No-Connect 的引脚不参与组网：它本来就不该连任何东西
    pin_points: dict[tuple[float, float], list[Pin]] = {}
    for pin in pins:
        if pin.no_connect:
            continue
        pin_points.setdefault(_q(pin.x, pin.y), []).append(pin)

    nets: dict[tuple[float, float], Net] = {}

    def net_of(p: tuple[float, float]) -> Net:
        root = dsu.find(p)
        if root not in nets:
            nets[root] = Net(key=root)
        return nets[root]

    for p in wire_points:
        net_of(p)

    for p, pins_at in pin_points.items():
        if p not in wire_points:
            continue
        net_of(p).pins.extend(pins_at)

    for wire in wires:
        for x1, y1, x2, y2 in wire.segments:
            net = net_of(_q(x1, y1))
            if wire.ident not in net.wires:
                net.wires.append(wire.ident)
            if wire.net_name and not net.name:
                net.name = wire.net_name

    # 没有线段的空导线组也保留（用于"悬空导线"类规则）
    for wire in wires:
        if not wire.segments and not any(wire.ident in n.wires for n in nets.values()):
            key = ("wire", wire.ident)
            nets[key] = Net(key=key, name=wire.net_name, wires=[wire.ident])

    return [n for n in nets.values() if n.pins or n.wires]