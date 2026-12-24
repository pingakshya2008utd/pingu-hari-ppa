"""Read the few numbers the graph needs from a Liberty file: cell areas, delays, setup times."""
import re
from dataclasses import dataclass, field

import numpy as np

_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[{}();:,]|[^\s{}();:,"]+', re.S)


@dataclass
class Group:
    name: str
    args: list
    attrs: dict = field(default_factory=dict)
    groups: list = field(default_factory=list)

    def all(self, name):
        return [g for g in self.groups if g.name == name]


def parse(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S).replace("\\\n", " ")
    tok = _TOKEN.findall(text)
    pos = 0

    def body(group):
        nonlocal pos
        while pos < len(tok) and tok[pos] != "}":
            name = tok[pos]
            pos += 1
            if name == ";":
                continue
            if tok[pos] == ":":
                pos += 1
                start = pos
                while tok[pos] not in ";}":
                    pos += 1
                group.attrs[name] = " ".join(tok[start:pos]).strip('"')
            elif tok[pos] == "(":
                pos += 1
                args = []
                while tok[pos] != ")":
                    if tok[pos] != ",":
                        args.append(tok[pos].strip('"'))
                    pos += 1
                pos += 1
                if pos < len(tok) and tok[pos] == "{":
                    pos += 1
                    sub = Group(name, args)
                    body(sub)
                    pos += 1
                    group.groups.append(sub)
                else:
                    group.attrs[name] = args
            else:
                raise ValueError(f"Liberty syntax near {name!r}")

    top = Group("", [])
    body(top)
    return top.groups[0]


def _numbers(items):
    return [float(x) for item in items for x in re.split(r"[\s,]+", item.strip()) if x]


class Library:
    def __init__(self, path):
        with open(path, errors="replace") as f:
            root = parse(f.read())
        self.name = root.args[0]
        unit = re.match(r"([\d.]+)\s*(ps|ns)", root.attrs["time_unit"])
        self.to_ns = float(unit[1]) * (1e-3 if unit[2] == "ps" else 1.0)
        self.cells = {c.args[0]: c for c in root.all("cell")}
        self.templates = {t.args[0]: t for t in root.all("lu_table_template")}

    def area(self, cell):
        return float(self.cells[cell].attrs["area"])

    def pins(self, cell, direction):
        return [p for p in self.cells[cell].all("pin") if p.attrs.get("direction") == direction]

    def input_cap(self, cell):
        """Mean capacitance of the non-clock input pins."""
        caps = [float(p.attrs["capacitance"]) for p in self.pins(cell, "input") if p.attrs.get("clock") != "true"]
        return float(np.mean(caps))

    def _lookup(self, table, first, second):
        """Bilinear lookup. first and second are (index_1, index_2) values, clamped to the table."""
        template = self.templates.get(table.args[0]) if table.args else None
        def index(k):
            return _numbers(table.attrs.get(k) or (template.attrs.get(k) if template else None) or ["0"])
        i1, i2 = np.array(index("index_1")), np.array(index("index_2"))
        v = np.array(_numbers(table.attrs["values"])).reshape(len(i1), len(i2))
        return float(np.interp(first, i1, [np.interp(second, i2, row) for row in v]))

    def _arcs(self, cell, tables, slew, load, clocked):
        """Worst value over output arcs, in library units. slew x load tables."""
        worst = 0.0
        for pin in self.pins(cell, "output"):
            for arc in pin.all("timing"):
                is_edge = arc.attrs.get("timing_type", "combinational") in ("rising_edge", "falling_edge")
                if is_edge != clocked or arc.attrs.get("timing_type") in ("clear", "preset"):
                    continue
                for name in tables:
                    for t in arc.all(name):
                        template = self.templates.get(t.args[0]) if t.args else None
                        load_first = template is not None and "capacitance" in template.attrs.get("variable_1", "")
                        worst = max(worst, self._lookup(t, *((load, slew) if load_first else (slew, load))))
        return worst

    def delay(self, cell, slew, load, clocked=False):
        return self._arcs(cell, ("cell_rise", "cell_fall"), slew, load, clocked) * self.to_ns

    def slew(self, cell, slew, load, clocked=False):
        return self._arcs(cell, ("rise_transition", "fall_transition"), slew, load, clocked)

    def setup(self, cell, slew):
        worst = 0.0
        for pin in self.pins(cell, "input"):
            for arc in pin.all("timing"):
                if arc.attrs.get("timing_type", "").startswith("setup"):
                    worst = max([worst] + [self._lookup(t, slew, slew) for n in ("rise_constraint", "fall_constraint") for t in arc.all(n)])
        return worst * self.to_ns
