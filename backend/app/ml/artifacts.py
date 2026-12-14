"""Decide, at startup, whether the trained model artifacts may be loaded.

The public release ships WITHOUT the trained model binaries, so "no models" is a normal, supported state:
the API runs ticket management as usual and reports ML recommendations as unavailable. Nothing is ever
predicted without verified models.

States
  not_supplied  no model binaries present; ML disabled (expected for the public release)
  invalid       model binaries present but incomplete, unlisted in SHA256SUMS, or not matching it; NOT loaded
  verified      every required file present and matching SHA256SUMS; safe to load
  loaded        verified and successfully loaded (set by the app after loading)
  load_failed   verified but the loader rejected them (e.g. thresholds from another model version)

Verification is strict for anything supplied: a model is used only if every required file matches its
SHA256SUMS entry. After training your own models, regenerate SHA256SUMS with
`python -m ml_training.write_checksums`.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

MODEL_FILES = ("category.joblib", "priority.joblib", "sentiment.joblib")
SUPPORT_FILES = ("metadata.json", "thresholds.json", "metrics.json")
REQUIRED_FILES = MODEL_FILES + SUPPORT_FILES
CHECKSUM_FILE = "SHA256SUMS"


@dataclass(frozen=True)
class ArtifactStatus:
    state: str
    detail: str

    @property
    def usable(self) -> bool:
        return self.state == "verified"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_checksums(path: Path) -> dict[str, str]:
    """Parse `sha256sum` output (`<hex> *<name>` or `<hex>  <name>`); names are plain file names."""
    sums: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, name = line.split(maxsplit=1)
        sums[Path(name.strip().lstrip("*")).name] = digest.lower()
    return sums


def verify_artifacts(directory: str | Path) -> ArtifactStatus:
    d = Path(directory)
    present = [f for f in MODEL_FILES if (d / f).is_file()]
    if not present:
        return ArtifactStatus(
            "not_supplied",
            "No trained model files are installed, so ML recommendations are unavailable. Ticket management "
            "works normally. To enable recommendations, train the models yourself (see README).",
        )

    missing = [f for f in REQUIRED_FILES if not (d / f).is_file()]
    if missing:
        return ArtifactStatus("invalid", f"Incomplete model artifacts (missing {', '.join(missing)}); models not loaded.")

    sums_path = d / CHECKSUM_FILE
    if not sums_path.is_file():
        return ArtifactStatus(
            "invalid",
            f"{CHECKSUM_FILE} is missing; refusing to load unverified model files. "
            "If you trained them yourself, run `python -m ml_training.write_checksums`.",
        )
    sums = read_checksums(sums_path)
    unlisted = [f for f in REQUIRED_FILES if f not in sums]
    if unlisted:
        return ArtifactStatus("invalid", f"{CHECKSUM_FILE} does not list {', '.join(unlisted)}; models not loaded.")
    mismatched = [f for f in REQUIRED_FILES if sha256_file(d / f) != sums[f]]
    if mismatched:
        return ArtifactStatus(
            "invalid",
            f"Checksum mismatch for {', '.join(mismatched)}; models not loaded. If you trained these models "
            "yourself, regenerate the checksums with `python -m ml_training.write_checksums`.",
        )
    return ArtifactStatus("verified", "All model artifacts match SHA256SUMS.")
