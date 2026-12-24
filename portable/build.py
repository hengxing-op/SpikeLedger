"""Assemble the x64 app offline from exact inputs in a new staging directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent
LOCK = json.loads((HERE / "inputs.json").read_text("utf8"))


def verified(path):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != LOCK[path.name]:
            raise ValueError(f"Unexpected file: {path.name}")
    return path


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def tk_files(msi, rt, work):
    # Windows Python 3.12. Read tables without executing the installer.
    import msilib
    import olefile

    db = msilib.OpenDatabase(str(msi), msilib.MSIDBOPEN_READONLY)

    def table(name):
        view = db.OpenView("select * from " + chr(96) + name + chr(96))
        view.Execute(None)
        while item := view.Fetch():
            yield [item.GetString(i + 1) for i in range(item.GetFieldCount())]

    directories = {k: (p, n.split("|")[-1]) for k, p, n in table("Directory")}
    components = {row[0]: row[2] for row in table("Component")}

    def directory(k):
        if k == "InstallDirectory":
            return Path()
        parent, name = directories[k]
        return directory(parent) / name

    folder = work / "tk-payload"
    folder.mkdir()
    with olefile.OleFileIO(str(msi)) as storage:
        blobs = [k for k in storage.listdir() if storage.get_size(k) > 300000]
        if len(blobs) != 1:
            raise ValueError("Unexpected cabinet layout")
        cab = work / "tk.cab"
        cab.write_bytes(storage.openstream(blobs[0]).read())
    subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/expand.exe"),
                    "-F:*", str(cab), str(folder)], check=True, stdout=subprocess.DEVNULL)
    for item, comp, name, size, *_ in table("File"):
        path = directory(components[comp]) / name.split("|")[-1]
        if path.parts[0] == "DLLs" and path.name in {
            "tk86t.dll", "tcl86t.dll", "zlib1.dll", "_tkinter.pyd"
        }:
            path = Path(path.name)
        elif path.parts[:2] == ("Lib", "tkinter") and path.suffix == ".py":
            path = path.relative_to("Lib")
        elif path.parts[0] == "tcl" and path.parts[1] in {"tcl8", "tcl8.6", "tk8.6"}:
            if "demos" in path.parts:
                continue
        else:
            continue
        if (folder / item).stat().st_size != int(size):
            raise ValueError(item)
        copy(folder / item, rt / path)


def dependencies(inputs, rt):
    for name in sorted(LOCK):
        if not name.endswith(".whl"):
            continue
        with zipfile.ZipFile(verified(inputs / "wheels" / name)) as wheel:
            for member in wheel.infolist():
                path = Path(member.filename)
                if member.is_dir() or ".data/" in member.filename:
                    continue
                if path.suffix.lower() in {
                    ".edf", ".bdf", ".pth", ".pyc", ".exe", ".pdb", ".lib", ".whl", ".dat"
                }:
                    continue
                if "tests" in path.parts or member.filename.startswith(
                    ("torch/include/", "torch/bin/", "matplotlib/mpl-data/sample_data/")
                ):
                    continue
                dest = rt / "packages" / path
                if not dest.resolve().is_relative_to(rt) or dest.exists():
                    raise ValueError(member.filename)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with wheel.open(member) as data, dest.open("xb") as out:
                    shutil.copyfileobj(data, out, 1024 * 1024)


def application(root):
    rt = root / "runtime"
    for name in ("__init__.py", "__main__.py", "aied_channel_canonicalization.py",
                 "aied_edf_channel_role_identity.py", "cli.py", "cnn.py", "desktop.py",
                 "detection.py", "packets.py", "receipts.py", "recording.py",
                 "review.html", "THIRD_PARTY.txt"):
        copy(SOURCE / "src/spikeledger" / name, rt / "spikeledger" / name)
    copy(HERE / "start.py", rt / "start.py")
    for name in ("LICENSE", "SECURITY.md", "examples/make_inputs.py"):
        copy(SOURCE / name, root / name)
    for name in ("candidates.csv", "manifest.json", "review-001.html", "source-map.json"):
        copy(SOURCE / "examples/demo" / name, root / "examples/demo" / name)
    for name in ("SpikeLedger.c", "build.py", "inputs.json", "README.md", "TCL-LICENSE.txt"):
        copy(HERE / name, root / "docs/build" / name)
    method = (SOURCE / "docs/method.md").read_text("utf8")
    method = (method.partition("[Quick start]")[0]
              + "See [START_HERE.txt](../START_HERE.txt) for the Windows app.\n\n"
              + method[method.index("## Input contract"):])
    method = (method.partition("The base package works without a CNN.")[0]
              + "The Windows edition includes [the original AiED model](../NOTICES.txt). "
              + "Uncheck the CNN option for template-only detection. External peaks "
              + "always bypass the CNN.\n\n"
              + method[method.index("The loader checks the exact size"):])
    (root / "docs/method.md").write_text(
        method.replace("../src/spikeledger/", "../runtime/spikeledger/"), encoding="utf8"
    )
    for name in ("START_HERE.txt", "NOTICES.txt"):
        copy(HERE / name, root / name)
    notice = (SOURCE / "src/spikeledger/THIRD_PARTY.txt").read_text("utf8")
    notice = notice[notice.index("MIT License"):]
    (root / "model/LICENSE.txt").write_text(notice, encoding="utf8")
    (rt / "spikeledger/THIRD_PARTY.txt").write_text(
        "The Windows portable build includes the unmodified AiED checkpoint.\n"
        "See NOTICES.txt at the top level for its origin and terms.\n\n" + notice,
        encoding="utf8",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("redist", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("stage", type=Path)
    args = parser.parse_args()
    base = args.inputs.resolve()
    work = args.stage.resolve()
    work.mkdir()
    root = work / "SpikeLedger"
    rt = root / "runtime"
    rt.mkdir(parents=True)
    with zipfile.ZipFile(verified(base / "python-3.12.10-embed-amd64.zip")) as z:
        z.extractall(rt)
    (rt / "python312._pth").write_text("python312.zip\n.\npackages\n", encoding="ascii")
    tk_files(verified(base / "tcltk.msi"), rt, work)
    for dll in LOCK:
        if dll.endswith(".dll"):
            copy(verified(args.redist / dll), rt / dll)
    if args.model.name != "model_aied.pt":
        raise ValueError("Supply model_aied.pt")
    copy(verified(args.model), root / "model/model_aied.pt")
    copy(base / "SpikeLedger.exe", root / "SpikeLedger.exe")
    print("Building offline runtime", flush=True)
    dependencies(base, rt)
    application(root)
    subprocess.run([str(rt / "python.exe"), "-I", "-B", "-X", "utf8",
                    str(root / "examples/make_inputs.py"), str(work / "generated")], check=True)
    for f in ("peaks.csv", "traces.csv"):
        copy(work / "generated" / f, root / "examples" / f)
    print(root)


if __name__ == "__main__":
    main()
