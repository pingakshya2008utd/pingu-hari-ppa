#!/usr/bin/env python3
"""Write designs/registry/NAME.yaml for the blocks configured in OpenROAD-flow-scripts.

usage: scripts/make_registry.py SOURCE_ROOT   (the folder holding the unpacked sources, e.g. /scratch/src)
The config files are evaluated by make, so wildcards and variables resolve exactly as in that flow.
"""
import json
import pathlib
import subprocess
import sys

import yaml

SRC = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(__file__).resolve().parents[1] / "designs" / "registry"
LOCK = OUT.parent / "lock"
# block -> (family, split). "unassigned" families are not in the plan's table and must not be trained on until it is decided.
BLOCKS = {
    "jpeg": ("jpeg", "train"), "swerv": ("veer", "train"), "swerv_wrapper": ("veer", "train"),
    "ariane133": ("cva6", "train"), "ariane136": ("cva6", "train"), "cva6": ("cva6", "train"),
    "black_parrot": ("blackparrot", "train"), "bp_be_top": ("blackparrot", "train"), "bp_fe_top": ("blackparrot", "train"),
    "bp_multi_top": ("blackparrot", "train"), "bp_quad": ("blackparrot", "train"),
    "mempool_group": ("mempool", "train"), "tinyRocket": ("rocket-boom", "train"),
    "ibex": ("opentitan", "test"),
    "aes": ("opencores-aes", "unassigned"), "dynamic_node": ("openpiton", "train"), "gcd": ("gcd", "unassigned"),
    "picorv32": ("picorv32", "unassigned"), "tpu": ("tpu", "unassigned"),
}
VARS = ["DESIGN_NAME", "VERILOG_FILES", "VERILOG_INCLUDE_DIRS", "VERILOG_DEFINES", "VERILOG_TOP_PARAMS", "ADDITIONAL_LIBS", "SYNTH_HDL_FRONTEND"]


def evaluate(block):
    flow = SRC / "orfs/flow"
    script = "include $(CFG)\nDESIGN_NICKNAME ?= $(DESIGN_NAME)\nall:\n" + "".join(f"\t$(info {v}=$({v}))\n" for v in VARS) + "\t@:\n"
    args = [f"CFG={flow}/designs/nangate45/{block}/config.mk", f"DESIGN_HOME={flow}/designs", "PLATFORM=nangate45", f"PLATFORM_DIR={flow}/platforms/nangate45"]
    out = subprocess.run(["make", "-s", "-f", "-", *args], input=script, text=True, capture_output=True, check=True, cwd=flow).stdout
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def relative(paths):
    return [str(pathlib.Path(p).resolve().relative_to(SRC)) for p in paths.split()]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    orfs = json.loads((LOCK / "orfs.json").read_text())
    for block, (family, split) in BLOCKS.items():
        v = evaluate(block)
        files = relative(v["VERILOG_FILES"])
        # Clock gates: the platform's model passes the clock straight through, as in the reference flow, so gating logic is dropped.
        if any("OPENROAD_CLKGATE" in (SRC / f).read_text(errors="replace") for f in files if (SRC / f).exists()):
            files.append("orfs/flow/platforms/nangate45/cells_clkgate.v")
        missing = [f for f in files if not (SRC / f).exists()]
        entry = dict(name=block, family=family, split=split, source="orfs", url=orfs["url"], commit=orfs["commit"], top=v["DESIGN_NAME"],
                     frontend="slang" if v["SYNTH_HDL_FRONTEND"] == "slang" else "verilog", files=files, include=relative(v["VERILOG_INCLUDE_DIRS"]),
                     defines=[d for d in v["VERILOG_DEFINES"].replace("-D", " ").split()], params=v["VERILOG_TOP_PARAMS"].split(),
                     macro_libs=relative(v["ADDITIONAL_LIBS"]))
        if missing:
            entry["missing_files"] = missing
        (OUT / f"{block}.yaml").write_text(yaml.safe_dump(entry, sort_keys=False, width=200))
        print(f"{block:15} {split:11} {len(files):4} files {len(entry['macro_libs'])} macro libs" + (f"  MISSING {len(missing)}" if missing else ""))


if __name__ == "__main__":
    main()
