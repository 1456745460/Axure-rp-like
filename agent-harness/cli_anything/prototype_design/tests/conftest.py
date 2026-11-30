import os

import pytest

from cli_anything.prototype_design.core.session import reset_session


@pytest.fixture(autouse=True)
def isolated_session(tmp_path, monkeypatch):
    monkeypatch.setenv("CLI_ANYTHING_SESSION_DIR", str(tmp_path / "sessions"))
    reset_session()
    yield
    reset_session()
