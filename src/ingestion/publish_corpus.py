"""Publish the exact v1 artifact to an empty private dataset owned by the logged-in user."""

from pathlib import Path
import json

import requests
from requests.adapters import HTTPAdapter

from src.ingestion.corpus import CORPUS, CHECKSUM, checked, freeze

DIGEST = "354c2160abf0d3d9d5f687b7e1c42b1b006adb137f5673baf3094d52fefeb3c1"
DESTINATION = "vn-labor-corpus-v1"


def verify_repo(info, repo, names):
    if info.id != repo or info.private is not True or not info.sha:
        raise ValueError("Expected a private dataset owned by the current account")
    files = {file.rfilename for file in info.siblings} - {".gitattributes"}
    if files and files != names:
        raise ValueError("Unexpected dataset contents")
    return files


def download(repo, revision, name):
    # GET the pinned bytes directly. Some storage redirects reject Hub metadata HEAD requests.
    from huggingface_hub import get_token

    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=3))
        response = session.get(
            f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{name}",
            headers={"Authorization": "Bearer " + get_token()},
            timeout=60,
        )
        response.raise_for_status()
        return response.content


def publish(api, operation):
    data = checked(CORPUS, DIGEST)
    sidecar = f"{DIGEST}  {CORPUS.name}\n".encode()
    if CHECKSUM.read_bytes() != sidecar:
        raise ValueError("Invalid sidecar")
    artifacts = {CORPUS.name: data, CHECKSUM.name: sidecar}
    repo = f"{api.whoami()['name']}/{DESTINATION}"
    info = api.dataset_info(repo)
    revision = info.sha
    if not verify_repo(info, repo, set(artifacts)):
        commit = api.create_commit(
            repo_id=repo,
            repo_type="dataset",
            parent_commit=revision,
            commit_message="Freeze Vietnamese labor corpus v1 and SHA-256",
            operations=[
                operation(path_in_repo=name, path_or_fileobj=raw) for name, raw in artifacts.items()
            ],
        )
        revision = commit.oid
    current = api.dataset_info(repo)
    if not verify_repo(current, repo, set(artifacts)) or current.sha != revision:
        raise ValueError("Unexpected remote revision")
    for name, raw in artifacts.items():
        if download(repo, revision, name) != raw:
            raise ValueError("Remote verification failed")
    receipt = dict(repo=repo, private=True, revision=revision, sha256=DIGEST, bytes=len(data))
    freeze(Path("outputs/day10/receipt.json"), (json.dumps(receipt) + "\n").encode())
    return receipt


if __name__ == "__main__":
    from huggingface_hub import HfApi, CommitOperationAdd

    print(publish(HfApi(endpoint="https://huggingface.co"), CommitOperationAdd))
