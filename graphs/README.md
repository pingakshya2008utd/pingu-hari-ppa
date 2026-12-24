# RTL graphs

5,129 hardware designs converted from Verilog and SystemVerilog into graphs of single-bit logic operators, for training models that predict timing and area from RTL.

| Set | Graphs | Contents |
| :--- | ---: | :--- |
| [chips/](chips) | 47 | Processor cores, accelerators, caches and crypto blocks, from 264 to 1,164,367 operators |
| [circuitnet.tar.zst](circuitnet.tar.zst) | 5,082 | Small designs from CircuitNet 3.0. The median has 150 operators and 37 registers |

**There are no labels yet.** The graphs contain no synthesized timing or area. The `arrival_ns`, `slew` and `area` features are rough estimates made before synthesis. Do not use them as ground truth.

## Quick start

The files need about 75 MB compressed and 1.6 GB unpacked.

```sh
pip install "torch<2.16" torch_geometric pandas pyarrow zstandard
cd graphs
python load.py openpiton_l2
```

```python
from load import load                    # run from this folder
graph, names = load("openpiton_l2")
print(graph.num_nodes, graph.num_edges)
print(graph.meta["stats"])
```

For the CircuitNet graphs, unpack them first:

```sh
zstd -dc circuitnet.tar.zst | tar -xf -
python load.py circuitnet/2457.ALU.clk
```

The `.pt` files are Python pickles. Loading a pickle can run code, so load only copies you trust.

## Files

| File | Contents |
| :--- | :--- |
| `chips/NAME.pt.zst` | One graph, a PyTorch Geometric `Data` object compressed with Zstandard |
| `chips/NAME.names.parquet` | RTL names of registers, latches, ports and macro pins. Columns: `node`, `name`, `kind` |
| [chips/index.csv](chips/index.csv) | One row per chip block: size, split, license, source repository and commit |
| `circuitnet.tar.zst` | `circuitnet/NAME.pt` and `circuitnet/NAME.names.parquet` for each design |
| [circuitnet_index.csv](circuitnet_index.csv) | One row per CircuitNet design, including the 15 that failed and why |
| [nangate45_delay_model.json](nangate45_delay_model.json) | The simple delay model behind the estimated features |
| [load.py](load.py) | Loader |
| [licenses/](licenses) | License texts |

## Graph format

Each node is one bit of logic. Each edge is a wire from the node that drives it to a node that reads it.

| Field | Shape | Meaning |
| :--- | :--- | :--- |
| `x` | nodes × 13 | Node features, listed below |
| `node_type` | nodes | Index into `meta["node_types"]` |
| `edge_index` | 2 × edges | Driver, then reader |
| `edge_role` | edges | 0 data, 1 select (mux), 2 enable, 3 reset |
| `edge_sinks` | edges | Number of readers of the driving node |
| `word_edge_index` | 2 × pairs | Links bit *i* to bit *i*+1 of the same RTL signal, for registers, latches, ports and macro outputs. These are not wires |
| `level` | nodes | Logic depth from the nearest path start. 0 means the node starts a path |
| `start` | nodes | True for registers, latches, ports and macro pins |
| `level_order`, `level_ptr` | nodes, levels + 1 | `level_order[level_ptr[i]:level_ptr[i+1]]` are the nodes at level *i*, for processing in order |
| `meta` | | Name, family, split, source, commit, tool settings and size statistics |

**Node types**, in index order: AND, OR, XOR, NOT, MUX, NAND, NOR, XNOR, BUF, REG, LATCH, MACRO_IN, MACRO_OUT, PORT_IN, PORT_OUT.

**Node features**, in column order:

| Column | Name | Meaning |
| ---: | :--- | :--- |
| 0 | `log2_fanout` | log2(1 + number of readers) |
| 1 | `level` | Same as `level` above |
| 2 | `level_to_output` | Logic depth from this node to the farthest path end |
| 3 | `arrival_ns` | Estimated arrival time at the node's output, ns |
| 4 | `slew` | Estimated output transition time, ns |
| 5 | `area` | Area of the matching Nangate45 cell, µm². 0 for ports and macro pins |
| 6 | `arrival_at_input_ns` | Estimated arrival time at the inputs of a path end, ns |
| 7–9 | `reset_none`, `reset_async`, `reset_sync` | Reset style of a register, one-hot |
| 10 | `reset_value` | Value after reset, 0 if there is none |
| 11 | `has_enable` | 1 if the register has an enable |
| 12 | `macro_log2_bits` | log2(1 + memory size in bits), for macro pins |

Things to know when using them:

- Registers, latches and macros start new paths, so the logic between them has no cycles. The full graph does have cycles, through registers.
- Clocks and asynchronous resets have no edges. Neither does a synchronous reset that comes straight from an input port.
- Constants have no nodes or edges.

## How the graphs were made

