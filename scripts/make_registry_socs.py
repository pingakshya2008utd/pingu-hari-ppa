#!/usr/bin/env python3
"""Write designs/registry/NAME.yaml for the OpenPiton, NE16, Neureka, RedMulE and Caliptra blocks.

usage: scripts/make_registry_socs.py SOURCE_ROOT      (after fetch_sources.sh and prepare_sources.sh)
Each block lists only the files its top module can reach, so unused dependencies such as Ibex never enter.
Caliptra contains code derived from OpenTitan, a test design. Blocks that use an OpenTitan IP are refused;
the small OpenTitan helper cells a block does use are recorded under opentitan_helpers.
"""
import json
import os
import pathlib
import re
import sys

import yaml

from ppa.graph.convert import read_file_list

SRC = pathlib.Path(sys.argv[1]).resolve()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "designs/registry"
CAL, ABR, PITON = SRC / "caliptra", SRC / "caliptra/submodules/adams-bridge", SRC / "openpiton/piton/design"
os.environ.update(CALIPTRA_ROOT=str(CAL), ADAMSBRIDGE_ROOT=str(ABR),
                  CALIPTRA_PRIM_ROOT=str(CAL / "src/caliptra_prim_generic"), CALIPTRA_PRIM_MODULE_PREFIX="caliptra_prim_generic")
FAMILY = {"openpiton": "openpiton", "ne16": "pulp-nn", "neureka": "pulp-nn", "redmule": "redmule", "caliptra": "caliptra"}
# source -> top -> extra options
BLOCKS = {
    "ne16": {"ne16_top_wrap": {}},
    "neureka": {"neureka_top_wrap": {"params": ["PE_H=4", "PE_W=4"]}},     # the authors' configuration; the default is -1
    "redmule": {"redmule_wrap": {}},
    "caliptra": {t: {} for t in ("ecc_top", "hmac_ctrl", "hmac_drbg", "sha256_ctrl", "sha512_ctrl", "sha512_masked_core", "doe_ctrl", "kv", "pv", "dv", "soc_ifc_wrap", "ntt_top")},
    "openpiton": {t: {} for t in ("sparc", "l2", "l15", "fpu", "dmbr", "dynamic_node_top_wrap", "sparc_exu", "sparc_ifu", "lsu", "tlu", "sparc_ffu", "sparc_mul_top", "tile")},
}
LISTS = {"kv": "keyvault", "pv": "pcrvault", "dv": "datavault", "soc_ifc_wrap": "soc_ifc_top"}
UNIT = re.compile(r"^\s*(?:module|interface|package)\s+(?:automatic\s+|static\s+)?(\w+)", re.M)
OPENTITAN_IP = re.compile(r"/(aes|kmac|csrng|sha3|edn|entropy_src|lc_ctrl|abr_sha3)/rtl/(?!.*_pkg\.sv)")


def closure(files, include, top):
    """The files reachable from top by name, in their original order, plus files that only hold defines."""
    def text(f):
        return re.sub(r"//[^\n]*|/\*.*?\*/", "", f.read_text(errors="replace"), flags=re.S)

    def included(t, near, seen):
        for name in re.findall(r'`include\s+"([^"]+)"', t):
            f = next((d / name for d in [near, *include] if (d / name).is_file()), None)
            if f and f not in seen:
                seen.add(f)
                t += included(text(f), f.parent, seen)
        return t

    own = {f: text(f) for f in files}
    where = {}
    for f in files:
        for unit in UNIT.findall(own[f]):
            where.setdefault(unit, f)
    keep, todo = set(), [where[top]]
    while todo:
        f = todo.pop()
        if f not in keep:
            keep.add(f)
            words = set(re.findall(r"\w+", included(own[f], f.parent, set())))
            words |= {w.replace("_prim_", "_prim_generic_") for w in words if "_prim_" in w}   # chosen by a macro
            todo += [where[w] for w in words if w in where]
    return [f for f in files if f in keep or not UNIT.search(own[f])]


def sources(source, top):
    if source == "openpiton":
        files = [f for d in ("chip", "common") for f in sorted((PITON / d).rglob("*.v"))
                 if not re.search(r"/(xilinx|sim|ariane|pico)/", str(f)) and not f.with_name(f.name + ".pyv").exists()]
        files = [PITON / "include/define.tmp.h", *files]   # its defines are used without an include
        return files, [PITON / "include"], ["PITON_OST1", "NO_SCAN"]
    if source == "caliptra":
        name = LISTS.get(top, top)
        path = next(p for d in (CAL / "src", ABR / "src") for p in d.glob(f"*/config/{name}.vf"))
        files, include, defines = read_file_list(path)
        include.append(ABR / "src/abr_prim/rtl")   # assertion macros, missing from ntt_top's list
    else:
        files, include, defines = read_file_list(SRC / f"lists/{source}.f")
    if source != "openpiton":
        files += [SRC / "wrappers" / f"{top}.sv"] if (SRC / "wrappers" / f"{top}.sv").exists() else []
    clean = [pathlib.Path(os.path.normpath(f)) for f in files]
    return list(dict.fromkeys(clean)), [pathlib.Path(os.path.normpath(i)) for i in dict.fromkeys(include)], defines


def main():
    for source, tops in BLOCKS.items():
        lock = json.loads((ROOT / f"designs/lock/{source}.json").read_text())
        for top, extra in tops.items():
            files, include, defines = sources(source, top)
            files = closure(files, include, top)
            ip = [f.name for f in files if OPENTITAN_IP.search(str(f))]
            name = f"{source}_{top}" if not top.startswith(source) else top
            if ip:
                print(f"{name:28} REFUSED: uses OpenTitan IP: {', '.join(ip[:4])}{' ...' if len(ip) > 4 else ''}")
                (OUT / f"{name}.yaml").unlink(missing_ok=True)
                continue
            helpers = [f.name for f in files if re.search(r"/(caliptra_prim|abr_prim)\w*/", str(f)) and not f.name.endswith("_pkg.sv")]
            memories = [f"memories/{m.stem}.lib" for m in sorted((ROOT / "designs/memories").glob("*.lib")) if any(m.stem in UNIT.findall(f.read_text(errors="replace")) for f in files)]
            entry = dict(name=name, family=FAMILY[source], split="train", source=source, url=lock["url"], commit=lock["commit"], top=top,
                         frontend="verilog" if source == "openpiton" else "slang", files=[str(f.relative_to(SRC)) for f in files],
                         include=[str(i.relative_to(SRC)) for i in include], defines=defines, params=extra.get("params", []), macro_libs=memories)
            if helpers:
                entry["opentitan_helpers"] = helpers
            (OUT / f"{name}.yaml").write_text(yaml.safe_dump(entry, sort_keys=False, width=200))
            print(f"{name:28} {len(files):4} files {len(memories):2} macros {len(helpers):3} OpenTitan helpers")


if __name__ == "__main__":
    main()
