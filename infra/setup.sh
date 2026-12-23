#!/usr/bin/env bash
# Installs the pinned toolchain on a plain machine: infra/setup.sh, run on the machine as ubuntu.
# Needed only to rebuild from scratch; normal machines start from the saved image.
# Finished parts are skipped on a rerun. Versions are recorded in /opt/ppa/versions.txt.
set -uo pipefail
YOSYS=v0.72
STA=1a4c46e6e74bdc780eaee1e4debc2236f9787ade
CUDD=3.0.0
OPENROAD_TAG=2024-12-14 OPENROAD_DEB=openroad_2.0-17598-ga008522d8_amd64-ubuntu-22.04.deb
TORCH=2.15.0 CUDA=cu132 PYG=2.8.1
P=/opt/ppa; W=$HOME/build; L=$W/log; export DEBIAN_FRONTEND=noninteractive
sudo mkdir -p $P; sudo chown ubuntu:ubuntu $P; mkdir -p $W $L $P/done $P/bin
export PATH=$P/venv/bin:$P/bin:$HOME/.local/bin:$PATH
step() { local n=$1; [ -e $P/done/$n ] && { echo "SKIP $n"; return; }
  if ( set -e; "do_$n" ) > $L/$n.log 2>&1 && "ok_$n" >> $L/$n.log 2>&1; then touch $P/done/$n; echo "OK $n"; else echo "FAIL $n (see $L/$n.log)"; fi; }

do_apt() {
  sudo apt-get -o DPkg::Lock::Timeout=300 update -qq
  sudo apt-get -o DPkg::Lock::Timeout=300 install -y -qq build-essential clang bison flex libfl-dev libreadline-dev gawk tcl-dev tcl-tclreadline \
    libffi-dev git pkg-config python3-dev python3-venv libboost-all-dev zlib1g-dev libeigen3-dev swig automake autotools-dev \
    libgtest-dev libgmock-dev libspdlog-dev zstd jq unzip htop tmux openjdk-17-jdk-headless iverilog
}
ok_apt() { bison --version && swig -version; }
do_py() {
  command -v uv || curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=$P/bin INSTALLER_NO_MODIFY_PATH=1 sh
  uv venv --python 3.12 --seed --clear $P/venv
  export VIRTUAL_ENV=$P/venv
  uv pip install cmake ninja "torch==$TORCH" --extra-index-url https://download.pytorch.org/whl/$CUDA --index-strategy unsafe-best-match
  uv pip install "torch_geometric==$PYG" lightgbm optuna mlflow "dvc[s3]" pandas pyarrow numpy scipy scikit-learn matplotlib networkx pyyaml tqdm pytest ruff ipykernel jupyterlab boto3
  # torch-scatter (named in the plan) has no build for this torch; PyG's own scatter/softmax cover what we need.
  uv pip install pyg-lib -f https://data.pyg.org/whl/torch-$TORCH+$CUDA.html
  uv pip freeze > $P/requirements.lock
}
ok_py() { python - <<'E'
import torch, torch_geometric, pyg_lib, lightgbm, optuna, mlflow, dvc, pandas, pyarrow
from torch_geometric.utils import scatter, softmax
x = torch.randn(6, 4, requires_grad=True); i = torch.tensor([0, 0, 1, 1, 2, 2])
(scatter(x, i, reduce="max").sum() + (softmax(x, i) * x).sum()).backward()
assert x.grad is not None and torch.version.cuda
from torch_geometric.nn import SAGEConv, GATv2Conv
e = torch.tensor([[0, 1, 2], [1, 2, 3]]); SAGEConv(4, 8)(x, e); GATv2Conv(4, 8)(x, e)
E
}
do_fusesoc() { uv venv --python 3.12 --clear $P/fusesoc; VIRTUAL_ENV=$P/fusesoc uv pip install fusesoc==2.4.5; ln -sf $P/fusesoc/bin/fusesoc $P/bin/; }
ok_fusesoc() { fusesoc --version; }
do_yosys() {
  rm -rf $W/yosys; mkdir -p $W/yosys; cd $W/yosys
  curl -sfL https://github.com/YosysHQ/yosys/releases/download/$YOSYS/yosys.tar.gz | tar xz
  [ -e Makefile ] || [ -e CMakeLists.txt ] || cd */
  if [ -e Makefile ]; then make config-gcc; make -j12 PREFIX=$P; make install PREFIX=$P
  else cmake -B b -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=$P; cmake --build b -j12; cmake --install b; fi
}
ok_yosys() { yosys -V | grep -F "${YOSYS#v}"; }
# Yosys 0.72 includes read_slang. Its release tarball reports commit ce77108, a merge commit on top of the v0.72 tag with no other changes.
do_flow() {  # SystemVerilog -> Yosys -> OpenSTA on Nangate45
  rm -rf $W/flow; mkdir -p $W/flow; cd $W/flow
  cat > t.sv <<'V'
module t(input logic clk, input logic [3:0] a, output logic [3:0] q);
  always_ff @(posedge clk) q <= q ^ a;
endmodule
V
  curl -sfL -o t.lib https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/7c931f87e6721e37d180ea049f6812710115e21e/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib
  yosys -p 'read_slang t.sv; synth -flatten -top t; dfflibmap -liberty t.lib; abc -liberty t.lib; opt_clean; stat -liberty t.lib; write_verilog -noattr net.v'
  printf 'read_liberty t.lib\nread_verilog net.v\nlink_design t\ncreate_clock -name clk -period 1 [get_ports clk]\nreport_checks -path_delay max\nexit\n' > t.tcl
  sta -no_splash -exit t.tcl | tee sta.out
}
ok_flow() { grep -q 'DFF' $W/flow/net.v && grep -qi 'slack' $W/flow/sta.out; }
do_sta() {
  rm -rf $W/cudd $W/sta; git clone --quiet --depth 1 --branch $CUDD https://github.com/The-OpenROAD-Project/cudd $W/cudd
  cd $W/cudd; autoreconf -fi; ./configure --prefix=$W/cudd-install; make -j4; make install
  git clone --quiet https://github.com/parallaxsw/OpenSTA $W/sta; cd $W/sta; git checkout --quiet $STA
  cmake -B b -DCMAKE_BUILD_TYPE=Release -DCUDD_DIR=$W/cudd-install -DCMAKE_INSTALL_PREFIX=$P; cmake --build b -j8; cmake --install b
}
ok_sta() { sta -version </dev/null; }
do_openroad() { cd $W; curl -sfLO https://github.com/Precision-Innovations/OpenROAD/releases/download/$OPENROAD_TAG/$OPENROAD_DEB; sudo apt-get -o DPkg::Lock::Timeout=300 install -y -qq ./$OPENROAD_DEB; }
ok_openroad() { openroad -version </dev/null; }

cat > $P/env.sh <<'E'
case ":$PATH:" in *:/opt/ppa/venv/bin:*) ;; *) export PATH=/opt/ppa/venv/bin:/opt/ppa/bin:$PATH VIRTUAL_ENV=/opt/ppa/venv ;; esac
E
step apt
step py & step openroad & wait
step fusesoc & step yosys & step sta & wait
step flow
{ yosys -V; echo "OpenSTA $(sta -version </dev/null) $STA"; echo "OpenROAD $(openroad -version </dev/null 2>&1 | head -1)"; fusesoc --version | sed 's/^/fusesoc /'
  python -c "import torch,torch_geometric as g;print('torch',torch.__version__,'pyg',g.__version__)" 2>/dev/null; } > $P/versions.txt 2>&1
cat $P/versions.txt; echo "SETUP DONE: $(ls $P/done | wc -l) of 7"
