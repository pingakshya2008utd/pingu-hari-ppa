#!/usr/bin/env bash
# Fetch the RTL sources in designs/sources.tsv plus CircuitNet 3.0.
# Archives go to /data/raw (saved to S3); checkouts stay in /scratch (rebuilt from the archives).
# Each archive's exact commit, checksum and split is recorded in /data/raw/lock/NAME.json.
# A source with a recorded commit in designs/lock is fetched at exactly that commit; a new one is fetched at its latest.
# usage: scripts/fetch_sources.sh [NAME...]   (default: everything)
# Rerunning skips finished sources. Repository code is never executed.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); RAW=/data/raw; SRC=/scratch/src
mkdir -p "$RAW/lock" "$SRC" /scratch/log
export GIT_TERMINAL_PROMPT=0 GIT_LFS_SKIP_SMUDGE=1 RAW SRC ROOT

fetch() {
  IFS=$'\t' read -r name family split url branch sparse <<<"$1"
  [ -s "$RAW/lock/$name.json" ] && [ -s "$RAW/$name.tar.zst" ] && { echo "SKIP $name"; return; }
  local d="$SRC/$name" p sub skipped="" failed="" ref=HEAD filter=()
  rm -rf "$d"
  [ "$branch" = - ] || ref=$branch
  [ -s "$ROOT/designs/lock/$name.json" ] && ref=$(jq -r .commit "$ROOT/designs/lock/$name.json")
  git init --quiet "$d" && git -C "$d" remote add origin "$url" || { echo "FAIL $name init"; return 1; }
  if [ "$sparse" != - ]; then
    filter=(--filter=blob:none); git -C "$d" sparse-checkout set $sparse || { echo "FAIL $name sparse"; return 1; }
  fi
  timeout 1200 git -C "$d" fetch --quiet --depth 1 ${filter[@]+"${filter[@]}"} origin "$ref" && timeout 1200 git -C "$d" checkout --quiet FETCH_HEAD || { echo "FAIL $name fetch $ref"; return 1; }
  if [ "$sparse" != - ]; then :
  elif [ -f "$d/.gitmodules" ]; then
    # RTL dependencies only: toolchains, simulators and software are not needed.
    while read -r _ sub; do
      if grep -qiE 'toolchain|llvm|gcc|gnu|halide|linux|verif|riscv-(tests|isa-sim|dv)|spike|verilator|dromajo|nemu|picolibc|software|dramsys|ramulator|docs?/' <<<"$sub"; then skipped+="$sub "; continue; fi
      timeout 900 git -C "$d" submodule --quiet update --init --recursive --depth 1 -- "$sub" || failed+="$sub "
    done < <(git -C "$d" config -f .gitmodules --get-regexp '\.path$')
  fi
  local commit; commit=$(git -C "$d" rev-parse HEAD)
  git -C "$d" submodule status --recursive > "$RAW/lock/$name.submodules" 2>/dev/null
  tar -C "$SRC" --exclude=.git -cf - "$name" | zstd -q -T4 -6 -f -o "$RAW/$name.tar.zst.part" && mv "$RAW/$name.tar.zst.part" "$RAW/$name.tar.zst" || { echo "FAIL $name archive"; return 1; }
  jq -n --arg name "$name" --arg family "$family" --arg split "$split" --arg url "$url" --arg commit "$commit" \
     --arg sparse "$sparse" --arg skipped "$skipped" --arg failed "$failed" --arg sha256 "$(sha256sum < "$RAW/$name.tar.zst" | cut -d' ' -f1)" \
     --arg license "$(cd "$d" && ls -d LICENSE* LICENCE* COPYING* License* 2>/dev/null | tr '\n' ' ')" \
     --argjson rtl "$(find "$d" -type f \( -name '*.v' -o -name '*.sv' -o -name '*.vh' -o -name '*.svh' -o -name '*.scala' \) | wc -l)" \
     '$ARGS.named' > "$RAW/lock/$name.json"
  echo "OK $name ${commit:0:10} $(du -h "$RAW/$name.tar.zst" | cut -f1) failed_submodules=[${failed}]"
}
export -f fetch

circuitnet() {
  local rev=5683d95097bb27bb380f135101d7da6991025557 sha=feb9a5f6badb8d9d1f17583582bdb2afa407e2641c0500844e8d3e0747f80872 z="$RAW/circuitNetv3.zip"
  [ -s "$z" ] || curl -sfL --retry 5 -C - -o "$z.part" "https://huggingface.co/datasets/SKLP-EDA-LAB/CircuitNet3.0/resolve/$rev/circuitNetv3.zip" && { [ -s "$z" ] || mv "$z.part" "$z"; } || { echo "FAIL circuitnet download"; return 1; }
  echo "$sha  $z" | sha256sum -c --quiet || { echo "FAIL circuitnet checksum"; return 1; }
  jq -n --arg name circuitnet3 --arg family circuitnet --arg split train --arg url https://huggingface.co/datasets/SKLP-EDA-LAB/CircuitNet3.0 --arg commit $rev --arg sha256 $sha --arg license Apache-2.0 --arg use "RTL only; never use its labels" '$ARGS.named' > "$RAW/lock/circuitnet3.json"
  echo "OK circuitnet3 $(du -h "$z" | cut -f1)"
}
[ $# -gt 0 ] || circuitnet &
grep -v '^#' "$ROOT/designs/sources.tsv" | awk -F'\t' -v names="$*" 'BEGIN{n=split(names,a," ");for(i in a)w[a[i]]} !n||($1 in w)' | tr '\n' '\0' | xargs -0 -P 6 -I{} bash -c 'fetch "$1"' _ {}
wait
echo "FINISHED $(ls "$RAW"/lock/*.json | wc -l) sources, $(du -sh "$RAW" | cut -f1)"
