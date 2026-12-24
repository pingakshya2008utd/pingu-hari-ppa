"""Turn the Yosys JSON of one design into a graph of single-bit operators.

Nodes: logic operators, register bits, latches, memory macro pins, input and output ports.
Edges: driver -> load, with the role of the input pin. Clocks and asynchronous resets carry no edge;
a register's reset is a feature. Registers, latches and macros start new paths, so the logic between them has no cycles.
"""
import re
from dataclasses import dataclass, field

import numpy as np

from ppa.analytic.arrival import levelize, propagate

NODE_TYPES = ["AND", "OR", "XOR", "NOT", "MUX", "NAND", "NOR", "XNOR", "BUF", "REG", "LATCH", "MACRO_IN", "MACRO_OUT", "PORT_IN", "PORT_OUT"]
TYPE = {t: i for i, t in enumerate(NODE_TYPES)}
ROLES = ["data", "select", "enable", "reset"]
ROLE = {r: i for i, r in enumerate(ROLES)}
LOGIC = {f"$_{t}_": t for t in ("AND", "OR", "XOR", "NOT", "MUX", "NAND", "NOR", "XNOR", "BUF")} | {"$_TBUF_": "BUF"}

NODE_FEATURES = ["log2_fanout", "level", "level_to_output", "arrival_ns", "slew", "area", "arrival_at_input_ns",
                 "reset_none", "reset_async", "reset_sync", "reset_value", "has_enable", "macro_log2_bits"]

_FF = [  # Yosys fine-grained registers: https://yosyshq.readthedocs.io (cell library, gate-level registers)
    (re.compile(r"^\$_DFF_[PN]_$"), "none", False),
    (re.compile(r"^\$_DFFE_[PN][PN]_$"), "none", True),
    (re.compile(r"^\$_DFF_[PN][PN]([01])_$"), "async", False),
    (re.compile(r"^\$_DFFE_[PN][PN]([01])[PN]_$"), "async", True),
    (re.compile(r"^\$_SDFF_[PN][PN]([01])_$"), "sync", False),
    (re.compile(r"^\$_SDFFC?E_[PN][PN]([01])[PN]_$"), "sync", True),
    (re.compile(r"^\$_ALDFF_[PN][PN]_$"), "async", False),
    (re.compile(r"^\$_ALDFFE_[PN][PN][PN]_$"), "async", True),
    (re.compile(r"^\$_DFFSR_[PN][PN][PN]_$"), "both", False),
    (re.compile(r"^\$_DFFSRE_[PN][PN][PN][PN]_$"), "both", True),
]


def classify_ff(cell_type):
    for pattern, reset, enable in _FF:
        m = pattern.match(cell_type)
        if m:
            return reset, int(m[1]) if m.groups() else -1, enable
    return None


class GraphError(Exception):
    """The design cannot become a valid graph; the message says why."""


@dataclass
class Graph:
    name: str
    type: np.ndarray          # node type index
    x: np.ndarray             # NODE_FEATURES
    edge_index: np.ndarray    # 2 x E, driver -> load
    edge_role: np.ndarray
    edge_sinks: np.ndarray    # sink count of the driver
    word_edge: np.ndarray     # 2 x W, bit i -> bit i+1 of the same RTL signal
    level: np.ndarray
    start: np.ndarray         # begins a new path
    names: dict               # node -> RTL name, for registers, ports and macro pins
    stats: dict = field(default_factory=dict)


