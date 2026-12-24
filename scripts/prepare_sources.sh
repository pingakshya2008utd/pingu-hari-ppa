#!/usr/bin/env bash
# Generate the files that some sources need before Yosys can read them. Run after fetch_sources.sh.
#   PULP accelerators: Bender fetches the dependencies, at the versions in designs/lock/NAME.Bender.lock when present.
#   OpenPiton: its PyHP preprocessor turns each X.v.pyv into X.tmp.v. This runs Python code from that repository.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); SRC=${1:-/scratch/src}; TOOLS=/scratch/bender; LISTS=$SRC/lists
mkdir -p "$TOOLS" "$LISTS"
B=$(find "$TOOLS" -name bender -type f | head -1)
if [ -z "$B" ]; then
  f=bender-x86_64-unknown-linux-gnu.tar.xz
  curl -sfL -o "$TOOLS/$f" "https://github.com/pulp-platform/bender/releases/download/v0.32.1/$f"
  echo "59a36723b056a06b266dc68d4ceedcd0aa17a1c096e8c2ea512af264ff6a13f6  $TOOLS/$f" | sha256sum -c --quiet
  tar -C "$TOOLS" -xf "$TOOLS/$f"; B=$(find "$TOOLS" -name bender -type f | head -1)
fi
cp -r "$ROOT/designs/wrappers" "$SRC/"
# NE16 needs hwpe-stream 1.6.4: later 1.x releases dropped a port that its memory interface connects.
printf 'overrides:\n  hwpe-stream: { git: "https://github.com/pulp-platform/hwpe-stream.git", version: "=1.6.4" }\n' > "$SRC/ne16/Bender.local"
for d in ne16 neureka redmule; do
  lock=$ROOT/designs/lock/$d.Bender.lock
  if [ -s "$lock" ]; then cp "$lock" "$SRC/$d/Bender.lock"; else (cd "$SRC/$d" && [ -s Bender.lock ] || "$B" update); cp "$SRC/$d/Bender.lock" "$lock"; fi
  (cd "$SRC/$d" && "$B" checkout >/dev/null 2>&1 && "$B" script flist-plus -t synthesis -t synth > "$LISTS/$d.f")
  echo "OK $d $(grep -c '^/' "$LISTS/$d.f") files"
done
# Two source patches. Neither changes the logic; each must match exactly the expected number of lines, or be applied already.
patch() {  # FILE PATTERN REPLACEMENT DONE_PATTERN COUNT
  if [ "$(grep -cE "$2" "$1")" = "$5" ]; then sed -i -E "s/$2/$3/" "$1"; fi
  [ "$(grep -cE "$4" "$1")" = "$5" ] || { echo "FAIL patch $1"; exit 1; }
}
# Caliptra: this case lists all 8 values, but slang does not see "case inside" as complete and adds a false feedback loop.
patch "$SRC/caliptra/src/axi/rtl/axi_dma_ctrl.sv" 'case \(\{rd_wait_to_ack_avail,recovery_data_avail,rd_req_hshake\}\) inside' \
  'case ({rd_wait_to_ack_avail,recovery_data_avail,rd_req_hshake})' 'case \(\{rd_wait_to_ack_avail,recovery_data_avail,rd_req_hshake\}\)$' 1
# OpenPiton: the core ties the L1 fuse-repair signals to constants and also connects the cache outputs to them. Keep the constants.
patch "$SRC/openpiton/piton/design/chip/tile/sparc/ifu/rtl/sparc_ifu.v" '\.(icd_fuse_repair_(value|en)) *\(icd_fuse_repair_[a-z]+\[[0-9]:0\]\)' '.\1 ()' '\.icd_fuse_repair_(value|en) \(\)' 2
patch "$SRC/openpiton/piton/design/chip/tile/sparc/lsu/rtl/lsu.v" '^( *)\.(dcd_fuse_repair_(value|en)) *\(dcd_fuse_repair_[a-z]+\[[0-9]:0\]\)' '\1.\2 ()' '\.dcd_fuse_repair_(value|en) \(\)' 2
cd "$SRC/openpiton/piton"
# One tile with the OpenSPARC T1 core and the default cache sizes.
export PITON_X_TILES=1 PITON_Y_TILES=1 PITON_NUM_TILES=1 PITON_OST1=1 DV_ROOT=$PWD PYTHONWARNINGS=ignore
export PROTOSYN_RUNTIME_DESIGN_PATH=$PWD/design/xilinx PROTOSYN_RUNTIME_BOARD=""
n=0; bad=0
while read -r f; do
  out=${f%.pyv}; out=${out%.*}.tmp.${out##*.}
  if python3 tools/bin/pyhp.py "$f" > "$out" 2> "$out.err" && [ -s "$out" ] && ! [ -s "$out.err" ]; then rm -f "$out.err"; n=$((n+1)); else bad=$((bad+1)); echo "  problem: $f: $(tail -1 "$out.err")"; fi
done < <(find design/chip design/common design/include -name '*.pyv')
echo "OK openpiton $n files generated, $bad with problems"
