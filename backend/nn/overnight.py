"""The whole overnight run: score positions with Stockfish, then train.

    python -m nn.overnight --data-hours 3 --train-hours 5

Progress goes to nn_data/overnight.log. The best network so far is always
in bots/data/neural.npz, so it can be stopped at any time.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def run(log, *args: str) -> None:
    log.write(f"\n=== {time.strftime('%H:%M:%S')} python -m {' '.join(args)}\n")
    log.flush()
    subprocess.run([sys.executable, "-m", *args], cwd=BACKEND, stdout=log, stderr=subprocess.STDOUT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-hours", type=float, default=3.0)
    parser.add_argument("--max-positions", type=int, default=2_500_000)
    parser.add_argument("--train-hours", type=float, default=5.0)
    args = parser.parse_args()
    with (BACKEND / "nn_data" / "overnight.log").open("a", encoding="utf-8") as log:
        run(log, "nn.make_data", "--hours", str(args.data_hours), "--max-positions", str(args.max_positions))
        run(log, "nn.train", "--hours", str(args.train_hours))
        log.write(f"\n=== {time.strftime('%H:%M:%S')} all done\n")


if __name__ == "__main__":
    main()
