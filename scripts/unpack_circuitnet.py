#!/usr/bin/env python3
"""Unpack only the RTL from the CircuitNet 3.0 archive. usage: scripts/unpack_circuitnet.py ZIP OUTPUT_DIR

original/ holds the archive's original set. augment/ holds the RTL that appears only in its augmented set,
which may include logic that was changed at random. Labels are never unpacked.
"""
import pathlib
import sys
import zipfile

archive, out = zipfile.ZipFile(sys.argv[1]), pathlib.Path(sys.argv[2])
seen = set()
for name, folder in (("original", "circuitNetv3/dataset/RTL/"), ("augment", "circuitNetv3/dataset_augment/RTL/")):
    (out / name).mkdir(parents=True, exist_ok=True)
    files = [f for f in archive.namelist() if f.startswith(folder) and f.endswith(".v") and "/" not in f[len(folder):] and f[len(folder):] not in seen]
    for f in files:
        (out / name / f[len(folder):]).write_bytes(archive.read(f))
        seen.add(f[len(folder):])
    print(name, len(files))
