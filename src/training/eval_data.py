"""Read the pinned D18 evaluation snapshot. Only development labels have a loader."""

import hashlib
import json
from pathlib import Path
import stat

from configs.settings import settings

VERSION = "v1"
ROOT = settings.paths.data_eval / VERSION
PUBLIC = settings.paths.configs
MANIFEST = "split_manifest.json"
PIN = "split_manifest.sha256"
DEVELOPMENT = ("dev", "dev_adversarial")
RELEASE = ("blind_test", "release_adversarial")
SIZES = {"dev": 120, "blind_test": 120, "dev_adversarial": 30, "release_adversarial": 30}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def relative(name):
    if name not in SIZES:
        raise ValueError("Unknown split")
    return Path("release" if name in RELEASE else "development") / f"{name}.jsonl"


def pin(raw):
    return f"{digest(raw)}  {MANIFEST}\n".encode("ascii")


def checked_manifest(public=PUBLIC):
    """Validate against the version-controlled checksum even when private files are offline."""
    raw = (public / MANIFEST).read_bytes()
    if pin(raw) != (public / PIN).read_bytes():
        raise ValueError("Manifest checksum mismatch")
    manifest = json.loads(raw)
    if (
        manifest["dataset_version"] != VERSION
        or manifest["schema_version"] != 1
        or set(manifest["splits"]) != set(SIZES)
        or raw != canonical(manifest)
    ):
        raise ValueError("Unexpected manifest")
    for name, size in SIZES.items():
        entry = manifest["splits"][name]
        if (
            entry["rows"] != size
            or entry["file"] != relative(name).as_posix()
            or entry["purpose"] != ("final_only" if name in RELEASE else "development")
        ):
            raise ValueError("Invalid split metadata")
    return manifest


def _read_locked(path):
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
    ):
        raise ValueError("Snapshot file missing, linked or writable")
    return path.read_bytes()


def _manifest(root, public):
    manifest = checked_manifest(public)
    if _read_locked(root / MANIFEST) != canonical(manifest):
        raise ValueError("Private and published manifests differ")
    return manifest


def _verified_bytes(root, manifest, name):
    data = _read_locked(root / relative(name))
    entry = manifest["splits"][name]
    if (
        len(data) != entry["bytes"]
        or digest(data) != entry["sha256"]
        or data.count(b"\n") != entry["rows"]
    ):
        raise ValueError(f"Snapshot mismatch for {name}")
    return data


def verify_snapshot(root=ROOT, public=PUBLIC):
    """Verify release files as opaque bytes, without parsing their questions or answers."""
    manifest = _manifest(root, public)
    for name in SIZES:
        _verified_bytes(root, manifest, name)
    return manifest


def load_dev(name="dev"):
    """Use the same bytes for checking and parsing. Never accept a user-supplied path."""
    if name not in DEVELOPMENT:
        raise ValueError("Development access only")
    data = _verified_bytes(ROOT, _manifest(ROOT, PUBLIC), name)
    rows = [json.loads(line) for line in data.split(b"\n")[:-1]]
    if len(rows) != SIZES[name] or any(row["split"] != name for row in rows):
        raise ValueError("Unexpected development labels")
    return rows
