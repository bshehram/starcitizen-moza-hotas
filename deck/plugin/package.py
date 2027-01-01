"""Builds SC Keys and puts the plugin folder together: deck/plugin/dist/com.scmoza.sckeys.sdPlugin/.

    python deck/plugin/package.py

This is the one build that can press real keys (the cargo feature `real-keys`). It installs
nothing: the folder is copied beside the Stream Deck's other plugins by hand, with the app closed.
Exit codes: 0 built, 2 refused (not Windows, or the game is running), else cargo's own.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "sdPlugin"
TESTS = HERE / "tests"


def game_runs():
    listed = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq StarCitizen.exe", "/NH"],
        capture_output=True, text=True, check=True).stdout
    return "starcitizen.exe" in listed.lower()


def missing_files(folder, manifest):
    """The files that are named and are not in the folder. The manifest names a picture without its end."""
    action = manifest["Actions"][0]
    pictures = [manifest["Icon"], manifest["CategoryIcon"], action["Icon"],
                action["Encoder"]["Icon"], action["States"][0]["Image"]]
    missing = [name for name in (manifest["CodePathWin"], action["Encoder"]["layout"])
               if not (folder / name).is_file()]
    missing += [name for name in pictures
                if not any((folder / (name + end)).is_file() for end in (".png", ".svg"))]
    # The pictures of the keys and dials, by the `image` names the sample layout uses. Without its
    # file a key shows its label, so one that is missing would not stop the plugin, only look wrong.
    pages = json.loads((TESTS / "layout_sample.json").read_text(encoding="utf-8"))["pages"]
    named = {f"imgs/{kind}/{cell['stroke']['image']}.png"
             for page in pages for cells, kind in (("keys", "keys"), ("dials", "strip"))
             for cell in page[cells].values() if "stroke" in cell}
    return missing + sorted(name for name in named if not (folder / name).is_file())


def main():
    if sys.platform != "win32":
        print("package.py: SC Keys is a Windows program, build it there", file=sys.stderr)
        return 2
    if game_runs():
        print("package.py: the game is running, build after it is closed", file=sys.stderr)
        return 2
    built = subprocess.run(
        ["cargo", "build", "--release", "--locked", "--features", "real-keys",
         "--message-format", "json-render-diagnostics",
         "--manifest-path", str(HERE / "Cargo.toml")],
        stdout=subprocess.PIPE, text=True, encoding="utf-8")
    if built.returncode:
        return built.returncode
    messages = [json.loads(line) for line in built.stdout.splitlines() if line.startswith("{")]
    program = next(Path(m["executable"]) for m in messages if m.get("executable"))

    manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    folder = HERE / "dist" / (manifest["UUID"] + ".sdPlugin")
    shutil.rmtree(HERE / "dist", ignore_errors=True)
    shutil.copytree(SOURCE, folder, ignore=shutil.ignore_patterns(".gitkeep"))
    shutil.copy2(program, folder / manifest["CodePathWin"])
    missing = missing_files(folder, manifest)
    if missing:
        print("package.py: files that are named and not there:", *missing, file=sys.stderr)
        return 1

    # The program as it was built, on its clock that is not real: --plan never makes the sender.
    plan = subprocess.run(
        [str(folder / manifest["CodePathWin"]), "--dry", "--plan", str(TESTS / "layout_sample.json")],
        capture_output=True, text=True, encoding="utf-8")
    if plan.stdout != (TESTS / "layout_sample.expected.txt").read_text(encoding="utf-8"):
        print("package.py: the built program's plan is not the expected one", file=sys.stderr)
        return 1
    size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
    print(f"{folder.relative_to(HERE).as_posix()}: {manifest['Name']} {manifest['Version']}, "
          f"{size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
