import numpy as np
import pytest

from ppa.analytic.arrival import DelayModel, levelize, propagate
from ppa.graph.build import NODE_FEATURES, ROLE, TYPE, GraphError, build

OPS = ["AND", "OR", "XOR", "NOT", "MUX", "NAND", "NOR", "XNOR", "BUF", "LATCH", "DFF", "DFF_R", "DFF_S", "DFF_RS"]


def model():
    ones = dict.fromkeys(OPS, 1.0)
    return DelayModel(ones, dict.fromkeys(OPS, 0.0), ones, dict.fromkeys(OPS, 0.0), ones, 0.1, 0.1)


def cell(kind, **con):
    return {"type": kind, "connections": {k: [v] for k, v in con.items()}, "port_directions": {}}


def module(cells, **ports):
    return {"ports": {k: {"direction": d, "bits": b} for k, (d, b) in ports.items()}, "cells": cells,
            "netnames": {"q": {"bits": [20, 21], "hide_name": 0}}}


def two_bit():
    """q[0] <= !(a & q[1]); q[1] <= q[0], async reset."""
    return module({
        "g1": cell("$_AND_", A=3, B=21, Y=10), "g2": cell("$_NOT_", A=10, Y=11),
        "r0": cell("$_DFF_P_", C=2, D=11, Q=20), "r1": cell("$_DFF_PN0_", C=2, R=4, D=20, Q=21),
    }, clk=("input", [2]), a=("input", [3]), rst=("input", [4]), q=("output", [20, 21]))


def test_registers_break_loops_and_depth_is_counted():
    g = build(two_bit(), "t", model())
    assert g.stats["registers"] == 2 and g.stats["operators"] == 2
    assert g.stats["deepest_path"] == 2
    by_name = {v: k for k, v in g.names.items() if g.type[k] == TYPE["REG"]}
    at = g.x[:, NODE_FEATURES.index("arrival_at_input_ns")]
    assert at[by_name["q[0]"]] == pytest.approx(3.0)   # clock-to-q + AND + NOT
    assert at[by_name["q[1]"]] == pytest.approx(1.0)   # clock-to-q only


def test_clock_and_async_reset_have_no_edges():
    g = build(two_bit(), "t", model())
    ports = {v: k for k, v in g.names.items() if g.type[k] == TYPE["PORT_IN"]}
    assert not np.isin(g.edge_index[0], [ports["clk"], ports["rst"]]).any()
    r1 = next(k for k, v in g.names.items() if v == "q[1]" and g.type[k] == TYPE["REG"])
    assert g.x[r1, NODE_FEATURES.index("reset_async")] == 1


def test_same_word_edges():
    g = build(two_bit(), "t", model())
    assert [(g.names[a], g.names[b]) for a, b in g.word_edge.T] == [("q[0]", "q[1]")]


def test_combinational_loop_is_rejected():
    m = module({"a": cell("$_NOT_", A=10, Y=11), "b": cell("$_NOT_", A=11, Y=10)}, y=("output", [10]))
    with pytest.raises(GraphError, match="loop"):
        build(m, "t", model())


def test_unknown_cell_is_rejected():
    with pytest.raises(GraphError, match="mystery"):
        build(module({"a": cell("mystery", A=1)}), "t", model())


def test_select_and_enable_roles():
    m = module({"m": cell("$_MUX_", A=3, B=4, S=5, Y=10), "r": cell("$_DFFE_PP_", C=2, D=10, E=5, Q=20)},
               clk=("input", [2]), a=("input", [3]), b=("input", [4]), s=("input", [5]))
    g = build(m, "t", model())
    assert sorted(g.edge_role.tolist()) == sorted([ROLE["data"], ROLE["data"], ROLE["select"], ROLE["data"], ROLE["enable"]])


def test_levels_and_arrival_match_brute_force():
    rng = np.random.default_rng(0)
    n = 300
    src = rng.integers(0, n - 1, 900)
    dst = np.array([rng.integers(s + 1, n) for s in src])
    start = rng.random(n) < 0.15
    delay = rng.random(n)
    level, stuck = levelize(n, src, dst, start)
    at, at_in = propagate(level, src, dst, start, delay)
    assert stuck == 0
    want, want_level = np.zeros(n), np.zeros(n, int)
    for v in range(n):
        p = src[dst == v]
        if len(p):
            assert at_in[v] == pytest.approx(want[p].max()) if start[v] else True
        want_level[v] = 0 if start[v] or not len(p) else 1 + want_level[p].max()
        want[v] = delay[v] + (0 if start[v] or not len(p) else want[p].max())
    np.testing.assert_allclose(at, want)
    np.testing.assert_array_equal(level, want_level)
