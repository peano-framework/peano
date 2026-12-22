#!/usr/bin/env python3
"""!
Generates xDSL-workflow.png, the illustration of xDSL.dox. Requires graphviz (dot).
Run: python3 xDSL-workflow.py
"""
import subprocess, os

DOT = r"""
digraph G {
  rankdir=LR; fontname="Helvetica"; nodesep=0.5; ranksep=0.5;
  node [fontname="Helvetica", fontsize=12, shape=box, style="rounded,filled", fillcolor="#f2f2f2", color="#555555"];
  edge [fontname="Helvetica", fontsize=10, color="#555555"];

  api   [label="Peano Python API\n(incl. extensions)", fillcolor="#dbe9f8"];

  subgraph cluster_default {
    label="Default workflow"; fontname="Helvetica-Bold"; style="rounded,dashed"; color="#888888";
    cpp   [label="C++ code"];
    clang [label="Clang"];
  }
  subgraph cluster_xdsl {
    label="Workflow with xDSL"; fontname="Helvetica-Bold"; style="rounded,dashed"; color="#c0732b";
    xdsl  [label="xDSL", fillcolor="#fde5cc"];
    mlir_ir [label="MLIR IR\n(dialects)", fillcolor="#fde5cc"];
    mlir  [label="MLIR", fillcolor="#fde5cc"];
  }

  llvmir [label="LLVM-IR", fillcolor="#e3f2d9"];
  llvm   [label="LLVM\n(or compiler of your choice)"];
  exe    [label="Executable", fillcolor="#dbe9f8"];

  api -> cpp; cpp -> clang; clang -> llvmir [label="generates"];
  api -> xdsl; xdsl -> mlir_ir; mlir_ir -> mlir; mlir -> llvmir [label="lowering"];
  llvmir -> llvm; llvm -> exe;
}
"""
here = os.path.dirname(os.path.abspath(__file__))
subprocess.run(["dot", "-Tpng", "-Gdpi=130", "-o", os.path.join(here, "xDSL-workflow.png")],
               input=DOT.encode(), check=True)
