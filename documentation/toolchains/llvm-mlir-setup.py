#!/usr/bin/env python3
"""!
Generates llvm-mlir-setup.png, the illustration of llvm.dox. Requires graphviz (dot).
Run: python3 llvm-mlir-setup.py
"""
import subprocess, os

DOT = r"""
digraph G {
  rankdir=TB; fontname="Helvetica"; nodesep=0.4; ranksep=0.45;
  node [fontname="Helvetica", fontsize=12, shape=box, style="rounded,filled", fillcolor="#f2f2f2", color="#555555"];
  edge [fontname="Helvetica", fontsize=10, color="#555555"];

  need  [label="Do you use MLIR kernels\n(e.g. DSLHyPE with xDSL)?", shape=diamond, style="filled", fillcolor="#dbe9f8"];
  none  [label="Nothing to do on this page\nbeyond the compiler flags", fillcolor="#e3f2d9"];
  check [label="which xdsl-opt mlir-opt\nmlir-translate llc\nfind all four tools,\nfrom one LLVM version?", shape=diamond, style="filled", fillcolor="#dbe9f8"];
  done  [label="Ready", fillcolor="#e3f2d9"];
  distro [label="Distribution ships MLIR?\n(e.g. Ubuntu 24.04: mlir-20-tools)", shape=diamond, style="filled", fillcolor="#dbe9f8"];
  apt   [label="Install the packages,\nput /usr/lib/llvm-XX/bin first in PATH", fillcolor="#fde5cc"];
  build [label="Build LLVM with mlir\n(plus offload for GPUs)", fillcolor="#fde5cc"];
  mix   [label="Your own compiler (icpx, nvc++, ...)\ncannot do MLIR? Use the new LLVM\nfor MLIR to LLVM-IR only", fillcolor="#f2f2f2"];

  need -> none [label="no"];
  need -> check [label="yes"];
  check -> done [label="yes"];
  check -> distro [label="no"];
  distro -> apt [label="yes"];
  distro -> build [label="no"];
  apt -> done; build -> done;
  build -> mix [style=dashed];
}
"""
here = os.path.dirname(os.path.abspath(__file__))
subprocess.run(["dot", "-Tpng", "-Gdpi=110", "-o", os.path.join(here, "llvm-mlir-setup.png")],
               input=DOT.encode(), check=True)
