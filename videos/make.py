#!/usr/bin/env python3
"""Makes a how-to video from its storyboard: films it, speaks it, cuts it.

    python videos/make.py setup               film setup/storyboard.toml in Windows Sandbox, then make the video
    python videos/make.py setup --again       make the video from the newest take, without filming
    python videos/make.py setup --check       read the storyboard and say how long the words are; nothing is made
    python videos/make.py dashboard           the same for dashboard/storyboard.toml, whose film is a page in a hidden browser
    python videos/make.py get-voice           once: fetch the voice, about 1.5 GB, into %LOCALAPPDATA%/sc-howto-voice
    python videos/make.py voices              two sentences in each English voice of this Windows

    --branch NAME   the branch whose page and ZIP are filmed (default: the storyboard's)
    --voice NAME    another voice than the storyboard's, such as "Microsoft Zira"
    --quick         a rougher picture, for a rehearsal
    --only A,B      these scenes alone, for a rehearsal of a page's film: no clip, no text for YouTube

Everything goes to videos/out/, which git ignores: the video, a moving picture for the front page (.gif), the subtitles
(.srt), YouTube's title, description and chapters (youtube.txt), a picture of each step (frames/, sheet.jpg), the takes.

Exit codes: 0 done, 1 something has to be mended (it says what).
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "kit"))

import voice  # noqa: E402
from story import OUT, VIDEOS, Wrong, load  # noqa: E402

SAMPLE = ["Open the project's page, click the ZIP, and unpack it in your Downloads folder.",
          "Then double-click Install, and answer a few questions. The dashboard opens by itself!"]


def spoken(story, minutes):
    """Each step's words, its sound file and its length."""
    said = {step["id"]: step.get("say", "").replace("{minutes}", minutes) for step in story["steps"]}
    files = dict(zip(said, voice.speak(list(said.values()), story["voice"], story.get("rate", "0%"), story.get("sounds"))))
    return said, files, {step: voice.seconds(file) for step, file in files.items()}


def newest(name):
    takes = sorted(p.parent for p in (OUT / name / "takes").glob("*/out/marks.jsonl"))
    if not takes:
        raise Wrong("There is no take yet. Leave --again out.")
    return takes[-1]


def youtube(name, story, times):
    """What to paste into YouTube: the chapters come from the finished video."""
    text = (VIDEOS / name / "youtube.txt").read_text(encoding="utf-8")
    chapters = [(times[scene["step"][0]["id"]][0], scene["chapter"]) for scene in story["scene"] if "chapter" in scene]
    ends = [t for t, _ in chapters[1:]] + [max(b for _, b in times.values())]
    short = [title for (t, title), end in zip(chapters, ends) if end - t < 10]
    if short:
        raise Wrong("YouTube wants every chapter 10 seconds long: %s." % ", ".join(short))
    return text.replace("{title}", story["title"]).replace("{page}", story["page"]).replace(
        "{chapters}", "\n".join("%d:%02d %s" % (*divmod(int(t), 60), title) for t, title in chapters))


def make(name, args):
    story = load(name)
    if args.voice:
        story["voice"] = args.voice
    if args.only:
        only = args.only.split(",")
        story["scene"] = [scene for scene in story["scene"] if scene["id"] in only]
        story["steps"] = [step for step in story["steps"] if step["scene"] in only]
    said, files, lengths = spoken(story, "about 5 minutes")
    print("%s: %d steps, %d words, %d seconds of speech" % (name, len(said), sum(len(t.split()) for t in said.values()), sum(lengths.values())))
    if args.check:
        return
    import cut
    take = None
    if story.get("film") == "page" and any("do" in step for step in story["steps"]):
        import page
        take = cut.PageTake(newest(name) if args.again else page.film(name, story, lengths))
    elif story.get("film") == "sandbox":
        import film
        folder = newest(name) if args.again else film.film(name, story, lengths, args.branch or story["branch"])
        take = cut.Take(folder)
        said, files, lengths = spoken(story, cut.minutes_said(take.waited()))
    out = OUT / name
    video, times = cut.cut(story, take, files, lengths, out, args.quick)
    (out / (name + ".srt")).write_text(cut.subtitles(story, times, lengths, said), encoding="utf-8")
    cut.sheet(out / "frames", out / "sheet.jpg")
    if args.only:
        return
    if story.get("clip"):
        cut.clip(video, times, story["clip"], out / (name + ".gif"), story.get("clip_colors", 128))
    (out / "youtube.txt").write_text(youtube(name, story, times), encoding="utf-8")
    print("Done: %s, %d:%02d long. The rest is beside it." % (video, *divmod(round(max(b for _, b in times.values())), 60)))


def samples():
    target = OUT / "voices"
    target.mkdir(parents=True, exist_ok=True)
    for name in voice.voices():
        file = voice.speak([" ".join(SAMPLE)], name, "-4%")[0]
        kept = target / (name.replace("Microsoft ", "").lower() + ".wav")
        kept.write_bytes(file.read_bytes())
        print("%s: %s" % (name, kept))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument("what")
    for flag in ("again", "check", "quick"):
        p.add_argument("--" + flag, action="store_true")
    p.add_argument("--only")
    p.add_argument("--branch")
    p.add_argument("--voice")
    args = p.parse_args()
    try:
        {"voices": samples, "get-voice": voice.get}.get(args.what, lambda: make(args.what, args))()
    except Wrong as wrong:
        print(wrong, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
