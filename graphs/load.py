"""Load one graph from this folder.

    from load import load
    graph, names = load("openpiton_l2")      # a chip block
    graph, names = load("circuitnet/NAME")   # after unpacking circuitnet.tar.zst

Needs: pip install "torch<2.16" torch_geometric pandas pyarrow zstandard
"""
import io
import pathlib

import pandas as pd
import torch
import zstandard

HERE = pathlib.Path(__file__).resolve().parent


def load(name):
    base = HERE / (name if "/" in name else f"chips/{name}")
    packed = pathlib.Path(f"{base}.pt.zst")
    if packed.exists():
        with open(packed, "rb") as f:
            data = io.BytesIO(zstandard.ZstdDecompressor().stream_reader(f).read())
    else:
        data = f"{base}.pt"
    # The files are Python pickles, so load only copies you trust.
    return torch.load(data, weights_only=False), pd.read_parquet(f"{base}.names.parquet")


if __name__ == "__main__":
    import sys
    graph, names = load(sys.argv[1])
    print(graph)
    print(names.head())