def build(module, name, model, macros=None):
    """module: one flattened module from write_json. model: DelayModel. macros: cell -> {bits, area, clk_to_q, clocks}."""
    macros = macros or {}
    ntype, drivers, names = [], {}, {}
    sinks = []                 # (net bit, node, role)
    reset, value, enable, mbits, area, own_delay = [], [], [], [], [], {}

    def node(kind, a=0.0, rst="none", val=-1, en=False, bits=0):
        ntype.append(TYPE[kind]); area.append(a); reset.append(rst); value.append(val); enable.append(en); mbits.append(bits)
        return len(ntype) - 1

    def drive(bit, n):
        if isinstance(bit, int):
            if bit in drivers:
                raise GraphError(f"net {bit} has two drivers")
            drivers[bit] = n

    bit_name = {}
    # Public names win over generated ones; among those prefer the shortest, which is the least hierarchical alias.
    for net, info in sorted(module["netnames"].items(), key=lambda kv: (kv[1].get("hide_name", 0), len(kv[0]), kv[0])):
        width, low = len(info["bits"]), info.get("offset", 0)
        for i, b in enumerate(info["bits"]):
            if isinstance(b, int) and b not in bit_name:
                index = low + (width - 1 - i if info.get("upto") else i)
                bit_name[b] = (net, index, width, bool(info.get("hide_name", 0)))

    def rtl_name(b):
        net, index, width, _ = bit_name[b]
        return f"{net}[{index}]" if width > 1 else net

    inouts = []
    for port, info in module["ports"].items():
        for i, b in enumerate(info["bits"]):
            label = f"{port}[{info.get('offset', 0) + i}]" if len(info["bits"]) > 1 else port
            if info["direction"] == "input":
                n = node("PORT_IN"); drive(b, n)
            else:
                n = node("PORT_OUT"); sinks.append((b, n, "data"))
                if info["direction"] == "inout":
                    inouts.append((b, label))
            names[n] = label

    unknown, clocks, async_nets = {}, set(), set()
    for cell_name, cell in module["cells"].items():
        kind, con = cell["type"], cell["connections"]
        if kind in LOGIC:
            op = LOGIC[kind]
            n = node(op, model.area[op])
            drive(con["Y"][0], n)
            for pin in con:
                if pin != "Y":
                    sinks.append((con[pin][0], n, {"S": "select", "E": "enable"}.get(pin, "data")))
            continue
        ff = classify_ff(kind)
        if ff:
            rst, val, en = ff
            cell_op = {"none": "DFF", "sync": "DFF", "both": "DFF_RS"}.get(rst) or ("DFF_S" if val == 1 else "DFF_R")
            n = node("REG", model.area[cell_op], rst, val, en)
            q = con["Q"][0]
            drive(q, n)
            if isinstance(q, int):
                names[n] = rtl_name(q)
            sinks.append((con["D"][0], n, "data"))
            if en:
                sinks.append((con["E"][0], n, "enable"))
            if rst == "sync":
                sinks.append((con["R"][0], n, "reset"))
            clocks.update(con["C"])
            for pin in ("R", "S", "L") if rst in ("async", "both") else ():
                async_nets.update(con.get(pin, []))
        elif kind.startswith("$_DLATCH_"):
            n = node("LATCH", model.area["LATCH"])
            drive(con["Q"][0], n)
            names[n] = rtl_name(con["Q"][0]) if isinstance(con["Q"][0], int) else cell_name
            sinks += [(con["D"][0], n, "data"), (con["E"][0], n, "enable")]
        elif kind in macros:
            info = macros[kind]
            for pin, bits in con.items():
                if pin in info["clocks"]:
                    clocks.update(bits); continue
                out = cell["port_directions"][pin] == "output"
                for i, b in enumerate(bits):
                    n = node("MACRO_OUT" if out else "MACRO_IN", bits=info["bits"])
                    names[n] = f"{cell_name}.{pin}[{i}]"
                    if out:
                        drive(b, n); own_delay[n] = info["clk_to_q"]
                    else:
                        sinks.append((b, n, "data"))
        else:
            unknown[kind] = unknown.get(kind, 0) + 1
    if unknown:
        raise GraphError("cells the graph does not know: " + ", ".join(f"{k} x{v}" for k, v in sorted(unknown.items())[:8]))

    for b, label in inouts:                            # an inout port is an input only if the design does not drive it
        if isinstance(b, int) and b not in drivers:
            i = node("PORT_IN"); drive(b, i); names[i] = label

    n = len(ntype)
    ntype = np.array(ntype, np.int16)
    is_port_in = ntype == TYPE["PORT_IN"]
    pairs, undriven = [], 0
    for b, load, role in sinks:
        if not isinstance(b, int):
            continue                                   # constant
        d = drivers.get(b)
        if d is None:
            undriven += 1; continue
        if role == "reset" and is_port_in[d]:
            continue                                   # a reset pin feeding thousands of registers is a hub, not a path
        pairs.append((d, load, ROLE[role]))
    e = np.array(pairs, np.int64).reshape(-1, 3)
    src, dst, role = e[:, 0], e[:, 1], e[:, 2]

    logic = np.isin(ntype, [TYPE[t] for t in LOGIC.values()])
    start = ~logic
    level, stuck = levelize(n, src, dst, start)
    if stuck:
        raise GraphError(f"combinational loop through {stuck} operators")
    fanout = np.bincount(src, minlength=n)
    lf = np.log2(1 + fanout)

    d0, dk, s0, sk = (np.zeros(n) for _ in range(4))
    for t, i in TYPE.items():
        m = ntype == i
        op = {"REG": "DFF"}.get(t, t)
        if op in model.delay:
            d0[m], dk[m], s0[m], sk[m] = model.delay[op], model.k[op], model.slew[op], model.slew_k[op]
    delay = d0 * (1 + dk * lf)
    for i, c in own_delay.items():
        delay[i] = c
    arrival, at_input = propagate(level, src, dst, start, delay)

    # Level to output: the same sweep on the reversed logic.
    inner = ~start[src]
    back, _ = levelize(n, dst[inner], src[inner], np.zeros(n, bool))
    reset_kind = np.array(reset)
    val = np.array(value)
    x = np.column_stack([
        lf, level, back, arrival, s0 * (1 + sk * lf), np.array(area), at_input,
        (ntype == TYPE["REG"]) & (reset_kind == "none"), (reset_kind == "async") | (reset_kind == "both"), reset_kind == "sync",
        np.maximum(val, 0), np.array(enable), np.log2(1 + np.array(mbits, float)),
    ]).astype(np.float32)

    # Adjacent bits of one RTL signal, for registers and ports.
    word = {}
    for bit, node_id in drivers.items():
        if bit in bit_name and not logic[node_id]:
            net, index, width, hidden = bit_name[bit]
            if width > 1 and not hidden:
                word[(net, index)] = node_id
    w = [(a, word[(net, i + 1)]) for (net, i), a in word.items() if (net, i + 1) in word]

    regs = ntype == TYPE["REG"]
    ends = start & (np.bincount(dst, minlength=n) > 0)
    path_level = np.zeros(n, int)
    np.maximum.at(path_level, dst[start[dst]], np.where(logic[src[start[dst]]], level[src[start[dst]]], 0))
    stats = {
        "nodes": n, "edges": len(src), "operators": int(logic.sum()), "registers": int(regs.sum()), "latches": int((ntype == TYPE["LATCH"]).sum()),
        "macro_pins": int(np.isin(ntype, [TYPE["MACRO_IN"], TYPE["MACRO_OUT"]]).sum()), "deepest_path": int(path_level.max(initial=0)),
        "max_fanout": int(fanout.max(initial=0)), "endpoints": int(ends.sum()), "clocks": len({c for c in clocks if isinstance(c, int)}),
        "named_registers": int(sum(1 for i in np.flatnonzero(regs) if i in names)), "undriven_inputs": undriven,
        "worst_analytic_arrival_ns": round(float(at_input[regs].max(initial=0)), 4),
        "operator_area_sum": round(float(np.array(area)[logic].sum()), 2), "register_area": round(float(np.array(area)[regs].sum()), 2),
    }
    return Graph(name, ntype, x, np.stack([src, dst]), role.astype(np.int8), fanout[src].astype(np.int32),
                 np.array(w, np.int64).reshape(-1, 2).T, level, start, names, stats)
