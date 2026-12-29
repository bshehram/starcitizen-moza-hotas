"""Reads a video's storyboard (`<video>/storyboard.toml`) and says what is wrong with it."""
import re
import tomllib
from pathlib import Path

VIDEOS = Path(__file__).resolve().parents[1]
REPO = VIDEOS.parent
OUT = VIDEOS / "out"
SHOWS = ("do", "picture", "card")
KNOWN = {"say", "with", "view", "note", "fast", "part", *SHOWS}


class Wrong(Exception):
    """The text says what to mend."""


def actions():
    """The names a step's `do` can have: the Do- functions of film.ps1."""
    found = re.findall(r"^function Do-(\w+)", (VIDEOS / "kit" / "film.ps1").read_text(encoding="ascii"), re.M)
    return {re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower() for name in found}


def load(name):
    """The storyboard as a dict, each step with its id, its scene and its caption."""
    file = VIDEOS / name / "storyboard.toml"
    if not file.is_file():
        raise Wrong("There is no %s." % file)
    story = tomllib.loads(file.read_text(encoding="utf-8"))
    can, steps = actions(), []
    for scene in story["scene"]:
        for n, step in enumerate(scene["step"], 1):
            where = "%s, scene %s, step %d" % (name, scene["id"], n)
            shows = [key for key in SHOWS if key in step]
            if len(shows) != 1:
                raise Wrong("%s: name one of do, picture and card." % where)
            if set(step) - KNOWN:
                raise Wrong("%s: unknown: %s." % (where, ", ".join(sorted(set(step) - KNOWN))))
            if "do" in step and step["do"] not in can:
                raise Wrong("%s: film.ps1 cannot do %r." % (where, step["do"]))
            if "picture" in step and not (REPO / step["picture"]).is_file():
                raise Wrong("%s: there is no %s." % (where, step["picture"]))
            step.update(id="%s.%d" % (scene["id"], n), caption=scene["caption"],
                        note=step.get("note", "").replace("{page}", story.get("page", "")))
            steps.append(step)
    story["steps"] = steps
    return story
