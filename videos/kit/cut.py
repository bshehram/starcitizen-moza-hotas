"""Cuts a take into the finished video: fits it to the words, zooms, draws the pointer, the captions and the keys."""
import bisect
import importlib.util
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from desk import Desk
from story import REPO, VIDEOS, Wrong

FPS = 30
WIDE, HIGH, PICTURE = 1920, 1080, 904          # the picture on top, the caption's bar below it
MOST_ZOOM = 2.1
PAGE_ZOOM, SLOW = 3.5, 1.3                     # a page's own film: the closest look, and the seconds the camera takes to get there
LETTER = 32                                    # how high a line of the installer's window is: film.CONSOLE's font
BACK, BAR, LINE = (8, 12, 18), (13, 19, 28), (86, 196, 222)
WHITE, SOFT = (244, 248, 252), (168, 190, 208)
FONTS = Path(r"C:\Windows\Fonts")
QUIET = 1.2                                    # what a wait without any movement is cut down to, in seconds


def font(size, bold=True):
    made = ImageFont.truetype(str(FONTS / "bahnschrift.ttf"), size)
    made.set_variation_by_axes([600 if bold else 400, 100])
    return made


def tool(*args, **more):
    done = subprocess.run([str(a) for a in args], capture_output=True, **more)
    if done.returncode:
        raise Wrong("%s stopped: %s" % (args[0], done.stderr.decode(errors="replace")[-1500:]))
    return done.stdout


# --- The take -----------------------------------------------------------------------------------------------------

