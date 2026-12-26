"""Fast checks of the rules that keep the user's files and other Pythons safe."""
import json
import os
import zipfile

import pytest

from python_manager.core import backups, files, health, packages, projects, releases, versions
from python_manager.core.releases import Release
from python_manager.core.shell import AppError, Cancelled, Ctx, explain, run
from python_manager.core.store import Store

ALL = [Release(v, v + "-64", "a" in v) for v in
       ("3.16.0a3", "3.15.3", "3.15.1", "3.15.0", "3.14.11", "3.13.17", "3.12.10", "3.11.9", "3.10.11", "3.9.13")]


@pytest.mark.parametrize("query,first,count", [
    ("3.15", "3.15.3", 3), ("python 3.15", "3.15.3", 3), ("3.15 only", "3.15.3", 3), ("315", "3.15.3", 3),
    ("3,15", "3.15.3", 3), ("3.15.", "3.15.3", 3), ("3.15.0", "3.15.0", 1), ("Py3.12", "3.12.10", 1),
    ("newest", "3.15.3", 1), ("3.16", "3.16.0a3", 1), ("beta", "3.16.0a3", 1), ("3.1", "3.16.0a3", 7), ("3", "3.16.0a3", 8), ("", "3.15.3", 7)])
def test_search(query, first, count):
    got = releases.search(query, ALL)
    assert got[0].version == first and len(got) == count


def test_search_nothing():
    assert releases.search("4.2", ALL) == [] and releases.search("banana", ALL) == []


@pytest.mark.parametrize("text,want", [
    ("numpy pandas", ["numpy", "pandas"]), ("numpy, pandas==2.2", ["numpy", "pandas==2.2"]),
    ("pip install requests", ["requests"]), ("py -m pip install flask >= 2", ["flask>=2"]),
    ("django>=4,<5", ["django>=4,<5"])])
def test_specs(text, want):
    assert packages.parse_specs(text) == want


@pytest.mark.parametrize("text", ["", "--index-url http://bad", "-r evil.txt", "x @ https://bad/x.zip", "a;rm", "num/py"])
def test_specs_refused(text):
    with pytest.raises(AppError):
        packages.parse_specs(text)


def py(tmp_path, name, version, **kw):
    folder = tmp_path / name
    (folder / "Lib").mkdir(parents=True)
    (folder / "python.exe").write_bytes(b"x")
    return versions.PyVersion(version, str(folder), str(folder / "python.exe"), kw.pop("kind", "manager"), **kw)


@pytest.fixture
def quiet(monkeypatch, tmp_path):
    """Replace every outside effect, and record it."""
    log = {"run": [], "bin": [], "path": []}
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setattr(files, "recycle", lambda p: log["bin"].append(p))
    monkeypatch.setattr(versions, "manager_exe", lambda: "pymanager.exe")
    monkeypatch.setattr(health, "user_path", lambda: [])
    monkeypatch.setattr(health, "drop_from_path", lambda e: log["path"].extend(e))
    return log


def test_uninstall_only_touches_target(tmp_path, monkeypatch, quiet):
    a, b = py(tmp_path, "pythoncore-3.12-64", "3.12.10", tag="pythoncore-3.12-64"), py(tmp_path, "pythoncore-3.15-64", "3.15.0", tag="x")

    def fake(cmd, *_, **__):
        quiet["run"].append(cmd)
        os.remove(a.exe)
        return ""
    monkeypatch.setattr(versions, "run", fake)
    for short in ("3.12", "3.15"):
        os.makedirs(packages.user_dir(short))
    monkeypatch.setattr(health, "user_path", lambda: [a.prefix + "\\Scripts", b.prefix, r"C:\Other"])
    got = versions.uninstall(Ctx(), a, [a, b])
    assert quiet["run"] == [["pymanager.exe", "uninstall", "--yes", "--by-id", "pythoncore-3.12-64"]]
    assert quiet["bin"] == [a.prefix, os.path.dirname(packages.user_dir("3.12"))]
    assert quiet["path"] == [a.prefix + "\\Scripts"]
    assert got["hurt"] == [] and os.path.isfile(b.exe)


def test_user_packages_stay_if_same_version_remains(tmp_path, monkeypatch, quiet):
    a, b = py(tmp_path, "python-a", "3.12.1", tag="a"), py(tmp_path, "python-b", "3.12.9", tag="b")
    monkeypatch.setattr(versions, "run", lambda *_, **__: os.remove(a.exe))
    os.makedirs(packages.user_dir("3.12"))
    versions.uninstall(Ctx(), a, [a, b])
    assert quiet["bin"] == [a.prefix]


