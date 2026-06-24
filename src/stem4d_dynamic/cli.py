"""Console entry points for the stem4d-dynamic package."""

import argparse
import sys

from PyQt6.QtWidgets import QApplication

from .gui import sparse_sampling_gui
from .model import DynamicAcquisition


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch the live 4D-STEM tracker GUI.")
    parser.add_argument(
        "--mode",
        default="synth",
        choices=["synth", "experiments"],
        help="Acquisition mode for the initialized model.",
    )
    parser.add_argument("--fov", type=int, default=128, help="Square field-of-view size in pixels.")
    args = parser.parse_args()

    app = QApplication(sys.argv)

    sparse = DynamicAcquisition()
    sparse.experiment_type = args.mode
    sparse.FOV = [args.fov, args.fov]
    sparse.begin_experiment()

    gui = sparse_sampling_gui(sparse)
    gui.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
