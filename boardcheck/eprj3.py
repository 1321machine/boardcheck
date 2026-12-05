"""BoardCheck —— 嘉立创EDA / EasyEDA 专业版 .eprj3 工程读取与建模。

.eprj3 是文件夹化工程：一个 <工程名>.eprj3 索引 JSON + sch/ pcb/ panel/ 下的
源码文件。源码每行一条记录，格式为：

    {"type":"COMPONENT","ticket":1,"id":"e1"}||{"x":0,...}|

即「头 JSON || 体 JSON |」，用 docType 区分 SYMBOL / FOOTPRINT / DEVICE / SCH_PAGE。
本模块只做读取与结构化，不做任何写入。
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .nets import Net, Pin, Wire, build_nets

__all__ = [
    "Record",
    "Document",
    "Component",
    "Page",
    "Schematic",
    "Pcb",
    "Project",
    "load_project",
    "parse_source_file",
]


@dataclass
class Record:
    type: str
    id: str | None
    ticket: int | None
    body: dict[str, Any]

    @classmethod
    def from_line(cls, line: str) -> "Record | None":
        line = line.strip()
        if not line or "||" not in line:
            return None
        head_text, body_text = line.split("||", 1)
        body_text = body_text.rstrip()
        if body_text.endswith("|"):
            body_text = body_text[:-1]
        try:
            head = json.loads(head_text)
            body = json.loads(body_text) if body_text.strip() else {}
        except json.JSONDecodeError:
            return None
        return cls(
            type=str(head.get("type", "")),
            id=head.get("id"),
            ticket=head.get("ticket"),
            body=body if isinstance(body, dict) else {},
        )


@dataclass
class Document:
    doc_type: str
    uuid: str
    records: list[Record] = field(default_factory=list)

    def of_type(self, *types: str) -> list[Record]:
        wanted = set(types)
        return [r for r in self.records if r.type in wanted]

    def first(self, rec_type: str) -> Record | None:
        for r in self.records:
            if r.type == rec_type:
                return r
        return None


@dataclass
class Component:
    """原理图 / PCB 上的一个器件实例。

    器件自身的 ATTR 里 Value / Supplier Part 常常是 null，表示"沿用器件库定义"；
    真正的值在 DEVICE 文档的 META.attributes 里，因此这里做一层回退解析。
    """

    doc_uuid: str
    scope: str  # "sch" | "pcb"
    ident: str
    body: dict[str, Any]
    attrs: dict[str, Any] = field(default_factory=dict)
    device_uuid: str | None = None
    device_attrs: dict[str, Any] = field(default_factory=dict)
    device_tags: list[str] = field(default_factory=list)
    pins: list[Pin] = field(default_factory=list)
    bbox: tuple[float, float, float, float] | None = None

    def _effective(self, key: str) -> str | None:
        value = self.attrs.get(key)
        if isinstance(value, str) and value.strip():
            return value
        fallback = self.device_attrs.get(key)
        if isinstance(fallback, str) and fallback.strip():
            return fallback
        return None

    @property
    def designator(self) -> str | None:
        value = self.attrs.get("Designator")
        return value if isinstance(value, str) and value else None

    @property
    def value(self) -> str | None:
        return self._effective("Value")

    @property
    def supplier_part(self) -> str | None:
        return self._effective("Supplier Part")

    @property
    def manufacturer_part(self) -> str | None:
        return self._effective("Manufacturer Part")

    @property
    def device_name(self) -> str | None:
        name = self.attrs.get("DeviceName")
        if isinstance(name, dict):
            name = name.get("name")
        if isinstance(name, str) and name:
            return name
        return None

    @property
    def is_sheet_symbol(self) -> bool:
        """图框 / 图纸符号不是真实器件，不参与元器件类规则。"""
        if any(str(k).startswith("@") for k in self.attrs):
            return True
        name = self.device_name or ""
        return "Drawing-Symbol" in name or "SHEET" in name.upper()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.ident,
            "designator": self.designator,
            "value": self.value,
            "supplierPart": self.supplier_part,
            "deviceName": self.device_name,
            "x": self.body.get("x"),
            "y": self.body.get("y"),
            "rotation": self.body.get("rotation", self.body.get("angle")),
            "sheet": self.scope == "sch",
        }


@dataclass
class Page:
    schematic: str
    name: str
    doc_uuid: str
    components: list[Component] = field(default_factory=list)
    wires: list[Wire] = field(default_factory=list)
    source: Path | None = None

    @property
    def real_components(self) -> list[Component]:
        return [c for c in self.components if not c.is_sheet_symbol]

    @property
    def pins(self) -> list[Pin]:
        return [p for c in self.real_components for p in c.pins]

    def nets(self) -> list[Net]:
        return build_nets(self.pins, self.wires)


@dataclass
class Schematic:
    name: str
    path: Path
    pages: list[Page] = field(default_factory=list)


@dataclass
class Trace:
    """PCB 上的一段走线。"""

    net: str | None
    layer: int | None
    width: float | None
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def length(self) -> float:
        return ((self.x2 - self.x1) ** 2 + (self.y2 - self.y1) ** 2) ** 0.5


@dataclass
class Pcb:
    name: str
    path: Path
    components: list[Component] = field(default_factory=list)
    outline_segments: int = 0
    nets: list[str] = field(default_factory=list)
    traces: list[Trace] = field(default_factory=list)


@dataclass
class Project:
    name: str
    root: Path
    index: dict[str, Any]
    schematics: list[Schematic] = field(default_factory=list)
    pcbs: list[Pcb] = field(default_factory=list)
    documents: list[Document] = field(default_factory=list)

    @property
    def files(self) -> list[Path]:
        out: list[Path] = []
        for sch in self.schematics:
            out.append(sch.path)
        for pcb in self.pcbs:
            out.append(pcb.path)
        return out

    def stats(self) -> dict[str, Any]:
        pages = [p for s in self.schematics for p in s.pages]
        comps = [c for p in pages for c in p.real_components]
        pcb_comps = [c for b in self.pcbs for c in b.components]
        return {
            "name": self.name,
            "root": str(self.root),
            "schematics": [s.name for s in self.schematics],
            "pages": len(pages),
            "schematicComponents": len(comps),
            "pcbs": [b.name for b in self.pcbs],
            "pcbComponents": len(pcb_comps),
            "files": len(self.files),
            "format": self.index.get("format"),
        }


def parse_source_file(path: Path) -> list[Document]:
    """把一个 .esch2 / .epcb2 / .epan2 解析成若干文档。"""
    docs: list[Document] = []
    current: Document | None = None
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        rec = Record.from_line(line)
        if rec is None:
            continue
        if rec.type == "DOCHEAD":
            doc_type = str(rec.body.get("docType", ""))
            uuid = str(rec.body.get("uuid", ""))
            current = Document(doc_type=doc_type, uuid=uuid)
            docs.append(current)
            continue
        if current is not None:
            current.records.append(rec)
    return docs


def _device_uuid_of(comp_attrs: dict[str, Any]) -> str | None:
    """从器件的 ATTR 里解析它引用的 DEVICE 文档 uuid。"""
    direct = comp_attrs.get("Device")
    if isinstance(direct, str) and direct:
        return direct
    name = comp_attrs.get("DeviceName")
    if isinstance(name, str):
        try:
            name = json.loads(name)
        except json.JSONDecodeError:
            name = None
    if isinstance(name, dict):
        uuid = name.get("uuid")
        if isinstance(uuid, str) and uuid:
            return uuid
    return None


def _build_component(
    doc_uuid: str,
    scope: str,
    rec: Record,
    attrs_by_parent: dict[str, dict[str, Any]],
    devices: dict[str, dict[str, Any]] | None = None,
) -> Component:
    comp = Component(doc_uuid=doc_uuid, scope=scope, ident=str(rec.id), body=rec.body)
    comp.attrs.update(attrs_by_parent.get(comp.ident, {}))
    comp.device_uuid = _device_uuid_of(comp.attrs)
    if devices and comp.device_uuid:
        comp.device_attrs = devices.get(comp.device_uuid, {})
    return comp


def _collect_attrs(records: Iterable[Record]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for rec in records:
        if rec.type != "ATTR":
            continue
        parent = rec.body.get("parentId")
        key = rec.body.get("key")
        if not parent or not key:
            continue
        out.setdefault(str(parent), {})[str(key)] = rec.body.get("value")
    return out


def _collect_devices(docs: Iterable[Document]) -> dict[str, dict[str, Any]]:
    """DEVICE 文档的 META.attributes 才是器件的"真实定义"（Value/Supplier Part/封装等）。"""
    out: dict[str, dict[str, Any]] = {}
    for doc in docs:
        if doc.doc_type != "DEVICE":
            continue
        meta = doc.first("META")
        if not meta:
            continue
        attrs = meta.body.get("attributes")
        if isinstance(attrs, dict):
            out[doc.uuid] = attrs
    return out


def _collect_device_tags(docs: Iterable[Document]) -> dict[str, list[str]]:
    """DEVICE 文档的 tags（如 ["电容","贴片电容(MLCC)"]），用于判断器件大类。"""
    out: dict[str, list[str]] = {}
    for doc in docs:
        if doc.doc_type != "DEVICE":
            continue
        meta = doc.first("META")
        if not meta:
            continue
        tags = meta.body.get("tags")
        if isinstance(tags, list):
            out[doc.uuid] = [str(t) for t in tags]
    return out


def _collect_symbol_pins(docs: Iterable[Document]) -> dict[str, list[tuple[Record, str | None]]]:
    out: dict[str, list[tuple[Record, str | None]]] = {}
    for doc in docs:
        if doc.doc_type != "SYMBOL":
            continue
        numbers = {
            str(rec.body.get("parentId")): str(rec.body.get("value"))
            for rec in doc.records
            if rec.type == "ATTR" and rec.body.get("key") == "Pin Number" and rec.body.get("value") is not None
        }
        for rec in doc.records:
            if rec.type == "PIN":
                part_id = rec.body.get("partId")
                if isinstance(part_id, str) and part_id:
                    out.setdefault(part_id, []).append((rec, numbers.get(str(rec.id))))
    return out


def _transform_pin(px: float, py: float, body: dict[str, Any], ox: float, oy: float) -> tuple[float, float]:
    """把符号内的引脚坐标换算成图页绝对坐标。

    实测（v4.1.123）：文件里的 rotation 与 API 的旋转角一致（逆时针），
    直接按该角度旋转即可；镜像先翻转 x 再旋转。
    """
    if body.get("isMirror"):
        px = -px
    rotation = float(body.get("rotation") or 0) % 360
    if rotation:
        rad = math.radians(rotation)
        cos_a, sin_a = math.cos(rad), math.sin(rad)
        px, py = px * cos_a - py * sin_a, px * sin_a + py * cos_a
    return ox + px, oy + py


def _build_page(
    doc: Document,
    sch_name: str,
    title: str,
    symbol_pins: dict[str, list[Record]],
) -> Page:
    attrs = _collect_attrs(doc.records)
    page = Page(schematic=sch_name, name=title, doc_uuid=doc.uuid)
    nc_pin_ids = {
        str(rec.body.get("parentId"))
        for rec in doc.records
        if rec.type == "ATTR" and rec.body.get("key") == "NO_CONNECT" and str(rec.body.get("value")).lower() == "yes"
    }

    for rec in doc.records:
        if rec.type != "COMPONENT" or not rec.id:
            continue
        comp = _build_component(doc.uuid, "sch", rec, attrs, None)
        ox = float(rec.body.get("x") or 0)
        oy = float(rec.body.get("y") or 0)
        part_id = rec.body.get("partId")
        for pin_rec, pin_number in symbol_pins.get(str(part_id), []):
            px, py = _transform_pin(
                float(pin_rec.body.get("x") or 0), float(pin_rec.body.get("y") or 0), rec.body, ox, oy
            )
            pin_ident = f"{comp.ident}-{pin_rec.id}"
            comp.pins.append(
                Pin(
                    ident=pin_ident,
                    component=comp.ident,
                    designator=comp.designator,
                    number=str(pin_number or pin_rec.id),
                    x=px,
                    y=py,
                    no_connect=pin_ident in nc_pin_ids,
                )
            )
        page.components.append(comp)

    # 导线：WIRE 是组，LINE 是段，网络名是挂在组上的 ATTR
    wires: dict[str, Wire] = {}
    net_names = {
        str(rec.body.get("parentId")): str(rec.body.get("value"))
        for rec in doc.records
        if rec.type == "ATTR" and rec.body.get("key") == "NET"
    }
    for rec in doc.records:
        if rec.type == "WIRE" and rec.id:
            wires[str(rec.id)] = Wire(ident=str(rec.id), net_name=net_names.get(str(rec.id)))
    for rec in doc.records:
        if rec.type != "LINE":
            continue
        group = rec.body.get("lineGroup")
        if not group or str(group) not in wires:
            continue
        wires[str(group)].segments.append(
            (
                float(rec.body.get("startX") or 0),
                float(rec.body.get("startY") or 0),
                float(rec.body.get("endX") or 0),
                float(rec.body.get("endY") or 0),
            )
        )
    page.wires = list(wires.values())
    return page


def _load_schematic(project_dir: Path, sch_dir: Path) -> Schematic:
    sch = Schematic(name=sch_dir.name, path=sch_dir)
    for src in sorted(sch_dir.glob("*.esch2")):
        docs = parse_source_file(src)
        devices = _collect_devices(docs)
        device_tags = _collect_device_tags(docs)
        symbol_pins = _collect_symbol_pins(docs)
        for doc in docs:
            if doc.doc_type != "SCH_PAGE":
                continue
            meta = doc.first("META")
            title = str(meta.body.get("title")) if meta and meta.body.get("title") else src.stem
            page = _build_page(doc, sch_dir.name, title, symbol_pins)
            page.source = src
            # device 属性回退需要 devices 映射，这里补一次
            for comp in page.components:
                if comp.device_uuid and comp.device_uuid in devices:
                    comp.device_attrs = devices[comp.device_uuid]
                if comp.device_uuid and comp.device_uuid in device_tags:
                    comp.device_tags = device_tags[comp.device_uuid]
            sch.pages.append(page)
    return sch


def _load_pcb(pcb_file: Path) -> Pcb:
    pcb = Pcb(name=pcb_file.stem, path=pcb_file)
    docs = parse_source_file(pcb_file)
    devices = _collect_devices(docs)
    for doc in docs:
        if doc.doc_type != "PCB":
            # 设备/封装文档，PCB 业务记录在 docType=PCB 的文档里
            continue
        attrs = _collect_attrs(doc.records)
        for rec in doc.records:
            if rec.type == "COMPONENT" and rec.id:
                pcb.components.append(_build_component(doc.uuid, "pcb", rec, attrs, devices))
            elif rec.type == "POLY":
                if rec.body.get("layerId") == 11:
                    pcb.outline_segments += 1
            elif rec.type == "NET":
                name = rec.body.get("name") or rec.body.get("netName")
                if isinstance(name, str) and name:
                    pcb.nets.append(name)
            elif rec.type == "LINE":
                body = rec.body
                try:
                    pcb.traces.append(
                        Trace(
                            net=(body.get("netName") or None),
                            layer=body.get("layerId"),
                            width=body.get("width"),
                            x1=float(body.get("startX") or 0),
                            y1=float(body.get("startY") or 0),
                            x2=float(body.get("endX") or 0),
                            y2=float(body.get("endY") or 0),
                        )
                    )
                except (TypeError, ValueError):
                    pass
    _attach_component_bboxes(pcb, docs)
    return pcb


def _collect_footprints(docs: Iterable[Document]) -> dict[str, list[tuple[float, float, float, float]]]:
    """封装 -> 焊盘矩形列表 [(cx, cy, w, h)]（相对封装原点），按文档 uuid 与名称双键索引。"""
    out: dict[str, list[tuple[float, float, float, float]]] = {}
    for doc in docs:
        if doc.doc_type != "FOOTPRINT":
            continue
        meta = doc.first("META")
        name = str(meta.body.get("title")) if meta and meta.body.get("title") else ""
        if not name:
            continue
        pads: list[tuple[float, float, float, float]] = []
        for rec in doc.records:
            if rec.type != "PAD":
                continue
            body = rec.body
            pad = body.get("defaultPad") or {}
            try:
                cx = float(body.get("centerX") or 0)
                cy = float(body.get("centerY") or 0)
                w = float(pad.get("width") or 0)
                h = float(pad.get("height") or 0)
            except (TypeError, ValueError):
                continue
            if w > 0 and h > 0:
                pads.append((cx, cy, w, h))
        if pads:
            out[doc.uuid] = pads
            if name:
                out[name] = pads
    return out


def _attach_component_bboxes(pcb: "Pcb", docs: Iterable[Document]) -> None:
    """用封装焊盘的外接矩形估算器件占位，供间距/重叠检查使用。"""
    footprints = _collect_footprints(docs)
    for comp in pcb.components:
        fp_name = str(comp.attrs.get("Footprint") or "")
        pads = footprints.get(fp_name)
        if not pads:
            continue
        try:
            cx = float(comp.body.get("x") or 0)
            cy = float(comp.body.get("y") or 0)
            angle = float(comp.body.get("angle") or 0) % 360
        except (TypeError, ValueError):
            continue
        rad = math.radians(angle)
        cos_a, sin_a = math.cos(rad), math.sin(rad)
        xs: list[float] = []
        ys: list[float] = []
        for px, py, w, h in pads:
            for dx, dy in ((-w / 2, -h / 2), (w / 2, h / 2)):
                lx, ly = px + dx, py + dy
                xs.append(cx + lx * cos_a - ly * sin_a)
                ys.append(cy + lx * sin_a + ly * cos_a)
        comp.bbox = (min(xs), min(ys), max(xs), max(ys))


def load_project(path: str | Path) -> Project:
    """读取一个 .eprj3 工程（传入 .eprj3 文件或其所在目录）。"""
    p = Path(path)
    if p.is_dir():
        candidates = sorted(p.glob("*.eprj3"))
        if not candidates:
            raise FileNotFoundError(f"目录下没有 .eprj3 索引文件: {p}")
        p = candidates[0]
    index = json.loads(p.read_text(encoding="utf-8"))
    root = p.parent
    project = Project(name=str(index.get("name") or p.stem), root=root, index=index)

    sch_root = root / "sch"
    if sch_root.is_dir():
        for sch_dir in sorted([d for d in sch_root.iterdir() if d.is_dir()]):
            project.schematics.append(_load_schematic(root, sch_dir))

    pcb_root = root / "pcb"
    if pcb_root.is_dir():
        for pcb_file in sorted(pcb_root.glob("*.epcb2")):
            project.pcbs.append(_load_pcb(pcb_file))

    for sch in project.schematics:
        for src in sch.path.glob("*.esch2"):
            project.documents.extend(parse_source_file(src))
    for pcb in project.pcbs:
        project.documents.extend(parse_source_file(pcb.path))

    return project