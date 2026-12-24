"""End-to-end tests on real RTL. They need Yosys; torch is needed only for saving."""
import json
import pathlib
import shutil

import pytest

from ppa.graph.cli import main
from ppa.graph.convert import convert, rtl_to_graph
from ppa.graph.export import ExportError

pytestmark = pytest.mark.skipif(not shutil.which("yosys"), reason="Yosys is not installed")
SAMPLES = pathlib.Path(__file__).resolve().parents[1] / "samples/circuitnet"
# Counts with state machine re-encoding off, as in golden_v1.
REGISTERS = {"ALU": 33, "spi_slave": 25, "RRArbiter": 1, "fsm_traffic_light": 11, "bcd_counter": 10, "Booth_Multiplier": 87, "pwm": 33}


@pytest.mark.parametrize("path", sorted(SAMPLES.glob("*.v")), ids=lambda p: p.name)
def test_samples(path):
    r = rtl_to_graph([path])                    # top module found automatically
    assert r.meta["top"] == path.name.split(".")[1]
    s = r.graph.stats
    assert s["registers"] == s["named_registers"] == REGISTERS[r.meta["top"]]
    assert s["operators"] > 0 and s["undriven_inputs"] == 0


def write(tmp_path, name, text):
    (tmp_path / name).write_text(text)
    return tmp_path / name


def test_systemverilog_package_include_define_and_parameter(tmp_path):
    (tmp_path / "inc").mkdir()
    write(tmp_path, "inc/w.svh", "`define RESET 1'b0\n")
    files = [write(tmp_path, "p.sv", "package p; typedef struct packed { logic v; logic [3:0] d; } t; endpackage\n"),
             write(tmp_path, "m.sv", '`include "w.svh"\nmodule m import p::*; #(parameter int N = 2) (input logic clk, rst_n, input t a, output t [N-1:0] q);\n'
                   "always_ff @(posedge clk or negedge rst_n) if (rst_n == `RESET) q <= '0; else for (int i = 0; i < N; i++) q[i] <= a ^ q[i];\nendmodule\n")]
    assert rtl_to_graph(files, top="m", include=[tmp_path / "inc"], params=["N=3"]).graph.stats["registers"] == 15


def test_old_verilog_that_uses_a_systemverilog_word(tmp_path):
    r = rtl_to_graph([write(tmp_path, "m.v", "module m(input clk, input [7:0] byte, output reg [7:0] q); always @(posedge clk) q <= ~byte; endmodule\n")])
    assert r.meta["reader"] == "verilog2005" and r.graph.stats["registers"] == 8


def test_tristate_port(tmp_path):
    r = rtl_to_graph([write(tmp_path, "m.v", "module m(input clk, en, d, inout pad, output reg q); assign pad = en ? d : 1'bz; always @(posedge clk) q <= pad; endmodule\n")])
    assert r.graph.stats["registers"] == 1


def test_large_memory_is_reported(tmp_path):
    r = rtl_to_graph([write(tmp_path, "m.v", "module m(input clk, we, input [9:0] a, input [7:0] d, output reg [7:0] q); reg [7:0] mem [0:1023];\n"
                            "always @(posedge clk) begin if (we) mem[a] <= d; q <= mem[a]; end endmodule\n")])
    assert r.meta["memories_over_limit"] == ["mem 1024x8"]


def test_errors_are_readable(tmp_path):
    with pytest.raises(ExportError, match="nothere"):
        rtl_to_graph([tmp_path / "nothere.v"])
    with pytest.raises(ExportError, match="missing_module"):
        rtl_to_graph([write(tmp_path, "m.v", "module m(input a, output y); missing_module u(a, y); endmodule\n")])


def test_command_line_and_saved_file(tmp_path, capsys):
    torch = pytest.importorskip("torch")
    assert main([str(SAMPLES / "2457.ALU.clk.v"), "-o", str(tmp_path), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    data = torch.load(out["path"], weights_only=False)
    assert data.num_nodes == out["nodes"] and data.validate()
    # Every edge between operators goes up in level, so the level buckets are a valid sweep order.
    a, b = data.edge_index
    inner = ~data.start[b]
    assert (data.level[a[inner]] < data.level[b[inner]]).all()
    assert data.level_ptr[-1] == data.num_nodes
    assert main([str(tmp_path / "none.v")]) == 1


def test_file_list_with_include_and_define(tmp_path):
    (tmp_path / "inc").mkdir()
    write(tmp_path, "inc/w.vh", "`define W 6\n")
    write(tmp_path, "m.v", '`include "w.vh"\nmodule m(input clk, input [`W*`K-1:0] d, output reg [`W*`K-1:0] q); always @(posedge clk) q <= ~d; endmodule\n')
    ok = write(tmp_path, "ok.f", "// a comment\n+incdir+inc\n+define+K=2+UNUSED\nm.v  # the only file\n")
    assert rtl_to_graph([ok]).graph.stats["registers"] == 12
    with pytest.raises(ExportError, match="-y is not supported"):
        rtl_to_graph([write(tmp_path, "bad.f", "-y lib\nm.v\n")])
    with pytest.raises(ExportError, match="environment variable"):
        rtl_to_graph([write(tmp_path, "var.f", "${PPA_NOT_SET}/m.v\n")])


def test_slang_options_match_the_reference_flow(tmp_path):
    """SYNTHESIS is defined, and a constant index out of range is a warning, as MemPool needs."""
    f = write(tmp_path, "m.sv", "module m(input logic clk, input logic [1:0][3:0] a, output logic [3:0] q, output logic [3:0] z);\n"
              "`ifdef SYNTHESIS\nalways_ff @(posedge clk) q <= a[1];\n`endif\nassign z = a[2];\nendmodule\n")
    assert rtl_to_graph([f], frontend="slang").graph.stats["registers"] == 4


def test_timeout_names_the_large_memory(tmp_path):
    f = write(tmp_path, "m.v", "module m(input clk, we, input [15:0] a, input [31:0] d, output reg [31:0] q); reg [31:0] mem [0:65535];\n"
              "always @(posedge clk) begin if (we) mem[a] <= d; q <= mem[a]; end endmodule\n")
    with pytest.raises(ExportError, match="should be macros: mem 65536x32"):
        convert(dict(files=[str(f)], top="m", timeout=5), "/")
