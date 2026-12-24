"""Run Yosys up to, but not including, technology mapping, and return the design as JSON.

This is the front end of the golden_v1 recipe, so register names match the labeled netlist.
"""
import json
import pathlib
import re
import subprocess

MAX_MEMORY_BITS = 4096   # larger memories should be macros, not registers
# How to read the RTL. "auto" tries these in order until one works.
READERS = {"verilog": "Yosys, as SystemVerilog", "verilog2005": "Yosys, as plain Verilog", "slang": "slang, full SystemVerilog"}


class ExportError(Exception):
    """Yosys could not read or elaborate the design."""


class ExportTimeout(ExportError):
    pass


def script(design, src, work, reader):
    def q(p):
        return f'"{p}"'

    top = design.get("top")
    pick_top = f"-top {top}" if top else "-auto-top"
    files = [src / f for f in design["files"]]
    opts = [f"-D{d}" for d in design.get("defines", [])] + [f"-I{src / i}" for i in design.get("include", [])]
    params = [p.split("=", 1) for p in design.get("params", [])]
    libs = [f"read_liberty -overwrite -setattr liberty_cell -lib -ignore_miss_func {q(src / m)}" for m in design.get("macro_libs", [])]
    if reader == "slang":
        spaced = [str(f) for f in files if " " in str(f)]
        if spaced:
            raise ExportError(f"the slang reader cannot open paths with spaces: {spaced[0]}")
        # The same options as the OpenROAD reference flow. read_verilog defines SYNTHESIS by itself.
        opts = ["-DSYNTHESIS", "--compat=vcs", "--ignore-assertions"] + opts
        opts += [f"-G{k}={v}" for k, v in params] + ([f"--top {top}"] if top else [])
        for m in design.get("macro_libs", []):   # the Liberty view wins over any model in the source
            opts += [f"--blackboxed-module {c}" for c in re.findall(r'^\s*cell\s*\(\s*"?(\w+)', (src / m).read_text(errors="replace"), re.M)]
        # Slang needs the macros first; for read_verilog the Liberty view must replace any stub in the source.
        lines = libs + [f"read_slang {' '.join(opts)} {' '.join(map(str, files))}", f"hierarchy -check {pick_top}"]
    else:
        sv = "-sv " if reader == "verilog" else ""
        chparam = "".join(f" -chparam {k} {v}" for k, v in params)
        lines = [f"read_verilog {sv}{' '.join(opts)} {' '.join(q(f) for f in files)}"] + libs + [f"hierarchy -check {pick_top}{chparam}"]
    synth = f"synth -flatten {pick_top} -nofsm -noabc"
    return "\n".join(lines + [
        f"{synth} -run begin:fine",
        f"tee -q -o {q(work / 'memories.txt')} dump t:$mem_v2",
        f"{synth} -run fine:",
        "chformal -remove", "delete t:$print", "opt -purge", "simplemap", "opt_clean -purge",
        f"write_json {q(work / 'design.json')}",
    ]) + "\n"


def big_memories(text):
    found = []
    for cell in text.split("cell $mem_v2 ")[1:]:
        num = {k: int(v.split("'")[-1], 2) if "'" in v else int(v) for k, v in re.findall(r"parameter (?:signed )?\\(SIZE|WIDTH|WR_PORTS) (\S+)", cell)}
        if num.get("WR_PORTS") == 0:   # a ROM becomes logic, not registers
            continue
        if num.get("SIZE", 0) * num.get("WIDTH", 0) > MAX_MEMORY_BITS:
            memid = re.search(r'parameter \\MEMID "((?:[^"\\]|\\.)*)"', cell)
            name = memid[1].replace("\\\\", "\\").lstrip("\\") if memid else "memory"
            found.append(f"{name} {num['SIZE']}x{num['WIDTH']}")
    return found


def _yosys(design, src, work, reader, timeout):
    (work / "memories.txt").unlink(missing_ok=True)
    (work / "export.ys").write_text(script(design, src, work, reader))
    cmd = ["yosys", "-Q", "-q", "-l", str(work / "yosys.log"), "-s", str(work / "export.ys")]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ExportTimeout(f"Yosys took over {timeout} s") from None
    except FileNotFoundError:
        raise ExportError("yosys is not installed or not on PATH") from None
    if p.returncode:
        log = (p.stdout + p.stderr).splitlines()
        errors = [x for x in log if "ERROR" in x or "error:" in x] or log[-2:] or [f"Yosys stopped with exit code {p.returncode}"]
        raise ExportError(" | ".join(errors[:2])[:400])


def run(design, src, work, timeout=7200):
    """Returns (module, top name, list of memories over the size limit, reader used)."""
    src, work = pathlib.Path(src), pathlib.Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    readers = design.get("frontend", "auto")
    if readers == "auto":
        plain = all(str(f).endswith((".v", ".vh", ".h")) for f in design["files"])
        readers = ["verilog", "verilog2005", "slang"] if plain else ["verilog", "slang"]
    elif isinstance(readers, str):
        readers = [readers]
    failures = []
    for reader in readers:
        try:
            _yosys(design, src, work, reader, timeout)
            break
        except ExportTimeout as e:
            dump = work / "memories.txt"
            big = big_memories(dump.read_text()) if dump.exists() else []
            raise ExportTimeout(f"{e}" + (f"; memories that should be macros: {', '.join(big)}" if big else "")) from None
        except ExportError as e:
            failures.append(f"{reader}: {e}")
    else:
        raise ExportError(" || ".join(failures))
    with open(work / "design.json") as f:
        modules = json.load(f)["modules"]
    top = design.get("top")
    if top not in modules:   # chosen by Yosys, or renamed because of parameters
        tops = [n for n, m in modules.items() if int(str(m.get("attributes", {}).get("top", "0")), 2)]
        if len(tops) != 1:
            raise ExportError(f"cannot tell which module is the top: {', '.join(tops) or 'none marked'}. Name it explicitly.")
        top = tops[0]
    return modules[top], top, big_memories((work / "memories.txt").read_text()), reader
