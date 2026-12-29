"""The drawn desk of a page's film: a screen with "your game", which is only stars here, and the filmed page beside it."""
import random

from PIL import Image, ImageDraw, ImageFilter

GROUND, FRAME, EDGE = (15, 20, 29), (34, 42, 54), (70, 84, 102)
# Where the two screens stand, for each `view`: the game's and the page's, as x, y, w, h.
PLACES = {
    "desk-tall": ((96, 118, 1190, 669), (1372, 24, 480, 853)),
    "desk-wide": ((56, 206, 820, 461), (932, 162, 932, 524)),
    "desk-window": ((190, 26, 1540, 852), (690, 250, 1000, 563)),
}
CHANGES = 24                             # pictures from one place to the next


class Desk:
    def __init__(self, size, font, soft, title="SC Dashboard"):
        self.size, self.font, self.soft, self.title = size, font, soft, title
        chance = random.Random(4)
        self.stars = [[chance.uniform(-1, 1), chance.uniform(-1, 1), chance.random()] for _ in range(420)]
        self.speed, self.view, self.since = 0.2, None, CHANGES
        self.old, self.now, self.shown, self.kept = None, None, None, {}
        self.ball = None

    def draw(self, view, page, speed):
        """One picture. `page`: the filmed page; `speed`: how fast the stars go by, 1 for a jump."""
        if view != self.view:
            self.old, self.since = (self.now, self.shown) if self.view else None, 0
            self.view = view
        part = min(1.0, self.since / CHANGES) if self.old else 1.0
        self.since += 1
        soft = part * part * (3 - 2 * part)
        places = [tuple(round(a + (b - a) * soft) for a, b in zip(*pair)) for pair in zip(self.old[0], PLACES[view])] if part < 1 else list(PLACES[view])
        self.now = places
        window = view == "desk-window"
        picture = self.ground(tuple(places), window, part == 1).copy()
        picture.paste(self.space(places[0][2], places[0][3], speed), places[0][:2])
        x, y, w, h = places[1]
        if window and part > 0.5:
            self.window(picture, x, y, w, h)
        shown = self.fit(page, w, h)
        if part < 1 and self.old[1] is not None and self.old[1] is not page:
            shown = Image.blend(self.fit(self.old[1], w, h), shown, soft)
        picture.paste(shown, (x, y))
        self.shown = page
        return picture

    def fit(self, page, w, h):
        key = (id(page), w, h)
        if key not in self.kept:
            if len(self.kept) > 3:
                self.kept.clear()
            self.kept[key] = (page.resize((w, h), Image.LANCZOS), page)
        return self.kept[key][0]

    def ground(self, places, window, keep):
        """The wall, and each screen with its foot; drawn twice as large, for smooth edges."""
        key = (places, window)
        if key in self.kept:
            return self.kept[key]
        image = Image.new("RGB", (self.size[0] * 2, self.size[1] * 2), GROUND)
        draw = ImageDraw.Draw(image)
        for x, y, w, h in places[:1] if window else places:
            x, y, w, h = x * 2, y * 2, w * 2, h * 2
            middle, foot = x + w // 2, y + h
            draw.polygon([(middle - 70, foot), (middle + 70, foot), (middle + 100, foot + 110), (middle - 100, foot + 110)], fill=FRAME)
            draw.rounded_rectangle([middle - 260, foot + 104, middle + 260, foot + 124], 10, fill=EDGE)
            draw.rounded_rectangle([x - 26, y - 26, x + w + 26, y + h + 26], 26, fill=FRAME, outline=EDGE, width=4)
        image = image.resize(self.size, Image.LANCZOS)
        if keep:
            self.kept[key] = image
        return image

    def window(self, picture, x, y, w, h):
        draw = ImageDraw.Draw(picture)
        draw.rectangle([x - 2, y - 36, x + w + 1, y + h + 1], fill=(43, 50, 60), outline=EDGE, width=2)
        draw.text((x + 14, y - 17), self.title, font=self.font(20, False), fill=(214, 224, 234), anchor="lm")
        for n, mark in enumerate(("\u2013", "\u25a1", "\u00d7")):
            draw.text((x + w - 104 + n * 40, y - 18), mark, font=self.font(24, False), fill=(214, 224, 234), anchor="mm")

    def space(self, w, h, speed):
        """Stars that come at you: points in a cruise, lines in a jump."""
        ball = self.planet()
        self.speed += (speed - self.speed) * 0.06
        sky = Image.new("RGB", (w, h), (3, 5, 11))
        near = max(0.0, 1 - self.speed * 1.4)
        if near > 0.02:
            sky.paste(ball, (round(-140 - (1 - near) * 700), round(h * 0.5)), ball.getchannel("A").point(lambda a: round(a * near)))
        draw = ImageDraw.Draw(sky)
        fast = self.speed * self.speed
        for star in self.stars:
            star[2] -= 0.0012 + 0.02 * fast
            if star[2] <= 0.03:
                star[2] = 1.0
            far = star[2] + 0.004 + 0.1 * fast
            a, b = ((w / 2 + star[0] * w * 0.3 / z, h / 2 + star[1] * w * 0.3 / z) for z in (star[2], far))
            light = min(1.0, 1.25 - star[2])
            color = tuple(round(c * light) for c in (190, 215, 255))
            if self.speed > 0.35:
                draw.line([a, b], fill=color, width=1 + round(2 * light * self.speed))
            else:
                r = 0.6 + 1.5 * light
                draw.ellipse([a[0] - r, a[1] - r, a[0] + r, a[1] + r], fill=color)
        draw.text((26, h - 34), "Your game", font=self.font(30), fill=self.soft, anchor="lm")
        return sky

    def planet(self):
        if self.ball is None:
            size = 640
            ball = Image.new("L", (size, size), 0)
            ImageDraw.Draw(ball).ellipse([40, 40, size - 40, size - 40], fill=255)
            shade = Image.new("L", (size, size), 0)
            ImageDraw.Draw(shade).ellipse([130, -60, size + 160, size - 110], fill=255)
            shade = shade.filter(ImageFilter.GaussianBlur(70))
            color = Image.composite(Image.new("RGB", (size, size), (116, 150, 190)), Image.new("RGB", (size, size), (14, 22, 36)), shade)
            color.putalpha(ball.filter(ImageFilter.GaussianBlur(3)))
            self.ball = color
        return self.ball
