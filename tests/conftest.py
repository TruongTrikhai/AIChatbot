"""Isolate pytest files when multiple Windows accounts share the same TEMP and checkout."""

from hashlib import sha256
import os

import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    # USERNAME may be inherited from the host even if the process runs as another user.
    user = sha256(os.getlogin().encode()).hexdigest()[:12] if os.name == "nt" else str(os.getuid())
    os.environ["RAG_PYTEST_USER"] = user
    if os.name == "nt" and "PYTEST_DEBUG_TEMPROOT" not in os.environ:
        root = config.rootpath / "outputs" / f"pytest-{user}"
        root.mkdir(parents=True, exist_ok=True)
        os.environ["PYTEST_DEBUG_TEMPROOT"] = str(root)
