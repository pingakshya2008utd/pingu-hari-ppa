# RTL timing and area predictor

Predicts post-synthesis timing and area from RTL, using only open-source tools. Yosys turns the RTL into a graph of single-bit operators, and graph neural networks predict the arrival time at each register and the logic area. Slack, WNS, TNS and maximum frequency are calculated from the arrival times.

**Status:** early. The AWS setup, toolchain and raw RTL collection work. The first [graphs](graphs/README.md) are published. Labels and models are not written yet.

## Layout

| Path | Contents |
| :--- | :--- |
| [designs/sources.tsv](designs/sources.tsv) | RTL sources, with design family and data split |
| [designs/lock/](designs/lock) | Exact commit, checksum and license files found for each source |
| [scripts/fetch_sources.sh](scripts/fetch_sources.sh) | Downloads every source at its recorded commit |
| [scripts/get_circuitnet_samples.py](scripts/get_circuitnet_samples.py) | Copies single RTL files out of CircuitNet without the full download |
| [samples/circuitnet/](samples/circuitnet) | Seven small CircuitNet designs, for demos |
| [graphs/](graphs) | 5,129 designs as graphs, ready to load. See its [README](graphs/README.md) |
| [infra/](infra) | AWS machines, toolchain install and automatic shutdown. See its [README](infra/README.md) |

## Raw data

The raw data is 19 archives, about 2.1 GB. Only a few [small samples](samples/circuitnet) are stored in this repository. To download everything, on a Linux machine with `git`, `curl`, `jq` and `zstd`, and with `/data` and `/scratch` writable:

```sh
scripts/fetch_sources.sh
```

Archives go to `/data/raw` and unpacked sources to `/scratch/src`. Rebuilt archives hold the same files, but their checksums can differ from the recorded ones because file timestamps differ.

| Split | Sources |
| :--- | :--- |
| Train | VeeR EL2, CVA6, BlackParrot, MemPool, Rocket, BOOM, Gemmini, VexRiscv, Corundum, PULP AXI and common cells, CircuitNet 3.0 |
| Validation | XiangShan, Vortex |
| Test only | OpenTitan, NVDLA (`nv_small`, and the TILOS version), OpenC910 |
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
