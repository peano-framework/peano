"""

Plot profiles of the lapse and the conformal factor along the x-axis for all
snapshots of a single black hole run

The script reads the snapshots of single-black-hole.py with the point probe of
probe-single-black-hole.py and writes one PNG. The pictures of README.dox stem
from the commands given there, followed by

    python3 plot-profiles-single-black-hole.py --directory fv-profiles

"""

import argparse
import importlib
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import tarch.plotter.api.output

probe_single_black_hole = importlib.import_module("probe-single-black-hole")


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="Profiles along the x-axis of all snapshots of a single black hole run",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--directory", default=".", help="Output directory of single-black-hole.py.")
    parser.add_argument("--file", default="solution-CCZ4.peano-patch-file", help="Meta file of the snapshots.")
    parser.add_argument("--radius", type=float, default=9.0, help="Plot the interval [-radius,radius].")
    parser.add_argument("--volume-size", type=float, default=1.0 / 3.0, help="Actual volume size of the run.")
    parser.add_argument("--output", default="profiles-finite-volumes.png", help="Name of the picture.")
    return parser.parse_args()


def main():
    arguments = parse_arguments()
    file_name = os.path.join(arguments.directory, arguments.file)

    metadata = tarch.plotter.api.output.PointProbe(
        file_name=file_name, point=[0.0, 0.0, 0.0], output_file=os.devnull, start=0, end=sys.maxsize
    )
    metadata.read_metadata()

    # One sample per volume. The line is shifted by half a volume in y and z,
    # as the puncture sits on a volume face.
    half = arguments.volume_size / 2.0
    line = argparse.Namespace(
        start=[-arguments.radius + half, half, half],
        end=[arguments.radius - half, half, half],
        samples=round(2.0 * arguments.radius / arguments.volume_size),
    )

    figure, axes = plt.subplots(1, 2, figsize=(10, 4))
    for snapshot, description in enumerate(metadata.snapshots):
        line.snapshot = snapshot
        header, rows = probe_single_black_hole.probe_line(line, file_name)
        x = [row[0] for row in rows]
        for axis, unknown in zip(axes, ["lapse", "phi"]):
            column = header.index(unknown)
            axis.plot(
                x,
                [float(row[column]) for row in rows],
                label=f"t={float(description.timestamp):.1f}",
                linewidth=1,
            )
    for axis, unknown in zip(axes, ["lapse", "phi"]):
        axis.set_xlabel("x")
        axis.set_ylabel(unknown)
    axes[0].legend()
    figure.tight_layout()
    figure.savefig(arguments.output, dpi=120)
    print(f"Wrote {arguments.output}")


if __name__ == "__main__":
    main()