The converter is in this repository. To convert your own RTL, see [Convert RTL to graphs](../README.md#convert-rtl-to-graphs).

1. Yosys 0.72 reads the RTL, flattens the hierarchy and simplifies the logic. It stops before mapping to library cells.
2. Each remaining single-bit operator, register, port and macro pin becomes a node.
3. Memories over 4,096 bits stay as macros where a memory library was available.
4. The estimated features come from a delay formula fitted to the Nangate45 library.

State machines are not re-encoded, so register names match the RTL.

## Data splits

Splits are by design family, so related designs never sit on both sides.

| Split | Designs |
| :--- | :--- |
| `train` | All CircuitNet designs, and the chip blocks marked `train` below |
| `test` | `ibex`. Never train or tune on it |
| `unassigned` | `aes`, `gcd`, `picorv32`, `tpu`. No split has been decided |

## Chip blocks

| Name | Family | Split | Operators | Registers | Macro pins | Deepest path | License |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `aes` | opencores-aes | unassigned | 9,615 | 562 | 0 | 14 | BSD-style |
| `ariane133` | cva6 | train | 239,913 | 20,315 | 3,190 | 280 | Solderpad 0.51 |
| `ariane136` | cva6 | train | 247,826 | 20,357 | 7,888 | 280 | Solderpad 0.51 |
| `black_parrot` | blackparrot | train | 75,557 | 26,377 | 5,012 | 520 | BSD-3-Clause |
| `bp_be_top` | blackparrot | train | 31,291 | 8,362 | 1,973 | 69 | BSD-3-Clause |
| `bp_fe_top` | blackparrot | train | 19,894 | 4,315 | 2,152 | 520 | BSD-3-Clause |
| `bp_multi_top` | blackparrot | train | 50,146 | 14,935 | 5,413 | 520 | BSD-3-Clause |
| `bp_quad` | blackparrot | train | 757,311 | 214,276 | 45,040 | 603 | BSD-3-Clause |
| `caliptra_doe_ctrl` | caliptra | train | 21,422 | 3,481 | 0 | 33 | Apache-2.0 |
| `caliptra_dv` | caliptra | train | 19,093 | 8,568 | 0 | 312 | Apache-2.0 |
| `caliptra_ecc_top` | caliptra | train | 428,584 | 47,793 | 0 | 166 | Apache-2.0 |
| `caliptra_hmac_ctrl` | caliptra | train | 64,455 | 9,725 | 0 | 166 | Apache-2.0 |
| `caliptra_hmac_drbg` | caliptra | train | 61,706 | 7,153 | 0 | 166 | Apache-2.0 |
| `caliptra_kv` | caliptra | train | 282,175 | 12,876 | 0 | 392 | Apache-2.0 |
| `caliptra_ntt_top` | caliptra | train | 73,085 | 3,972 | 0 | 110 | Apache-2.0 |
| `caliptra_pv` | caliptra | train | 94,408 | 12,559 | 0 | 424 | Apache-2.0 |
| `caliptra_sha256_ctrl` | caliptra | train | 12,627 | 2,475 | 0 | 57 | Apache-2.0 |
| `caliptra_sha512_ctrl` | caliptra | train | 28,796 | 6,116 | 0 | 74 | Apache-2.0 |
| `caliptra_sha512_masked_core` | caliptra | train | 44,953 | 5,146 | 0 | 166 | Apache-2.0 |
| `caliptra_soc_ifc_wrap` | caliptra | train | 121,847 | 25,377 | 0 | 525 | Apache-2.0 |
| `cva6` | cva6 | train | 112,051 | 8,400 | 0 | 124 | Solderpad 0.51 |
| `dynamic_node` | openpiton | train | 7,564 | 2,247 | 0 | 31 | BSD-3-Clause |
| `gcd` | gcd | unassigned | 264 | 34 | 0 | 20 | not stated in the source folder |
| `ibex` | opentitan | test | 14,986 | 1,925 | 0 | 93 | Apache-2.0 |
| `jpeg` | jpeg | train | 44,623 | 4,378 | 0 | 24 | BSD-style |
| `mempool_group` | mempool | train | 128,039 | 12,675 | 1,728 | 127 | Solderpad 0.51 and Apache-2.0 |
| `ne16_top_wrap` | pulp-nn | train | 439,160 | 19,880 | 0 | 79 | Solderpad 0.51 |
| `neureka_top_wrap` | pulp-nn | train | 1,164,367 | 42,221 | 0 | 108 | Solderpad 0.51 |
| `openpiton_dmbr` | openpiton | train | 3,975 | 420 | 0 | 63 | GPL-2.0 and BSD-3-Clause |
| `openpiton_dynamic_node_top_wrap` | openpiton | train | 7,579 | 2,247 | 0 | 31 | BSD-3-Clause |
| `openpiton_fpu` | openpiton | train | 35,527 | 6,431 | 0 | 32 | GPL-2.0 and BSD-3-Clause |
| `openpiton_l15` | openpiton | train | 33,876 | 9,720 | 970 | 61 | GPL-2.0 and BSD-3-Clause |
| `openpiton_l2` | openpiton | train | 43,925 | 9,184 | 1,274 | 127 | GPL-2.0 and BSD-3-Clause |
| `openpiton_lsu` | openpiton | train | 37,900 | 11,637 | 2,536 | 74 | GPL-2.0 and BSD-3-Clause |
| `openpiton_sparc` | openpiton | train | 176,863 | 61,080 | 4,920 | 152 | GPL-2.0 and BSD-3-Clause |
| `openpiton_sparc_exu` | openpiton | train | 61,152 | 29,385 | 0 | 77 | GPL-2.0 and BSD-3-Clause |
| `openpiton_sparc_ffu` | openpiton | train | 5,559 | 1,017 | 264 | 32 | GPL-2.0 and BSD-3-Clause |
| `openpiton_sparc_ifu` | openpiton | train | 37,338 | 7,190 | 2,120 | 152 | GPL-2.0 and BSD-3-Clause |
| `openpiton_sparc_mul_top` | openpiton | train | 14,203 | 1,086 | 0 | 34 | GPL-2.0 and BSD-3-Clause |
| `openpiton_tile` | openpiton | train | 320,279 | 95,307 | 7,164 | 152 | GPL-2.0 and BSD-3-Clause |
| `openpiton_tlu` | openpiton | train | 28,053 | 11,747 | 0 | 61 | GPL-2.0 and BSD-3-Clause |
| `picorv32` | picorv32 | unassigned | 15,921 | 2,020 | 0 | 44 | ISC |
| `redmule_wrap` | redmule | train | 330,003 | 30,923 | 0 | 108 | Solderpad 0.51 |
| `swerv` | veer | train | 111,487 | 11,275 | 0 | 145 | Apache-2.0 |
| `swerv_wrapper` | veer | train | 114,648 | 11,309 | 3,116 | 145 | Apache-2.0 |
| `tinyRocket` | rocket-boom | train | 24,571 | 3,820 | 208 | 147 | BSD-3-Clause and Apache-2.0 |
| `tpu` | tpu | unassigned | 38,452 | 3,895 | 0 | 39 | MIT |

## Known limits

- **Blocks overlap.** `openpiton_tile` contains `openpiton_sparc` and the caches, and `openpiton_sparc` contains its sub-blocks. The BlackParrot blocks overlap in the same way, `dynamic_node` and `openpiton_dynamic_node_top_wrap` are nearly the same design, and `ariane133`/`ariane136` and `swerv`/`swerv_wrapper` are close variants. Do not count them as independent samples.
- **OpenTitan cells in Caliptra.** Caliptra blocks built on OpenTitan's AES, KMAC, SHA3 and similar code were left out. Eight of the 12 blocks still contain small OpenTitan helper cells, such as flops and an LFSR. Remove them if you test on OpenTitan.
- **Some memories are estimates.** The area and delay of OpenPiton's cache macros were fitted to FakeRAM45 models, with a median area error of 19%.
- **Clock gates in SweRV** pass the clock straight through, so their enable logic is missing.
- **Some paths are very deep.** For example, `bp_fe_top` has a 512-way chain of conditions in its branch predictor. Synthesis will restructure much of this.
- **Some CircuitNet graphs are not usable as they are.** 11 have memories over 4,096 bits expanded into registers. They are marked `memory_over_limit`.
- **Many CircuitNet designs are tiny.** 944 of the 5,071 marked `ok` have at least 100 registers and 500 nodes.

Three designs were adjusted before conversion:

| Design | Change |
| :--- | :--- |
| Caliptra `soc_ifc` | Removed a redundant `inside` keyword from a complete `case` in `axi_dma_ctrl.sv`, which Yosys misread as a feedback loop. Its AXI interfaces were expanded into plain ports |
| OpenPiton core and tile | Left the L1 cache fuse-repair outputs unconnected in `sparc_ifu.v` and `lsu.v`, because the same signals are also tied to constants |
| RedMulE | Added a top-level wrapper with plain ports, in the 8×8 configuration of its own testbench |

## Licenses

Each graph is derived from a design with its own license, and that license applies to the graph. The `license`, `license_file`, `source_url` and `source_commit` columns of [chips/index.csv](chips/index.csv) give the details, and the texts are in [licenses/](licenses).

- **Most OpenPiton blocks are partly GPL-2.0**, because they include OpenSPARC T1 code. Check that this suits your use.
- `gcd` has no license stated in its source folder.
- CircuitNet 3.0 is Apache-2.0. Only its RTL was used, not its labels.

No license has been chosen for the original work in this repository.
