#!/usr/bin/env python3
"""Write FakeRAM-style Liberty files for OpenPiton's memory wrappers, so large memories stay macros.

usage: scripts/make_memory_libs.py SOURCE_ROOT      (after prepare_sources.sh)
Yosys reads each wrapper to get its ports and memory size. Area and clock-to-output delay come from a
log-linear fit to the 26 FakeRAM45 files in OpenROAD-flow-scripts. These are estimates, not real memories.
Files go to designs/memories and are copied to SOURCE_ROOT/memories.
"""
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np

SRC = pathlib.Path(sys.argv[1]).resolve()
OUT = pathlib.Path(__file__).resolve().parents[1] / "designs/memories"
PITON = SRC / "openpiton/piton/design"
MODULE = {"sram_l1d_data": "sram_l1d_data_piton"}   # where it differs from the file name
EXTRA = {"chip/tile/sparc/srams/rtl/bw_r_rf32x152b.v": "rclk"}   # other memories over the limit -> clock


def fit():
    rows = []
    for f in (SRC / "orfs/flow/platforms/nangate45/lib").glob("fakeram45_*.lib"):
        t, (words, bits) = f.read_text(), map(int, re.findall(r"\d+", f.stem)[1:])
        delay = re.search(r"rising_edge.*?cell_rise.*?values \(\"([\d.]+)\"\)", t, re.S)[1]
        rows.append((words, bits, float(re.search(r"area : ([\d.]+)", t)[1]), float(delay)))
    a = np.array(rows)
    x = np.c_[np.ones(len(a)), np.log(a[:, 0]), np.log(a[:, 1])]
    area, delay = (np.linalg.lstsq(x, np.log(a[:, c]), rcond=None)[0] for c in (2, 3))
    for name, w, c in (("area", area, 2), ("delay", delay, 3)):
        print(f"fit {name}: median error {np.median(np.abs(np.exp(x @ w) / a[:, c] - 1)):.0%} over {len(a)} files")
    return lambda words, bits, w: math.exp(w @ [1, math.log(words), math.log(bits)]), area, delay


def inspect(path, module):
    """Ports and memory size, from Yosys."""
    with tempfile.TemporaryDirectory() as t:
        out = f"{t}/m.json"
        files = " ".join(map(str, [path, *sorted((PITON / "common/rtl").glob("bram_*.v"))]))
        cmd = f"read_verilog -sv -DNO_SCAN -DPITON_OST1 -I{PITON}/include {files}; hierarchy -top {module}; proc; flatten; opt; memory -nomap; opt_clean; write_json {out}"
        subprocess.run(["yosys", "-q", "-p", cmd], check=True, capture_output=True, text=True)
        m = json.load(open(out))["modules"][module]
    mems, driver = [], {}   # driver: output bit -> bits it depends on within the same cycle
    for c in m["cells"].values():
        if re.match(r"\$\w*dff", c["type"]):
            continue
        ins = {b for p, bits in c["connections"].items() if c["port_directions"][p] == "input" for b in bits}
        if c["type"] == "$mem_v2":
            n = {k: int(c["parameters"][k], 2) for k in ("SIZE", "WIDTH", "RD_CLK_ENABLE", "RD_PORTS")}
            mems.append(n)
            for i in range(n["RD_PORTS"]):
                if not n["RD_CLK_ENABLE"] >> i & 1:
                    driver.update({b: ins for b in c["connections"]["RD_DATA"][i * n["WIDTH"]:(i + 1) * n["WIDTH"]]})
        else:
            driver.update({b: ins for p, bits in c["connections"].items() if c["port_directions"][p] == "output" for b in bits})
    if not mems:
        return None
    inputs = {b: p for p, v in m["ports"].items() if v["direction"] == "input" for b in v["bits"]}
    seen, todo = set(), [b for v in m["ports"].values() if v["direction"] == "output" for b in v["bits"]]
    while todo:
        b = todo.pop()
        if b not in seen:
            seen.add(b)
            todo += driver.get(b, ())
    direct = sorted({inputs[b] for b in seen if b in inputs})
    if direct:
        raise SystemExit(f"{module}: inputs {direct} reach an output without a clock edge, so it cannot be this kind of macro")
    return {p: (v["direction"], len(v["bits"])) for p, v in m["ports"].items()}, max(x["SIZE"] for x in mems), sum(x["WIDTH"] for x in mems)


