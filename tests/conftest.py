import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


@pytest.fixture(autouse=True)
def own_data(tmp_path, monkeypatch):
    """Tests never read or write the real settings."""
    monkeypatch.setenv("PYTHON_MANAGER_DATA", str(tmp_path / "data"))


def pytest_configure(config):
    config.addinivalue_line("markers", "net: needs the internet and makes real .venvs in a temp folder")
