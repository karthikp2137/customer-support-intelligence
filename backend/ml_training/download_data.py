"""Download the public datasets at pinned revisions and record their SHA-256.

Usage (from backend/):  python -m ml_training.download_data
"""

import hashlib
import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parent / "data" / "raw"

# Pinned Hugging Face commits so the exact same bytes are fetched every time.
SOURCES = [
    {
        "name": "tickets",
        "repo": "Tobi-Bueck/customer-support-tickets",
        "revision": "ddf1c81a5475992c4fa6752bf1e8b4e31f07bbeb",
        "file": "aa_dataset-tickets-multi-lang-5-2-50-version.csv",
        "license": "CC BY-NC 4.0",
        "sha256": "f187c090e59581c2bbf3aa1377c8db4dd647464ecf2ae51bf8966e42e0ed6bc0",
    },
    {
        "name": "airline_sentiment",
        "repo": "osanseviero/twitter-airline-sentiment",
        "revision": "dec17e9391b767791e3808a655654467605a9d49",
        "file": "Tweets.csv",
        "license": "CC BY-NC-SA 4.0",
        "sha256": "ea94b23f41892b290dec3330bb8cf9cb6b8bc669eaae5f3a84c40f7b0de8f15e",
    },
]
# Expected hashes are the LFS sha256 values Hugging Face publishes for these revisions.


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, attempts: int = 5) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    # Prefer curl: on Windows, urllib can hang indefinitely on DNS after HF's CDN redirect,
    # while curl enforces stall timeouts and retries. curl.exe ships with Windows 10+.
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl:
        # -C - resumes a partial .part file, so flaky connections don't restart from zero.
        cmd = [curl, "-fL", "-C", "-", "--retry", "8", "--retry-all-errors", "--retry-delay", "5", "--connect-timeout", "20",
               "--speed-limit", "1024", "--speed-time", "45", "-sS", "-o", str(tmp), url]
        subprocess.run(cmd, check=True)
        tmp.replace(dest)
        return
    for i in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "dataset-downloader"})
            with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            tmp.replace(dest)
            return
        except OSError as exc:
            print(f"  attempt {i}/{attempts} failed: {exc}")
            if i == attempts:
                raise
            time.sleep(3 * i)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    for s in SOURCES:
        dest = RAW_DIR / s["file"]
        url = f"https://huggingface.co/datasets/{s['repo']}/resolve/{s['revision']}/{s['file']}"
        if dest.exists():
            print(f"exists  {dest.name}")
        else:
            print(f"fetch   {url}")
            download(url, dest)
        actual = sha256(dest)
        if actual != s["sha256"]:
            raise SystemExit(f"SHA-256 mismatch for {dest.name}: expected {s['sha256']}, got {actual}. "
                             "Delete the file and re-run.")
        manifest.append({**s, "url": url, "bytes": dest.stat().st_size, "verified": True})
    (RAW_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    for m in manifest:
        print(f"{m['name']:18} {m['bytes']:>10,} bytes  sha256={m['sha256'][:16]}...")


if __name__ == "__main__":
    main()
