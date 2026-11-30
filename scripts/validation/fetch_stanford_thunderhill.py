#!/usr/bin/env python3
"""Download Stanford Thunderhill files to a git-ignored directory OUTSIDE tracked code.

Prints the licence first and refuses to run without --accept-cc-by-sa. It does not know the file URLs:
copy them from https://purl.stanford.edu/hh613qz0317 and pass each with --file-url. The first download
of each file records its SHA-256 in a local manifest (trust on first use). A later run that finds a
different hash stops, so a changed file is never used silently.
"""
import argparse
import hashlib
import json
import pathlib
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from labels import SCOPE_LABEL, SHARE_ALIKE_NOTE, SOURCE_LABEL  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_DIR = REPO / "data" / "validation" / "stanford_thunderhill"


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file-url", action="append", default=[], help="a file URL copied from the dataset page; repeatable")
    ap.add_argument("--dest", type=pathlib.Path, default=DEFAULT_DIR)
    ap.add_argument("--accept-cc-by-sa", action="store_true", help="confirm you have read the licence note above")
    args = ap.parse_args()

    print(SCOPE_LABEL)
    print(SOURCE_LABEL)
    print(SHARE_ALIKE_NOTE)
    if not args.accept_cc_by_sa:
        print("Refusing to download: pass --accept-cc-by-sa after reading the note above.", file=sys.stderr)
        return 2
    if not args.file_url:
        print("No --file-url given. Nothing to do.", file=sys.stderr)
        return 2
    dest = args.dest.resolve()
    if REPO in dest.parents and (REPO / "data" / "validation") not in [dest, *dest.parents]:
        print(f"Refusing: {dest} is inside the repository outside the git-ignored data/validation directory.", file=sys.stderr)
        return 2
    dest.mkdir(parents=True, exist_ok=True)
    manifest_path = dest / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for url in args.file_url:
        if urllib.parse.urlparse(url).scheme != "https":
            print(f"Refusing non-https URL: {url}", file=sys.stderr)
            return 2
        name = pathlib.PurePosixPath(urllib.parse.urlparse(url).path).name
        if not name:
            print(f"Cannot derive a file name from {url}", file=sys.stderr)
            return 2
        target = dest / name
        tmp = target.with_suffix(target.suffix + ".part")
        urllib.request.urlretrieve(url, tmp)  # noqa: S310 (https enforced above)
        digest = sha256_file(tmp)
        known = manifest.get(name)
        if known and known["sha256"] != digest:
            tmp.unlink()
            print(f"STOP: {name} hash changed since the first download ({known['sha256']} -> {digest}).", file=sys.stderr)
            return 3
        tmp.replace(target)
        manifest[name] = {"url": url, "sha256": digest, "bytes": target.stat().st_size, "first_seen_hash": known is None}
        print(f"{name}: {digest} ({target.stat().st_size} bytes){' [first download, hash recorded]' if known is None else ' [matches manifest]'}")
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
