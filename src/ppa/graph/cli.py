"""rtl2graph: convert Verilog or SystemVerilog to a graph of single-bit operators.

examples:
  rtl2graph alu.v
  rtl2graph rtl/ --top soc -I rtl/include -D SYNTHESIS -P WIDTH=32 -o graphs
  rtl2graph files.f --top core --macro-lib fakeram45_256x32.lib
"""
import argparse
import json
import sys
import time

from ppa.graph.build import GraphError
from ppa.graph.convert import rtl_to_graph
from ppa.graph.export import READERS, ExportError


def main(argv=None):
    p = argparse.ArgumentParser(prog="rtl2graph", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("rtl", nargs="+", help=".v and .sv files, folders, or .f file lists")
    p.add_argument("--top", help="top module (default: the one nothing else uses)")
    p.add_argument("-o", "--out", default=".", help="output folder")
    p.add_argument("--name", help="name of the output files (default: the top module)")
    p.add_argument("-I", dest="include", action="append", default=[], metavar="DIR", help="include folder")
    p.add_argument("-D", dest="defines", action="append", default=[], metavar="NAME[=VALUE]", help="macro definition")
    p.add_argument("-P", dest="params", action="append", default=[], metavar="NAME=VALUE", help="top-level parameter")
    p.add_argument("--macro-lib", dest="macro_libs", action="append", default=[], metavar="LIB", help="Liberty file of a memory macro")
    p.add_argument("--reader", default="auto", choices=["auto", *READERS], help="how to read the RTL (default: try each)")
    p.add_argument("--liberty", help="refit the delay model to this Nangate45 Liberty file")
    p.add_argument("--work", help="keep the Yosys script, log and JSON in this folder")
    p.add_argument("--json", action="store_true", help="print the statistics as JSON")
    a = p.parse_args(argv)
    begin = time.time()
    try:
        r = rtl_to_graph(a.rtl, a.top, a.include, a.defines, a.params, a.macro_libs, a.reader, a.name, a.liberty, a.work)
        path = r.save(a.out)
    except (ExportError, GraphError) as e:
        print(f"rtl2graph: {e}", file=sys.stderr)
        return 1
    s = r.graph.stats
    if a.json:
        print(json.dumps({"path": str(path), "top": r.meta["top"], "reader": r.meta["reader"], "memories_over_limit": r.meta["memories_over_limit"], **s}))
    else:
        print(f"{path}  (top {r.meta['top']}, {time.time() - begin:.1f} s)")
        print(f"  {s['operators']:,} operators, {s['registers']:,} registers, {s['edges']:,} edges, deepest path {s['deepest_path']} levels")
        print(f"  first-guess slowest register input: {s['worst_analytic_arrival_ns']:.3f} ns, before synthesis")
        if r.meta["memories_over_limit"]:
            print(f"  warning: large memories became registers; use --macro-lib instead: {'; '.join(r.meta['memories_over_limit'][:5])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
