"""Analytical arrival times: arrival(v) = max over inputs + d_type * (1 + k * log2(1 + fanout))."""
from dataclasses import dataclass

import numpy as np

# Cell that stands for each operator, per library.
CELLS = {
    "nangate45": {"AND": "AND2_X1", "OR": "OR2_X1", "XOR": "XOR2_X1", "NOT": "INV_X1", "MUX": "MUX2_X1", "BUF": "BUF_X1",
                  "NAND": "NAND2_X1", "NOR": "NOR2_X1", "XNOR": "XNOR2_X1", "LATCH": "DLH_X1",
                  "DFF": "DFF_X1", "DFF_R": "DFFR_X1", "DFF_S": "DFFS_X1", "DFF_RS": "DFFRS_X1"},
}


@dataclass
class DelayModel:
    delay: dict   # operator -> ns at zero fanout
    k: dict       # operator -> fanout coefficient
    slew: dict
    slew_k: dict
    area: dict
    setup: float
    fo4: float    # fanout-of-4 inverter delay, ns

    @classmethod
    def fit(cls, lib, cells, fanouts=(1, 2, 4, 8, 16, 32)):
        """Fit the formula to each cell's Liberty tables, loading it with typical gate inputs."""
        load = lib.input_cap(cells["AND"])
        slew = 0.0
        for _ in range(8):  # typical slew: what an inverter driving four gates settles to
            slew = lib.slew(cells["NOT"], slew, 4 * load)
        x = np.log2(1 + np.array(fanouts, float))
        delay, k, slews, slew_k, area = {}, {}, {}, {}, {}
        for op, cell in cells.items():
            clocked = op == "LATCH" or op.startswith("DFF")
            area[op] = lib.area(cell)
            for fn, base, coef in ((lib.delay, delay, k), (lib.slew, slews, slew_k)):
                y = np.array([fn(cell, slew, n * load, clocked) for n in fanouts])
                b, a = np.polyfit(x, y, 1)
                a = max(a, 0.2 * y[0], 1e-6)
                base[op], coef[op] = float(a), float(max(np.sum(x * (y - a)) / np.sum(x * x) / a, 0.0))
        return cls(delay, k, slews, slew_k, area, lib.setup(cells["DFF"], slew), lib.delay(cells["NOT"], slew, 4 * lib.input_cap(cells["NOT"])))


def levelize(n, src, dst, start):
    """Topological level of every node. start marks nodes that begin paths (level 0, inputs ignored).

    Returns (level, number of nodes stuck on cycles).
    """
    keep = ~start[dst]
    src, dst = src[keep], dst[keep]
    order = np.argsort(src, kind="stable")
    out_dst = dst[order]
    ptr = np.zeros(n + 1, np.int64)
    np.add.at(ptr, src + 1, 1)
    ptr = np.cumsum(ptr)
    pending = np.bincount(dst, minlength=n)
    level = np.full(n, -1, np.int32)
    front, depth = np.flatnonzero(pending == 0), 0
    while len(front):
        level[front] = depth
        out = out_dst[expand(ptr[front], ptr[front + 1])]
        np.subtract.at(pending, out, 1)
        out = np.unique(out)
        front, depth = out[pending[out] == 0], depth + 1
    return level, int((level < 0).sum())


def expand(begin, end):
    """Concatenate the ranges begin[i]:end[i]."""
    size = end - begin
    if size.sum() == 0:
        return np.zeros(0, np.int64)
    return np.repeat(begin - np.concatenate(([0], np.cumsum(size)[:-1])), size) + np.arange(size.sum())


def propagate(level, src, dst, start, node_delay):
    """Arrival at each node's output, and arrival at the inputs of path endpoints (start nodes)."""
    at = np.where(start, node_delay, 0.0)
    inner = ~start[dst]
    s, d = src[inner], dst[inner]
    order = np.argsort(level[d], kind="stable")
    s, d = s[order], d[order]
    bounds = np.searchsorted(level[d], np.arange(1, level.max(initial=0) + 2))
    no_input = ~start & (level == 0)
    at[no_input] = node_delay[no_input]
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        best = np.zeros(len(at))
        np.maximum.at(best, d[lo:hi], at[s[lo:hi]])
        nodes = np.unique(d[lo:hi])
        at[nodes] = best[nodes] + node_delay[nodes]
    at_input = np.zeros(len(at))
    np.maximum.at(at_input, dst[~inner], at[src[~inner]])
    return at, at_input
