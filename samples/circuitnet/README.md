# CircuitNet 3.0 samples

Seven small RTL designs, copied unchanged from [CircuitNet 3.0](https://huggingface.co/datasets/SKLP-EDA-LAB/CircuitNet3.0), to show the kind of input this project uses. They are far below the 2,000-cell minimum for training, so use them for demos and quick tests only.

| File | Design | Registers | Other cells |
| :--- | :--- | ---: | ---: |
| `3969.RRArbiter.clk.v` | Two-input round-robin arbiter | 1 | 40 |
| `4865.bcd_counter.clk.v` | Decimal counter | 10 | 32 |
| `4164.fsm_traffic_light.clk.v` | Traffic light state machine | 12 | 75 |
| `3539.spi_slave.clk.v` | SPI slave | 25 | 36 |
| `5938.pwm.clk.v` | Pulse-width modulator | 33 | 479 |
| `2457.ALU.clk.v` | 32-bit registered ALU | 33 | 789 |
| `5200.Booth_Multiplier.Clk.v` | 16-bit sequential Booth multiplier | 87 | 229 |

Counts are generic cells from the Yosys `synth -flatten` command, before mapping to a library. They are not training labels, and the designs have not been checked for correct function.

File names are `ID.TOP_MODULE.CLOCK.v`. To synthesize one:

```sh
yosys -p "read_verilog -sv samples/circuitnet/2457.ALU.clk.v; synth -flatten -top ALU; stat"
```

To fetch these again, or others by file name:

```sh
scripts/get_circuitnet_samples.py samples/circuitnet
```

## License

CircuitNet 3.0 is published under Apache 2.0; see [LICENSE](LICENSE). Its authors collected the RTL from open-source projects. The files here carry no author or license notice of their own.
