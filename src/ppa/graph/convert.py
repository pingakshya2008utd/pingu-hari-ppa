"""Convert RTL to a graph of single-bit operators.

    from ppa.graph.convert import rtl_to_graph
    result = rtl_to_graph(["alu.v"], top="ALU")
    result.graph      # ppa.graph.build.Graph, numpy arrays
    result.data()     # torch_geometric Data
"""
import json
import os
import pathlib
import re
import tempfile
from dataclasses import dataclass

import numpy as np

from ppa.analytic.arrival import CELLS, DelayModel
from ppa.analytic.liberty import Library
from ppa.graph import export
from ppa.graph.build import NODE_FEATURES, NODE_TYPES, ROLES, Graph, build

DEFAULT_MODEL = pathlib.Path(__file__).resolve().parents[1] / "analytic" / "nangate45.json"
RTL_SUFFIXES = (".v", ".sv")
LIST_SUFFIXES = (".f", ".fl", ".flist")


def delay_model(liberty=None):
    """The packaged Nangate45 delay model, or one fitted to a Nangate45-style Liberty file."""
    if liberty:
        return DelayModel.fit(Library(liberty), CELLS["nangate45"])
    return DelayModel(**json.loads(DEFAULT_MODEL.read_text()))


def macro_info(path):
    """cell -> bits, area, clock pins and clock-to-output delay, from a memory macro's Liberty file."""
    lib, out = Library(path), {}
    for cell, group in lib.cells.items():
        pins = group.all("pin") + [p for b in group.all("bus") for p in [b, *b.all("pin")]]
        clocks = {p.args[0] for p in pins if p.attrs.get("clock") == "true"}
        delays = [0.0] + [lib._lookup(t, 0.0, 0.0) * lib.to_ns for p in pins for arc in p.all("timing") for n in ("cell_rise", "cell_fall") for t in arc.all(n)]
        size = re.search(r"(\d+)x(\d+)", cell)
        out[cell] = dict(bits=int(size[1]) * int(size[2]) if size else 0, area=lib.area(cell), clocks=clocks, clk_to_q=max(delays))
    return out


def read_file_list(path):
    """Files, include folders and defines from a .f list. $NAME and ${NAME} come from the environment."""
    files, include, defines = [], [], []
    for line in path.read_text().splitlines():
        for word in os.path.expandvars(re.sub(r"(^|\s)(//|#).*", "", line)).split():
            if word.startswith("+incdir+"):
                include += [path.parent / d for d in word[8:].split("+") if d]
            elif word.startswith("+define+"):
                defines += [d for d in word[8:].split("+") if d]
            elif word.startswith(("+", "-")):
                raise export.ExportError(f"{path.name}: option {word} is not supported; only file names, +incdir+ and +define+ are")
            elif "$" in word:
                raise export.ExportError(f"{path.name}: set the environment variable used in {word}")
            else:
                files.append(path.parent / word)
    return files, include, defines


def find_rtl(paths):
    """Expand folders and file lists. Returns files, include folders and defines."""
    files, include, defines = [], [], []
    for p in map(pathlib.Path, paths):
        if p.is_dir():
            files += sorted(f for f in p.rglob("*") if f.suffix in RTL_SUFFIXES)
        elif p.suffix in LIST_SUFFIXES:
            if not p.is_file():
                raise export.ExportError(f"file not found: {p}")
            for total, part in zip((files, include, defines), read_file_list(p)):
                total += part
        else:
            files.append(p)
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        raise export.ExportError(f"file not found: {missing[0]}")
    if not files:
        raise export.ExportError("no .v or .sv files given")
    return files, include, defines


@dataclass
class Result:
    graph: Graph
    meta: dict

    def data(self):
        """PyTorch Geometric Data. level_order[level_ptr[i]:level_ptr[i+1]] are the nodes of level i."""
        import torch
        from torch_geometric.data import Data
        g = self.graph
        order = np.argsort(g.level, kind="stable")
        data = Data(
            x=torch.from_numpy(g.x), node_type=torch.from_numpy(g.type.astype(np.int64)),
            edge_index=torch.from_numpy(g.edge_index), edge_role=torch.from_numpy(g.edge_role.astype(np.int64)),
            edge_sinks=torch.from_numpy(g.edge_sinks.astype(np.int64)), word_edge_index=torch.from_numpy(g.word_edge),
            level=torch.from_numpy(g.level.astype(np.int64)), start=torch.from_numpy(g.start), level_order=torch.from_numpy(order),
            level_ptr=torch.from_numpy(np.searchsorted(g.level[order], np.arange(g.level.max(initial=0) + 2))),
        )
        data.meta = {**self.meta, "stats": g.stats, "node_types": NODE_TYPES, "node_features": NODE_FEATURES, "edge_roles": ROLES}
        return data

    def save(self, folder):
        """Write NAME.pt (graph) and NAME.names.parquet (node -> RTL name)."""
        import pandas as pd
        import torch
        folder = pathlib.Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        path, g = folder / f"{self.graph.name}.pt", self.graph
        torch.save(self.data(), f"{path}.part")
        pathlib.Path(f"{path}.part").rename(path)
        nodes = sorted(g.names)
        pd.DataFrame({"node": nodes, "name": [g.names[i] for i in nodes], "kind": [NODE_TYPES[g.type[i]] for i in nodes]}).to_parquet(folder / f"{g.name}.names.parquet")
        return path


def convert(design, src=".", work=None, model=None):
    """design: dict with files and optionally name, top, include, defines, params, macro_libs, frontend, timeout. Paths are relative to src."""
    if work is None:
        with tempfile.TemporaryDirectory() as t:
            return convert(design, src, t, model)
    module, top, big, reader = export.run(design, src, work, design.get("timeout", 7200))
    macros = {}
    for lib in design.get("macro_libs", []):
        macros.update(macro_info(pathlib.Path(src) / lib))
    graph = build(module, design.get("name") or top.lstrip("$\\"), model or delay_model(), macros)
    meta = {k: v for k, v in design.items() if k not in ("files", "include")}
    return Result(graph, {**meta, "top": top, "reader": reader, "memories_over_limit": big, "front_end": "golden_v1", "library": "nangate45"})


def rtl_to_graph(paths, top=None, include=(), defines=(), params=(), macro_libs=(), frontend="auto", name=None, liberty=None, work=None):
    """Convert RTL files, folders or .f lists to a graph. Without top, Yosys picks the module nothing else uses."""
    def full(items):
        return [str(pathlib.Path(p).resolve()) for p in items]
    files, more_include, more_defines = find_rtl(paths)
    design = dict(name=name, top=top, files=full(files), include=full([*include, *more_include]), defines=[*defines, *more_defines], params=list(params),
                  macro_libs=full(macro_libs), frontend=frontend)
    return convert(design, "/", work, delay_model(liberty))
