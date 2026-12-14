"""Record SHA-256 checksums of freshly trained artifacts, so the API will agree to load them.

Usage (from backend/, after train + calibrate):  python -m ml_training.write_checksums

The API loads models only when every required artifact matches artifacts/SHA256SUMS (app/ml/artifacts.py).
Run this once after training; any later change to the files makes the API refuse them until you re-run it.
"""

import sys
from pathlib import Path

from app.ml.artifacts import CHECKSUM_FILE, REQUIRED_FILES, sha256_file

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"


def main() -> int:
    missing = [f for f in REQUIRED_FILES if not (ARTIFACTS_DIR / f).is_file()]
    if missing:
        print(f"Missing artifacts: {', '.join(missing)}. Run ml_training.train and ml_training.calibrate first.",
              file=sys.stderr)
        return 1
    lines = [f"{sha256_file(ARTIFACTS_DIR / f)} *{f}" for f in REQUIRED_FILES]
    (ARTIFACTS_DIR / CHECKSUM_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {ARTIFACTS_DIR / CHECKSUM_FILE} for {len(lines)} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