class Take:
    """take.mkv and marks.jsonl. Times are the filmed Windows' clock."""

    most_zoom, soft = MOST_ZOOM, ()              # soft: the steps whose first picture does not go on from the last one

    def eye(self):
        return Eye()

    def __init__(self, folder):
        self.file = folder / "take.mkv"
        marks = [json.loads(line) for line in (folder / "marks.jsonl").read_text(encoding="utf-8-sig").splitlines()]
        self.begins = float(tool("ffprobe", "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0", self.file))
        screen = next(m for m in marks if m["kind"] == "screen")
        self.size = (screen["w"] // 2 * 2, screen["h"] // 2 * 2)
        self.marks = {}
        for mark in marks:
            self.marks.setdefault(mark["kind"], []).append(mark)
        order = self.marks["step"] + self.marks.get("end", [])
        self.steps = {a["id"]: (a["t"], b["t"]) for a, b in zip(order, order[1:])}
        # A browser's window is white under its address until its page is there: a fast step ends before that.
        self.white = [m["t"] for m in self.marks.get("front", []) if m["title"].startswith("127.0.0.1")]
        self.moves = sorted(m["t"] for m in marks if m["kind"] in ("mouse", "click", "key", "front"))
        self.when = {kind: [m["t"] for m in found] for kind, found in self.marks.items()}

    def watch(self, step):
        """Before a step's pictures are asked for."""

    def last(self, kind, t):
        n = bisect.bisect_right(self.when.get(kind, []), t) - 1
        return self.marks[kind][n] if n >= 0 else None

    def waited(self):
        return self.marks["waited"][0]["seconds"] if "waited" in self.marks else 0

    def mouse(self, t):
        n = bisect.bisect_right(self.when.get("mouse", []), t)
        if not n:
            return None
        a = self.marks["mouse"][n - 1]
        if n == len(self.marks["mouse"]):
            return a["x"], a["y"]
        b = self.marks["mouse"][n]
        part = (t - a["t"]) / (b["t"] - a["t"]) if b["t"] - a["t"] < 0.2 else 0
        return a["x"] + (b["x"] - a["x"]) * part, a["y"] + (b["y"] - a["y"]) * part

    def pieces(self, step, room):
        """The step's film as [from, to, speed], as long as `room` where that can be had by cutting waits."""
        start, end = self.steps[step["id"]]
        if step.get("fast"):
            end = min([t - 0.3 for t in self.white if start < t < end] + [end])
            return [[start, end, max(1.0, (end - start) / room)]]
        points = [start] + [t for t in self.moves if start < t < end] + [end]
        quiet = sorted(((b - a, a) for a, b in zip(points, points[1:]) if b - a > QUIET + 0.5), reverse=True)
        over, cuts = (end - start) - room, []
        for length, at in quiet:
            if over <= 0:
                break
            off = min(over, length - QUIET)
            cuts.append((at + QUIET / 2, at + QUIET / 2 + off))
            over -= off
        found, now = [], start
        for a, b in sorted(cuts):
            found.append([now, a, 1.0])
            now = b
        return found + [[now, end, 1.0]]

    def frames(self, a, b, speed):
        """(time, image) of the film from a to b."""
        count = max(1, round((b - a) / speed * FPS))
        args = ["ffmpeg", "-v", "error", "-ss", "%.3f" % max(0, a - self.begins), "-i", str(self.file), "-t", "%.3f" % ((b - a) / speed + 0.5),
                "-vf", "setpts=PTS/%f,fps=%d" % (speed, FPS), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        size = self.size[0] * self.size[1] * 3
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=size) as run:
            image = raw = None
            for n in range(count):
                got = run.stdout.read(size)
                if len(got) == size and got != raw:
                    raw = got
                    image = Image.frombytes("RGB", self.size, raw)
                if image is None:
                    raise Wrong("The take has no picture at %.1f s." % (a - self.begins))
                yield a + n / FPS * speed, image
            run.stdout.close()
            run.kill()


class PageTake(Take):
    """The folder kit/page.py made: a picture of the page for each change, and marks.jsonl on one clock."""

    most_zoom = PAGE_ZOOM

    def eye(self):
        return Glide(self.size)

    def last(self, kind, t):
        return super().last(kind, t + 0.1 if kind == "front" else t)      # where a step looks first is said just after it began

    def __init__(self, folder):
        self.folder, self.eyes, self.kept = folder, "wide", (None, None)
        marks = [json.loads(line) for line in (folder / "marks.jsonl").read_text(encoding="utf-8").splitlines()]
        marks.sort(key=lambda m: m["t"])
        self.marks = {}
        for mark in marks:
            self.marks.setdefault(mark["kind"] if mark["kind"] != "shot" else mark["eyes"].partition("-")[0], []).append(mark)
        self.size = (self.marks["screen"][0]["w"], self.marks["screen"][0]["h"])
        # A step ends where its own work did: between two of them a new set may have been opened.
        self.steps = {a["id"]: (a["t"], b["t"]) for a, b in zip(self.marks.get("step", []), self.marks.get("off", []))}
        self.soft = {a["id"] for a in self.marks.get("step", []) if a.get("soft")}
        self.moves, self.white = [], []
        self.when = {kind: [m["t"] for m in found] for kind, found in self.marks.items()}

    def watch(self, step):
        self.eyes = "tall" if step.get("view") == "desk-tall" else "wide"

    def mouse(self, t):
        at = super().mouse(t)
        return at if at and at[0] >= 0 else None

    def pieces(self, step, room):
        start, end = self.steps[step["id"]]
        if step.get("fast"):
            return [[start, end, max(1.0, (end - start) / room)]]
        found = []
        for slow in self.marks.get("slow", []):          # what was filmed slowly to look smooth, such as a scroll
            if start <= slow["t"] and slow["to"] <= end:
                found += [[start, slow["t"], 1.0], [slow["t"], slow["to"], slow["speed"]]]
                start = slow["to"]
        return found + [[start, end, 1.0]]

    def frames(self, a, b, speed):
        for n in range(max(1, round((b - a) / speed * FPS))):
            t = a + n / FPS * speed
            shot = (self.last(self.eyes, t) or self.marks[self.eyes][0])["file"]
            if self.kept[0] != shot:
                self.kept = (shot, Image.open(self.folder / shot).convert("RGB"))
            yield t, self.kept[1]


# --- What part of the screen is shown -----------------------------------------------------------------------------

def view_box(take, step, t):
    """The part of the filmed screen the picture shows at t: x, y, w, h, in the picture's shape."""
    wide, high = take.size
    view = step.get("view", "screen")
    front = take.last("front", t)
    if isinstance(view, list):
        x, y, w, h = view
    elif view == "screen" or not front:
        x, y, w, h = 0, 0, wide, high
    elif view in ("console", "console-top"):
        # As wide as the installer's window: down to the line it writes in, or from its top.
        x, y, w, h = front["rect"]
        row = take.last("row", t)
        high_there = min(w * PICTURE / WIDE, high)
        if view == "console" and row and front["title"].endswith("setup"):
            y = max(y, y + 32 + (row["row"] + 1.6) * LETTER - high_there)
        elif view == "console":
            y = y + max(0, h - high_there) / 2
        return [min(max(0, x), wide - w), min(max(0, y), high - high_there), w, high_there]
    else:
        x, y, w, h = front["rect"]
        x, y, w, h = x - 14, y - 10, w + 28, h + 20
    shape = WIDE / PICTURE
    w = max(w, h * shape, wide / take.most_zoom)
    w = min(w, wide, high * shape)
    h = w / shape
    middle = (x + front["rect"][2] / 2 if front and view in ("window", "console") else x + w / 2)
    x = min(max(0, middle - w / 2), wide - w)
    y = min(max(0, y - max(0, h - (front["rect"][3] + 20 if front else h)) / 2), high - h)
    return [x, y, w, h]


class Eye:
    """Follows the box it is given, softly."""

    def __init__(self):
        self.now = None

    def look(self, box, jump=False):
        if self.now is None or jump:
            self.now = list(box)
        for n in range(4):
            self.now[n] += (box[n] - self.now[n]) * 0.13
            if abs(self.now[n] - box[n]) < 0.3:
                self.now[n] = box[n]
        return self.now


class Glide(Eye):
    """Stands still, and goes to a new box in one move that begins and ends gently; a long way goes over a wider look."""

    def __init__(self, size):
        super().__init__()
        self.size, self.goal, self.n = size, None, 0

    def look(self, box, jump=False):
        if self.goal is None or jump:
            self.now, self.goal, self.n = list(box), list(box), SLOW * FPS
        elif max(abs(a - b) for a, b in zip(box, self.goal)) > 1:
            self.start, self.goal, self.n = self.now, list(box), 0
        if self.n < SLOW * FPS:
            self.n += 1
            part = min(1.0, self.n / (SLOW * FPS))
            part = part * part * (3 - 2 * part)
            (ax, ay, aw, ah), (bx, by, bw, bh) = self.start, self.goal
            w = aw * (bw / aw) ** part                                   # every moment comes closer by the same part
            way = (w - aw) / (bw - aw) if abs(bw - aw) > 1 else part
            far = max(0.0, min(1.0, abs(ax + aw / 2 - bx - bw / 2) / max(aw, bw) - 0.4))
            w = min(self.size[0], w * (1 + 0.8 * far * math.sin(math.pi * part)))
            h = w * ah / aw
            x, y = ax + aw / 2 + (bx + bw / 2 - ax - aw / 2) * way - w / 2, ay + ah / 2 + (by + bh / 2 - ay - ah / 2) * way - h / 2
            self.now = [min(max(0, x), self.size[0] - w), min(max(0, y), self.size[1] - h), w, h] if part < 1 else list(self.goal)
        return self.now


# --- What is drawn over it ----------------------------------------------------------------------------------------

def arrow(high=46):
    shape = [(0, 0), (0, 17), (4, 13.4), (6.6, 19.4), (9.2, 18.2), (6.7, 12.4), (12, 12.2)]
    k = high * 4 / 20
    big = Image.new("RGBA", (int(14 * k), int(22 * k)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    points = [(x * k + 6, y * k + 6) for x, y in shape]
    draw.polygon(points, fill=(255, 255, 255, 255))
    draw.line(points + points[:2], fill=(12, 16, 22, 255), width=int(k * 1.3), joint="curve")
    return big.resize((big.width // 4, big.height // 4), Image.LANCZOS)


POINTER = arrow()


def ring(age):
    """The circle around a click, `age` seconds after it."""
    size = 150
    big = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    r = (20 + 45 * min(1, age / 0.5)) * 2
    alpha = int(235 * max(0, 1 - age / 0.55))
    ImageDraw.Draw(big).ellipse([size - r, size - r, size + r, size + r], outline=LINE + (alpha,), width=14, fill=LINE + (alpha // 4,))
    return big.resize((size, size), Image.LANCZOS)


def bar(caption, note, keys=(), clock=""):
    """The caption's bar."""
    image = Image.new("RGB", (WIDE, HIGH - PICTURE), BAR)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, WIDE, 3], fill=LINE)
    room = WIDE - 128 - 330                    # the right end is for the keys and the clock
    size = 62
    while font(size).getlength(caption) > room and size > 40:
        size -= 2
    if font(size).getlength(caption) > room:
        raise Wrong("This caption is too long: %s" % caption)
    middle = (HIGH - PICTURE) // 2 + 2
    if note:
        draw.text((64, middle - 28), caption, font=font(size), fill=WHITE, anchor="lm")
        small = 40
        while font(small, False).getlength(note) > room and small > 26:
            small -= 1
        draw.text((64, middle + 40), note, font=font(small, False), fill=SOFT, anchor="lm")
    else:
        draw.text((64, middle), caption, font=font(size), fill=WHITE, anchor="lm")
    x = WIDE - 56
    for key in reversed(keys):
        wide = max(96, int(font(46).getlength(key)) + 56)
        draw.rounded_rectangle([x - wide, middle - 46, x, middle + 50], 14, fill=(62, 78, 96))
        draw.rounded_rectangle([x - wide, middle - 50, x, middle + 40], 14, fill=(232, 239, 245))
        draw.text((x - wide / 2, middle - 5), key, font=font(46), fill=(14, 20, 28), anchor="mm")
        x -= wide + 16
    if clock:
        draw.text((WIDE - 64, middle), clock, font=font(84), fill=LINE, anchor="rm")
    return image


def card(story):
    """The last picture: where to go, and whose project this is."""
    image = Image.new("RGB", (WIDE, PICTURE), BACK)
    draw = ImageDraw.Draw(image)
    draw.text((WIDE / 2, 300), "Get it here, free", font=font(96), fill=WHITE, anchor="mm")
    draw.text((WIDE / 2, 430), story["page"], font=font(66), fill=LINE, anchor="mm")
    draw.text((WIDE / 2, 540), "The link is in the description", font=font(46, False), fill=SOFT, anchor="mm")
    draw.text((WIDE / 2, 780), "A fan project. Not affiliated with Cloud Imperium Games or MOZA.", font=font(42, False), fill=SOFT, anchor="mm")
    return image


def still(file, part=None):
    """A picture of the repo, whole or a part of it, on the dark ground."""
    source = Image.open(REPO / file).convert("RGB")
    if part:
        x, y, w, h = part
        source = source.crop((x, y, x + w, y + h))
    k = min((WIDE - 80) / source.width, (PICTURE - 48) / source.height)
    source = source.resize((round(source.width * k), round(source.height * k)), Image.LANCZOS)
    image = Image.new("RGB", (WIDE, PICTURE), BACK)
    image.paste(source, ((WIDE - source.width) // 2, (PICTURE - source.height) // 2))
    return image


def pen(name):
    """<video>/drawn.py, for the steps with `draw`."""
    if name not in DRAWN:
        sys.path.append(str(VIDEOS / name))                  # what it draws with may stand in files beside it
        spec = importlib.util.spec_from_file_location("drawn_" + name, VIDEOS / name / "drawn.py")
        DRAWN[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(DRAWN[name])
    return DRAWN[name]


def drawn(name, step, words, seconds):
    """The pictures of a drawn step: a function of the time in it. `words`: how long its words are."""
    paint = pen(name).picture
    return lambda t: paint(step, t, words, seconds)


def flows(name):
    """Whether one drawn step goes on where the last one ended (FLOWS in drawn.py), instead of a soft change between them."""
    return getattr(pen(name), "FLOWS", False)


DRAWN = {}


# --- The video ----------------------------------------------------------------------------------------------------

def minutes_said(seconds):
    n = max(1, round(seconds / 60))
    return "about %s" % ("a minute" if n == 1 else "%d minutes" % n)


class Painter:
    """One finished picture after another, into ffmpeg."""

    def __init__(self, story, take, pipe):
        self.story, self.take, self.pipe = story, take, pipe
        self.eye, self.bars, self.last, self.kept = (take.eye() if take else Eye()), {}, None, (None, None)
        self.fade, self.old, self.count = 0, None, 0
        self.desk = Desk((WIDE, PICTURE), font, SOFT, story.get("window", "SC Dashboard"))

    def keys_at(self, t):
        keys = []
        for mark in reversed(self.take.marks.get("key", []) if self.take else []):
            if mark["t"] <= t < mark["t"] + 1.5:
                keys.insert(0, mark["key"])
            elif mark["t"] < t - 1.5:
                break
        return tuple(keys)

    def bar_for(self, step, t=None, clock=""):
        want = (step["caption"], step["note"], self.keys_at(t) if t else (), clock)
        if want not in self.bars:
            self.bars[want] = bar(*want)
        return self.bars[want]

    def filmed(self, step, t, image, jump):
        if str(step.get("view")).startswith("desk"):
            return self.desk.draw(step["view"], image, self.take.last("warp", t)["v"])
        box = tuple(self.eye.look(view_box(self.take, step, t), jump))
        if self.kept[0] != (id(image), box):
            x, y, w, h = box
            self.kept = ((id(image), box), image.resize((WIDE, PICTURE), Image.BICUBIC, box=(x, y, min(x + w, image.width), min(y + h, image.height))), image)
        done = self.kept[1]
        at = self.take.mouse(t)
        if at:
            done = done.copy()
            k = WIDE / box[2]
            x, y = (at[0] - box[0]) * k, (at[1] - box[1]) * k
            click = self.take.last("click", t)
            if click and t - click["t"] < 0.55 and not step.get("fast"):
                circle = ring(t - click["t"])
                done.paste(circle, (round(x) - 75, round(y) - 75), circle)
            done.paste(POINTER, (round(x) - 3, round(y) - 3), POINTER)
        return done

    def put(self, picture, below, change=False):
        whole = Image.new("RGB", (WIDE, HIGH))
        whole.paste(picture, (0, 0))
        whole.paste(below, (0, PICTURE))
        if change and self.last:
            self.old, self.fade = self.last, 9
        if self.fade:
            whole = Image.blend(whole, self.old, self.fade / 10)
            self.fade -= 1
        self.last = whole
        self.pipe.write(whole.tobytes())
        self.count += 1


def cut(story, take, files, lengths, out, quick=False):
    """Writes the video, its subtitles and a picture of each step. Gives back each step's start and end."""
    out.mkdir(parents=True, exist_ok=True)
    pictures = out / "frames"
    pictures.mkdir(exist_ok=True)
    for old in pictures.glob("*.jpg"):
        old.unlink()
    silent = out / "picture.mp4"
    encode = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (WIDE, HIGH), "-r", str(FPS), "-i", "-",
              "-c:v", "libx264", "-preset", "veryfast" if quick else "slow", "-crf", "18", "-pix_fmt", "yuv420p",
              "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-vf", "scale=out_color_matrix=bt709:out_range=tv", str(silent)]
    times, before, on_desk, on_set = {}, "", False, None
    with subprocess.Popen(encode, stdin=subprocess.PIPE) as run:
        painter = Painter(story, take, run.stdin)
        for step in story["steps"]:
            begins = painter.count
            room = lengths[step["id"]] + step.get("pause", 0.35)
            total = max(1, math.ceil(room * FPS))
            kind = next(k for k in ("do", "picture", "card", "draw") if k in step)
            change = kind != before or kind != "do" and not (kind == "draw" and flows(out.name))
            if kind == "do":
                shown, jump = None, change
                start = take.steps[step["id"]][0]
                take.watch(step)
                change = change or str(step.get("view")).startswith("desk") != on_desk or step.get("set") != on_set or step["id"] in take.soft
                jump, on_set = change, step.get("set")
                on_desk = str(step.get("view")).startswith("desk")
                for a, b, speed in take.pieces(step, room):
                    for t, image in take.frames(a, b, speed):
                        clock = "%d:%02d" % divmod(int(t - start), 60) if step.get("fast") and story["film"] == "sandbox" else ""
                        shown = (t, image, clock)
                        painter.put(painter.filmed(step, t, image, jump), painter.bar_for(step, t, clock), change)
                        change = jump = False
                t, image, clock = shown
                while painter.count - begins < total:
                    t += 1 / FPS / 1000                  # the words are longer than the film: its last picture stays
                    painter.put(painter.filmed(step, t, image, False), painter.bar_for(step, t, clock))
            else:
                paint = drawn(out.name, step, lengths[step["id"]], total / FPS) if kind == "draw" else None
                picture = paint(0) if paint else card(story) if kind == "card" else still(step["picture"], step.get("part"))
                for n in range(total + (FPS if kind == "card" else 0)):
                    painter.put(paint(n / FPS) if paint else picture, painter.bar_for(step), change and n == 0)
            before = kind
            times[step["id"]] = (begins / FPS, painter.count / FPS)
            painter.last.save(pictures / ("%02d-%s.jpg" % (len(times), step["id"])), quality=90)
        run.stdin.close()
    if run.returncode:
        raise Wrong("ffmpeg could not write the pictures.")
    sound = out / "words.wav"
    say(files, times, sound)
    video = out / ("%s.mp4" % out.name)
    tool("ffmpeg", "-v", "error", "-y", "-i", silent, "-i", sound, "-c:v", "copy", "-af",
         "highpass=f=70,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=120,loudnorm=I=-15:TP=-1.5:LRA=9,aresample=48000",
         "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-map_metadata", "-1", video)
    silent.unlink()
    sound.unlink()
    return video, times


def say(files, times, target):
    """All the words in one sound file, each line at its step's start."""
    first = next(f for f in files.values() if f)
    with wave.open(str(first)) as one:
        rate = one.getframerate()
    with wave.open(str(target), "wb") as whole:
        whole.setnchannels(1)
        whole.setsampwidth(2)
        whole.setframerate(rate)
        for step, (a, b) in times.items():
            sound = b""
            if files[step]:
                with wave.open(str(files[step])) as one:
                    sound = one.readframes(one.getnframes())
            size = (round(b * rate) - round(a * rate)) * 2
            whole.writeframes(sound[:size].ljust(size, b"\0"))


def stamp(t, mark=","):
    ms = round(t * 1000)
    return "%02d:%02d:%02d%s%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, mark, ms % 1000)


def subtitles(story, times, lengths, said):
    """The spoken words as an .srt file, for YouTube's own subtitles."""
    lines, n = [], 0
    for step in story["steps"]:
        words, parts = said[step["id"]].split(), [[]]
        for word in words:
            if parts[-1] and (len(" ".join(parts[-1] + [word])) > 74 or parts[-1][-1][-1] in ".!?" and len(" ".join(parts[-1])) > 30):
                parts.append([])
            parts[-1].append(word)
        t, letters = times[step["id"]][0], sum(map(len, words)) or 1
        for part in filter(None, parts):
            n += 1
            long = lengths[step["id"]] * sum(map(len, part)) / letters
            text = " ".join(part)
            if len(text) > 40:
                half = min((abs(len(text) / 2 - i), i) for i, c in enumerate(text) if c == " ")[1]
                text = text[:half] + "\n" + text[half + 1:]
            lines += [str(n), "%s --> %s" % (stamp(t), stamp(t + long)), text, ""]
            t += long
    return "\n".join(lines)


def sheet(folder, target, wide=640):
    """All the steps' pictures on one."""
    files = sorted(folder.glob("*.jpg"))
    high, across = wide * 9 // 16, 4
    whole = Image.new("RGB", (across * wide, -(-len(files) // across) * high), BACK)
    for n, file in enumerate(files):
        whole.paste(Image.open(file).resize((wide - 8, high - 8), Image.LANCZOS), (n % across * wide + 4, n // across * high + 4))
    whole.save(target, quality=88)


def clip(video, times, parts, target, colors=128):
    """The front page's moving picture: some seconds of some steps, without sound."""
    cuts, names = [], ""
    for n, (step, seconds, *more) in enumerate(parts):
        a, b = times[step]
        a = a if more and more[0] == "start" else max(a, b - seconds)
        cuts.append("[0:v]trim=%.3f:%.3f,setpts=PTS-STARTPTS[v%d]" % (a, min(b, a + seconds), n))
        names += "[v%d]" % n
    graph = ";".join(cuts) + ";%sconcat=n=%d:v=1,fps=10,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=%d:stats_mode=diff[p];" \
        "[b][p]paletteuse=dither=none:diff_mode=rectangle" % (names, len(parts), colors)
    tool("ffmpeg", "-v", "error", "-y", "-i", video, "-filter_complex", graph, "-map_metadata", "-1", target)
