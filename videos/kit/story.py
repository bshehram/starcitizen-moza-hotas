"""Reads a video's storyboard (`<video>/storyboard.toml`) and says what is wrong with it."""
import re
import tomllib
from pathlib import Path

VIDEOS = Path(__file__).resolve().parents[1]
REPO = VIDEOS.parent
OUT = VIDEOS / "out"
SHOWS = ("do", "picture", "card", "draw")
KNOWN = {"say", "with", "view", "note", "fast", "part", "pause", *SHOWS}


class Wrong(Exception):
    """The text says what to mend."""


def actions(name, film):
    """The names a step's `do` can have: the Do- functions of film.ps1, or the do_ functions of a page film's session.py."""
    if film == "page":
        return {n.replace("_", "-") for n in re.findall(r"^def do_(\w+)", (VIDEOS / name / "session.py").read_text(encoding="utf-8"), re.M)}
    found = re.findall(r"^function Do-(\w+)", (VIDEOS / "kit" / "film.ps1").read_text(encoding="ascii"), re.M)
    return {re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower() for name in found}


def drawings(name):
    """The names a step's `draw` can have: the draw_ functions of the video's own drawn.py."""
    file = VIDEOS / name / "drawn.py"
    return {n.replace("_", "-") for n in re.findall(r"^def draw_(\w+)", file.read_text(encoding="utf-8"), re.M)} if file.is_file() else set()


def load(name):
    """The storyboard as a dict, each step with its id, its scene and its caption."""
    file = VIDEOS / name / "storyboard.toml"
    if not file.is_file():
        raise Wrong("There is no %s." % file)
    story = tomllib.loads(file.read_text(encoding="utf-8"))
    can, steps, now = actions(name, story.get("film")), [], None
    for scene in story["scene"]:
        now = scene.get("set", now)
        for n, step in enumerate(scene["step"], 1):
            where = "%s, scene %s, step %d" % (name, scene["id"], n)
            shows = [key for key in SHOWS if key in step]
            if len(shows) != 1:
                raise Wrong("%s: name one of do, picture, card and draw." % where)
            if set(step) - KNOWN:
                raise Wrong("%s: unknown: %s." % (where, ", ".join(sorted(set(step) - KNOWN))))
            if "do" in step and step["do"] not in can:
                raise Wrong("%s: %s cannot do %r." % (where, "session.py" if story.get("film") == "page" else "film.ps1", step["do"]))
            if "draw" in step and step["draw"] not in drawings(name):
                raise Wrong("%s: drawn.py cannot draw %r." % (where, step["draw"]))
            if "picture" in step and not (REPO / step["picture"]).is_file():
                raise Wrong("%s: there is no %s." % (where, step["picture"]))
            step.update(id="%s.%d" % (scene["id"], n), scene=scene["id"], set=now, caption=scene["caption"],
                        note=step.get("note", story.get("note", "")).replace("{page}", story.get("page", "")))
            if story.get("film") == "page":
                step.setdefault("view", "window")
            steps.append(step)
    story["steps"], story["name"] = steps, name
    return story
