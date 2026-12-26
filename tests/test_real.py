"""Real pip and real .venvs, but only inside a temp folder."""
import os
import sys

import pytest

from python_manager.core import backups, files, packages, projects, releases, versions
from python_manager.core.releases import Release
from python_manager.core.shell import AppError, Ctx

pytestmark = pytest.mark.net
BASE = sys._base_executable


def names(p):
    return {k.key for k in projects.load(p).packages}


def test_whole_life_of_a_project(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "recycle", lambda p: __import__("shutil").rmtree(p))
    p = tmp_path / "my shop"
    p.mkdir()
    (p / "requirements.txt").write_text("idna==3.7\n")
    (p / "json.py").write_text("raise SystemExit('a project file was imported by pip')")
    said = []
    ctx = Ctx(lambda t, *_: said.append(t))
    projects.create(ctx, str(p), BASE)
    assert "idna" in names(str(p))
    pr = projects.load(str(p))
    assert pr.status == "ok" and pr.size > 1_000_000
    packages.install(ctx, pr.exe, ["six==1.16.0"])
    assert packages.outdated(ctx, pr.exe).get("six")
    with pytest.raises(AppError, match="spelling"):
        packages.install(ctx, pr.exe, ["six==99.99"])
    packages.uninstall(ctx, pr.exe, ["idna"])
    assert "idna" not in names(str(p)) and "six" in names(str(p))
    projects.rebuild(ctx, projects.load(str(p)), BASE)
    assert "six" in names(str(p)) and sorted(os.listdir(p)) == [".venv", "json.py", "requirements.txt"]
    backups.make(ctx, projects.load(str(p)), str(tmp_path / "b"))
    new = backups.restore(ctx, backups.listing(str(tmp_path / "b"))[0], BASE)
    assert "six" in names(new)
    projects.delete_venv(ctx, projects.load(str(p)))
    assert projects.load(str(p)).status == "none" and (p / "json.py").exists()
    assert "Installing" in said


def test_release_list():
    got = releases.fetch()
    shorts = {r.short for r in got}
    assert {"3.15", "3.14", "3.12", "3.10"} <= shorts and len(got) > 30
    assert releases.search("3.15", got)[0].short == "3.15"


def test_exe_installer_download_and_signature(tmp_path):
    """Downloads a real installer and checks its signature. It is not run."""
    path = versions.download_installer(Ctx(), Release("3.12.10", "3.12.10-64", False), str(tmp_path))
    versions.check_signature(Ctx(), path)
    with open(path, "r+b") as f:
        f.seek(200000)
        f.write(b"tampered")
    with pytest.raises(AppError, match="signature"):
        versions.check_signature(Ctx(), path)


def test_missing_installer_is_explained(tmp_path):
    with pytest.raises(AppError, match="no .exe installer"):
        versions.download_installer(Ctx(), Release("3.12.99", "x", False), str(tmp_path))
