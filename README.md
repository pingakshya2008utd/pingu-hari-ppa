# RTL timing and area predictor

Predicts post-synthesis timing and area from RTL, using only open-source tools. Yosys turns the RTL into a graph of single-bit operators, and graph neural networks predict the arrival time at each register and the logic area. Slack, WNS, TNS and maximum frequency are calculated from the arrival times.

**Status:** early. The AWS setup, toolchain and raw RTL collection work. So does [RTL-to-graph conversion](#convert-rtl-to-graphs). Labels and models are not written yet.

## Layout

| Path | Contents |
| :--- | :--- |
| [designs/sources.tsv](designs/sources.tsv) | RTL sources, with design family and data split |
| [designs/lock/](designs/lock) | Exact commit, checksum and license files found for each source |
| [scripts/fetch_sources.sh](scripts/fetch_sources.sh) | Downloads every source at its recorded commit |
| [scripts/get_circuitnet_samples.py](scripts/get_circuitnet_samples.py) | Copies single RTL files out of CircuitNet without the full download |
| [samples/circuitnet/](samples/circuitnet) | Seven small CircuitNet designs, for demos |
| [src/ppa/graph/](src/ppa/graph) | RTL-to-graph conversion |
| [src/ppa/analytic/](src/ppa/analytic) | Liberty reader and the simple delay model behind the first-guess arrival times |
| [designs/registry/](designs/registry) | Files, top module and options for each chip block |
| [tests/](tests) | Tests. Run with `pip install -e '.[test]'`, then `pytest` |
| [graphs/](graphs) | 5,129 designs as graphs, ready to load. See its [README](graphs/README.md) |
| [infra/](infra) | AWS machines, toolchain install and automatic shutdown. See its [README](infra/README.md) |

## Convert RTL to graphs

Needs Python 3.11+ and [Yosys](https://github.com/YosysHQ/yosys) on the `PATH`. It was tested with Yosys 0.72. The easiest way to get Yosys is the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) or, on a Mac, `brew install yosys`. Files that need full SystemVerilog support also need a Yosys build with `read_slang`.

```sh
git clone https://github.com/pingakshya2008utd/pingu-hari-ppa.git && cd pingu-hari-ppa
pip install -e .
rtl2graph samples/circuitnet/*.ALU.*.v -o out
rtl2graph rtl/ --top soc -I rtl/include -D FPGA=0 -P WIDTH=32 -o out
rtl2graph files.f --top core --macro-lib fakeram45_256x32.lib -o out
```

The first command works as is. In the other two, replace the paths with your own. `rtl2graph --help` lists every option.

It takes Verilog and SystemVerilog as files, folders or `.f` lists, which can contain `+incdir+` and `+define+`. For each design it writes:

- `NAME.pt`: a PyTorch Geometric graph. Nodes are single-bit operators, registers, ports and memory macro pins. Edges are the wires between them, marked as data, select, enable or reset.
- `NAME.names.parquet`: the RTL name of each named node.

From Python:

```python
from ppa.graph.convert import rtl_to_graph
result = rtl_to_graph(["alu.v"], top="ALU")
result.graph.stats
```

To rebuild the published [graphs](graphs/README.md), on Linux:

```sh
scripts/fetch_sources.sh                            # download, see Raw data below
python scripts/unpack_circuitnet.py /data/raw/circuitNetv3.zip /scratch/src/circuitnet
python scripts/make_registry.py /scratch/src        # blocks from OpenROAD-flow-scripts
scripts/prepare_sources.sh                          # PULP dependencies, OpenPiton preprocessing, two source patches
python scripts/make_memory_libs.py /scratch/src     # memory macros for OpenPiton
python scripts/make_registry_socs.py /scratch/src
python -m ppa.graph.run chips --src /scratch/src --out /data/graphs -j 4
python -m ppa.graph.run circuitnet --src /scratch/src/circuitnet --out /data/graphs -j 15
```

OpenPiton's cache macros in [designs/memories/](designs/memories) are estimates fitted to the FakeRAM45 files, not real memories.

Caliptra contains code derived from OpenTitan, which is a test design. Blocks that use its AES, KMAC, CSRNG, SHA3, EDN, entropy source or life-cycle code are refused. Small helper cells, such as flops, remain in some blocks and are listed in each registry file under `opentitan_helpers`.

Limits:

- Memories over 4,096 bits should be macros. Pass the macro's Liberty file, or they become registers, with a warning.
- Combinational loops are refused.
- Clock gates in SweRV pass the clock straight through, as in the OpenROAD reference flow, so their enable logic is not in the graph.
- Corundum's `lfsr.v` uses a constant function that Yosys cannot evaluate in reasonable time at 10G Ethernet widths, so blocks that use it that way fail.
- Modules whose parameters have no usable default, such as most of PULP AXI, need a wrapper that sets them.

## Raw data

The raw data is about 2.2 GB of archives. Only a few [small samples](samples/circuitnet) are stored in this repository. To download everything, on a Linux machine with `git`, `curl`, `jq` and `zstd`, and with `/data` and `/scratch` writable:

```sh
scripts/fetch_sources.sh
```

Archives go to `/data/raw` and unpacked sources to `/scratch/src`. Rebuilt archives hold the same files, but their checksums can differ from the recorded ones because file timestamps differ.

| Split | Sources |
| :--- | :--- |
| Train | VeeR EL2, CVA6, BlackParrot, MemPool, Rocket, BOOM, Gemmini, VexRiscv, Corundum, PULP AXI and common cells, OpenPiton, NE16, Neureka, RedMulE, Caliptra (its own blocks only), CircuitNet 3.0 |
| Validation | XiangShan, Vortex |
| Test only | OpenTitan, NVDLA (`nv_small`, and the TILOS version), OpenC910, MIAOW, Nyuzi, Wally |
| Mixed | OpenROAD-flow-scripts: SweRV and JPEG are for training. Its Ibex copy is test only, because OpenTitan contains Ibex |

Splits are by design family, so variants of one core never sit on both sides. Never tune on a test family.

Known gaps:

- Rocket, BOOM, Gemmini, XiangShan and VexRiscv must be generated from Scala before Yosys can read them.
- MemPool needs more dependencies, fetched with Bender.
- From CircuitNet 3.0, only the RTL is used. Its labels come from commercial tools. The public archive has 902 RTL files in its original set and 5,097 in its augmented set, which includes those 902.

## Licenses

Each source keeps its own license. Check it before redistributing any RTL. The archives for these two do not include the top-level license, so read it upstream: [TILOS MacroPlacement](https://github.com/TILOS-AI-Institute/MacroPlacement) (BSD-3-Clause) and [OpenROAD-flow-scripts](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts) (`LICENSE_BUILD_RUN_SCRIPTS`; individual designs have their own).

Each graph in [graphs/](graphs) follows the license of the design it came from. Some are GPL-2.0.

No license has been chosen yet for the code in this repository.
