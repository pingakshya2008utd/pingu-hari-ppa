#!/usr/bin/env python3
"""Copy a few RTL files out of the CircuitNet 3.0 archive without downloading all 985 MB.

usage: scripts/get_circuitnet_samples.py OUTPUT_DIR [FILE.v ...]

Reads only the parts of the remote zip it needs, at a pinned dataset version.
Takes RTL only: CircuitNet's labels come from commercial tools and are not used here.
"""
import io
import pathlib
import sys
import urllib.request
import zipfile

REVISION = "5683d95097bb27bb380f135101d7da6991025557"
URL = f"https://huggingface.co/datasets/SKLP-EDA-LAB/CircuitNet3.0/resolve/{REVISION}/circuitNetv3.zip"
FOLDER = "circuitNetv3/dataset/RTL/"
SAMPLES = [
    "2457.ALU.clk.v",
    "3539.spi_slave.clk.v",
    "3969.RRArbiter.clk.v",
    "4164.fsm_traffic_light.clk.v",
    "4865.bcd_counter.clk.v",
    "5200.Booth_Multiplier.Clk.v",
    "5938.pwm.clk.v",
]


class RemoteFile(io.RawIOBase):
    """A read-only, seekable view of a URL, fetched in 1 MB blocks."""

    BLOCK = 1 << 20

    def __init__(self, url):
        self.url, self.pos, self.blocks = url, 0, {}
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-0"}), timeout=60) as r:
            self.size = int(r.headers["Content-Range"].rsplit("/", 1)[1])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        self.pos = {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence] + offset
        return self.pos

    def _block(self, i):
        if i not in self.blocks:
            end = min(self.size, (i + 1) * self.BLOCK) - 1
            req = urllib.request.Request(self.url, headers={"Range": f"bytes={i * self.BLOCK}-{end}"})
            with urllib.request.urlopen(req, timeout=60) as r:
                self.blocks[i] = r.read()
        return self.blocks[i]

    def readinto(self, buf):
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        i, start = divmod(self.pos, self.BLOCK)
        data = self._block(i)[start:start + n]
        buf[:len(data)] = data
        self.pos += len(data)
        return len(data)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BufferedReader(RemoteFile(URL))) as z:
        for name in sys.argv[2:] or SAMPLES:
            if pathlib.PurePath(name).name != name:
                sys.exit(f"expected a file name, not a path: {name}")
            (out / name).write_bytes(z.read(FOLDER + name))
            print(name)


if __name__ == "__main__":
    main()