def test_uninstall_refuses_nested(tmp_path, monkeypatch, quiet):
    a = py(tmp_path, "python", "3.12.1")
    b = py(tmp_path, os.path.join("python", "python315"), "3.15.0")
    monkeypatch.setattr(versions, "run", lambda *_, **__: pytest.fail("must not run"))
    with pytest.raises(AppError):
        versions.uninstall(Ctx(), a, [a, b])


def test_uninstall_that_did_nothing_is_reported(tmp_path, monkeypatch, quiet):
    a = py(tmp_path, "python312", "3.12.1")
    monkeypatch.setattr(versions, "run", lambda *_, **__: "")
    with pytest.raises(AppError, match="still there"):
        versions.uninstall(Ctx(), a, [a])
    assert quiet["bin"] == []


def test_unknown_owner_is_refused(tmp_path, quiet):
    with pytest.raises(AppError, match="another program"):
        versions.uninstall(Ctx(), py(tmp_path, "python312", "3.12.1", kind="other"), [])


def test_leftover_folder_rules(tmp_path):
    good = tmp_path / "Python312"
    (good / "Lib").mkdir(parents=True)
    assert versions.looks_like_python_folder(str(good))
    (good / "my-homework").mkdir()
    assert not versions.looks_like_python_folder(str(good))
    other = tmp_path / "stuff"
    (other / "Lib").mkdir(parents=True)
    assert not versions.looks_like_python_folder(str(other))
    assert not versions.looks_like_python_folder("C:\\")
    assert not versions.looks_like_python_folder(os.path.expanduser("~"))


def test_default_keeps_other_settings(tmp_path):
    path = tmp_path / "cfg" / "pymanager.json"
    path.parent.mkdir()
    path.write_text('{"list": {"format": "table"}}')
    versions.set_default(Ctx(), versions.PyVersion("3.12.10", "p", "e", "manager"), str(path))
    assert json.loads(path.read_text()) == {"list": {"format": "table"}, "default_tag": "3.12"}
    path.write_text("{broken")
    with pytest.raises(AppError):
        versions.set_default(Ctx(), versions.PyVersion("3.12.10", "p", "e", "manager"), str(path))
    assert path.read_text() == "{broken"


def test_dead_path(tmp_path):
    parts = [r"C:\NoSuchPython39", str(tmp_path / "python"), r"C:\NoSuchTool", r"Q:\python", r"%NOPE%\python"]
    (tmp_path / "python").mkdir()
    assert health.dead_path_entries(parts) == [r"C:\NoSuchPython39"]


def make_project(tmp_path, home):
    p = tmp_path / "shop"
    (p / ".venv" / "Scripts").mkdir(parents=True)
    (p / ".venv" / "Scripts" / "python.exe").write_bytes(b"")
    (p / ".venv" / "pyvenv.cfg").write_text(f"home = {home}\nversion = 3.8.10\n")
    (p / "main.py").write_text("import numpy, os, helper\nfrom PIL import Image\nimport unknownthing\nimport cv2")
    (p / "helper.py").write_text("")
    d = p / ".venv" / "Lib" / "site-packages" / "numpy-1.0.dist-info"
    d.mkdir(parents=True)
    (d / "METADATA").write_text("Name: numpy\nVersion: 1.0\n")
    (d / "RECORD").write_text("numpy/a.py,,2000\nnumpy/b.pyc,,\n")
    return p


def test_broken_project_still_lists_packages(tmp_path):
    p = projects.load(str(make_project(tmp_path, r"C:\Gone")))
    assert (p.status, p.short, [k.name for k in p.packages], p.packages[0].size) == ("broken", "3.8", ["numpy"], 2000)
    assert projects.missing_imports(p) == ["opencv-python", "pillow"]
    assert projects.discover(Ctx(), [str(tmp_path)]) == [p.path]


def test_delete_guard(tmp_path):
    folder = tmp_path / "plain"
    folder.mkdir()
    with pytest.raises(AppError):
        projects.delete_venv(Ctx(), projects.load(str(folder)))
    outside = make_project(tmp_path, "x")
    odd = projects.Project(str(folder), venv=str(outside / ".venv"))
    with pytest.raises(AppError):
        projects.delete_venv(Ctx(), odd)
    assert (outside / ".venv").is_dir()


def test_failed_rebuild_brings_old_venv_back(tmp_path, monkeypatch):
    p = projects.load(str(make_project(tmp_path, r"C:\Gone")))
    before = sorted(os.listdir(p.venv))
    with pytest.raises(AppError):
        projects.rebuild(Ctx(), p, r"C:\NoSuchPython\python.exe")
    assert sorted(os.listdir(p.venv)) == before and sorted(os.listdir(p.path)) == [".venv", "helper.py", "main.py"]


