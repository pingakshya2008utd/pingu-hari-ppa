"""Build graphs for many designs in parallel.

python -m ppa.graph.run chips      --src /scratch/src --out /data/graphs [--only jpeg swerv] [-j 4]
python -m ppa.graph.run circuitnet --src /scratch/src/circuitnet --out /data/graphs -j 15
"""
import argparse
import json
import multiprocessing as mp
import pathlib
import shutil
import time
import traceback
from dataclasses import asdict

from ppa.graph.build import GraphError
from ppa.graph.convert import convert, delay_model
from ppa.graph.export import ExportError

ROOT = pathlib.Path(__file__).resolve().parents[3]


def one(job):
    design, src, out, work, model, keep = job
    row = {k: design.get(k) for k in ("name", "family", "split", "set", "top")}
    begin = time.time()
    work = pathlib.Path(work) / design["name"]
    try:
        result = convert(design, src, work, model)
        big = result.meta["memories_over_limit"]
        row.update(result.graph.stats, reader=result.meta["reader"], memories_over_limit="; ".join(big), status="memory_over_limit" if big else "ok")
        result.save(out)
    except (ExportError, GraphError) as e:
        row.update(status=type(e).__name__, error=str(e))
    except Exception:
        row.update(status="crash", error=traceback.format_exc()[-600:])
    row["seconds"] = round(time.time() - begin, 1)
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    return row


def chip_designs(only):
    import yaml
    designs = [yaml.safe_load(p.read_text()) for p in sorted((ROOT / "designs/registry").glob("*.yaml"))]
    return [d for d in designs if not only or d["name"] in only]


def circuitnet_designs(src, only):
    """Files are named ID.TOP.CLOCK.v, in original/ and augment/."""
    for path in sorted(pathlib.Path(src).glob("*/*.v")):
        number, top = path.name.split(".")[:2]
        design = dict(name=path.name[:-2], family="circuitnet", split="train", set=path.parent.name, top=top, number=number, frontend=["verilog", "verilog2005"],
                      files=[str(path.relative_to(src))], timeout=300)
        if not only or design["name"] in only:
            yield design


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["chips", "circuitnet"])
    p.add_argument("--src", type=pathlib.Path, required=True)
    p.add_argument("--out", type=pathlib.Path, required=True)
    p.add_argument("--work", type=pathlib.Path, default=pathlib.Path("/scratch/graph_work"))
    p.add_argument("--liberty", help="refit the delay model to this Nangate45 Liberty file")
    p.add_argument("--failed", action="store_true", help="only designs that are not ok in the existing index")
    p.add_argument("--only", nargs="*")
    p.add_argument("-j", type=int, default=4)
    p.add_argument("--keep", action="store_true", help="keep the Yosys files")
    a = p.parse_args()

    import pandas as pd
    out = a.out / a.what
    out.mkdir(parents=True, exist_ok=True)
    model = delay_model(a.liberty)
    (a.out / "nangate45_delay_model.json").write_text(json.dumps(asdict(model), indent=1))
    designs = chip_designs(a.only) if a.what == "chips" else list(circuitnet_designs(a.src, a.only))
    index = out / "index.parquet"
    old = pd.read_parquet(index) if index.exists() else None
    if a.failed and old is not None:
        done = set(old.loc[old["status"] == "ok", "name"])
        designs = [d for d in designs if d["name"] not in done]
    jobs = [(d, a.src, out, a.work / a.what, model, a.keep) for d in designs]
    rows = []
    # fork, not spawn: Ubuntu deletes named locks when the user's last login session ends, which breaks spawned workers.
    with mp.get_context("fork").Pool(a.j, maxtasksperchild=200 if a.what == "circuitnet" else 1) as pool:
        for row in pool.imap_unordered(one, jobs):
            rows.append(row)
            if a.what == "chips" or len(rows) % 250 == 0:
                print(f"[{len(rows)}/{len(jobs)}] {row['name']}: {row['status']} {row.get('operators', '')} operators {row.get('registers', '')} registers "
                      f"depth {row.get('deepest_path', '')} {row['seconds']} s {row.get('memories_over_limit') or ''} {row.get('error', '')[:300]}", flush=True)
    table = pd.DataFrame(rows)
    if old is not None:   # a partial rerun replaces only its own rows
        table = pd.concat([old[~old["name"].isin(table["name"])], table])
    table.sort_values("name").to_parquet(index)
    print(table["status"].value_counts().to_string())


if __name__ == "__main__":
    main()