def liberty(name, clock, ports, words, bits, area, delay):
    def scalar(kind, a, b, value):
        return f'timing() {{ related_pin : "{clock}"; timing_type : {kind}; {a}(scalar) {{ values ("{value:.3f}"); }} {b}(scalar) {{ values ("{value:.3f}"); }}'
    types = "".join(f"    type (bus{w}) {{ base_type : array; data_type : bit; bit_width : {w}; bit_from : {w - 1}; bit_to : 0; downto : true; }}\n" for w in sorted({w for _, w in ports.values()}))
    pins = ""
    for p, (direction, w) in ports.items():
        head = f"        bus({p}) {{ bus_type : bus{w}; " if w > 1 else f"        pin({p}) {{ "
        if p == clock:
            pins += head + "direction : input; capacitance : 25.000; clock : true; }\n"
        elif direction == "output":
            slew = "".join(f' {n}(slew) {{ index_1 ("5.000, 500.000"); values ("0.009, 0.227"); }}' for n in ("rise_transition", "fall_transition"))
            pins += head + "direction : output; max_capacitance : 500.000;\n            " + scalar("rising_edge", "cell_rise", "cell_fall", delay) + slew + " }\n        }\n"
        else:
            pins += head + "direction : input; capacitance : 5.000;\n            " + "\n            ".join(scalar(k, "rise_constraint", "fall_constraint", 0.05) + " }" for k in ("setup_rising", "hold_rising")) + "\n        }\n"
    return f"""library({name}) {{
    technology (cmos);
    delay_model : table_lookup;
    comment : "Estimated {words}x{bits} memory, fitted to FakeRAM45. Not a real memory.";
    time_unit : "1ns";
    voltage_unit : "1V";
    current_unit : "1uA";
    leakage_power_unit : "1nW";
    pulling_resistance_unit : "1kohm";
    capacitive_load_unit (1,ff);
    nom_process : 1;
    nom_temperature : 25.000;
    nom_voltage : 1.1;
    slew_derate_from_library : 1.000;
    slew_lower_threshold_pct_fall : 20.000;
    slew_upper_threshold_pct_fall : 80.000;
    slew_lower_threshold_pct_rise : 20.000;
    slew_upper_threshold_pct_rise : 80.000;
    input_threshold_pct_fall : 50.000;
    input_threshold_pct_rise : 50.000;
    output_threshold_pct_fall : 50.000;
    output_threshold_pct_rise : 50.000;
    default_max_transition : 0.227;
    lu_table_template(slew) {{ variable_1 : total_output_net_capacitance; index_1 ("1000, 1001"); }}
{types}    cell({name}) {{
        area : {area:.3f};
        interface_timing : true;
        memory() {{ type : ram; address_width : {math.ceil(math.log2(words))}; word_width : {bits}; }}
{pins}    }}
}}
"""


def main():
    predict, area, delay = fit()
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    memories = [(f, "MEMCLK") for f in sorted(PITON.glob("chip/**/sram_wrappers/*.tmp.v"))] + [(PITON / f, clock) for f, clock in EXTRA.items()]
    for f, clock in memories:
        stem = f.name.split(".")[0]
        name = MODULE.get(stem, stem)
        found = inspect(f, name)
        if not found:
            print(f"{name}: no memory found")
            continue
        ports, words, bits = found
        if words * bits <= 4096:
            print(f"{name}: {words}x{bits} is small enough to stay registers")
            continue
        (OUT / f"{name}.lib").write_text(liberty(name, clock, ports, words, bits, predict(words, bits, area), predict(words, bits, delay)))
        print(f"{name}: {words}x{bits} area {predict(words, bits, area):,.0f} um2, clock to output {predict(words, bits, delay):.3f} ns")
    shutil.copytree(OUT, SRC / "memories", dirs_exist_ok=True)


if __name__ == "__main__":
    main()