def test_backup_and_restore_never_overwrites(tmp_path):
    p = projects.load(str(make_project(tmp_path, r"C:\Gone")))
    store = str(tmp_path / "backups")
    backups.make(Ctx(), p, store)
    b = backups.listing(store)[0]
    assert (b.name, b.python, b.pins, b.venv) == ("shop", "3.8.10", ["numpy==1.0"], True)
    assert not any(".venv" in n for n in zipfile.ZipFile(b.file).namelist())
    new = backups.restore(Ctx(), b, None)
    assert new.endswith("shop-restored") and sorted(os.listdir(new)) == ["helper.py", "main.py"]


def test_unsafe_backup_refused(tmp_path):
    f = tmp_path / "bad.zip"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr(backups.INFO, json.dumps(dict(name="x", made=1, python="", pins=[], source=str(tmp_path / "x"), venv=False)))
        z.writestr("project/../../evil.txt", "x")
    with pytest.raises(AppError):
        backups.restore(Ctx(), backups.listing(str(tmp_path))[0], None)
    assert not (tmp_path.parent / "evil.txt").exists() and not (tmp_path / "evil.txt").exists()


def test_needed_by():
    p = [packages.Package("numpy", "1", 1), packages.Package("pandas", "1", 1, ["numpy"])]
    assert packages.needed_by(p, {"numpy"}) == {"numpy": ["pandas"]} and packages.needed_by(p, {"numpy", "pandas"}) == {}
    assert health.broken_needs(p[1:]) == {"pandas": ["numpy"]}


def test_needs_depend_on_the_python(tmp_path):
    d = tmp_path / "anyio-4.0.dist-info"
    d.mkdir()
    (d / "METADATA").write_text("Name: anyio\nVersion: 4.0\nRequires-Dist: typing_extensions; python_version < '3.13'\nRequires-Dist: idna\n")
    assert packages.read([str(tmp_path)], python="3.15.0")[0].requires == ["idna"]
    assert packages.read([str(tmp_path)], python="3.12.10")[0].requires == ["typing-extensions", "idna"]


def test_errors_are_readable():
    assert "spelling" in explain("ERROR: No matching distribution found for nmpy", 1)
    assert "internet" in explain("NewConnectionError: getaddrinfo failed", 1)
    assert explain("junk\nERROR: something odd", 2) == "something odd (code 2)"


def test_cancel_stops_a_running_program():
    import sys, threading, time
    ctx = Ctx()
    threading.Timer(0.5, ctx.cancel).start()
    t = time.time()
    with pytest.raises(Cancelled):
        run([sys.executable, "-c", "import time;time.sleep(30)"], ctx)
    assert time.time() - t < 10


def test_store_survives_damage(tmp_path):
    s = Store(str(tmp_path))
    s["theme"] = "dark"
    assert Store(str(tmp_path))["theme"] == "dark"
    (tmp_path / "settings.json").write_text('{"theme": 5, "projects": ["a"]}')
    s = Store(str(tmp_path))
    assert s["theme"] == "system" and s["projects"] == ["a"]


@pytest.mark.parametrize("tag, gone", [("3.13", True), ("3.13-64", True), ("3.13.2", True), ("PythonCore\\3.13-64", True), ("3.1", False), ("3.12", False), ("3", False)])
def test_removed_version_is_not_left_as_default(tmp_path, tag, gone):
    path = tmp_path / "pymanager.json"
    path.write_text(json.dumps({"default_tag": tag, "keep": 1}))
    versions.forget_default(versions.PyVersion("3.13.17", "C:\\x", "", "manager"), str(path))
    assert json.loads(path.read_text()) == ({"keep": 1} if gone else {"default_tag": tag, "keep": 1})


def test_uninstall_clears_only_its_own_download(tmp_path, monkeypatch):
    cache = tmp_path / "_cache"
    cache.mkdir()
    for n in ("pythoncore-3.13-64-3.13.17.zip", "pythoncore-3.12-64-3.12.10.zip"):
        (cache / n).write_text("x")
    v = versions.PyVersion("3.13.17", str(tmp_path / "pythoncore-3.13-64"), "", "manager", tag="pythoncore-3.13-64")
    monkeypatch.setattr(versions.packages, "user_dir", lambda short: str(tmp_path / "none" / "site-packages"))
    assert versions.clean_leftovers(v, []) == ["download"]
    assert [p.name for p in cache.iterdir()] == ["pythoncore-3.12-64-3.12.10.zip"]
