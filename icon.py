"""Ikonka: gwiazdki Lumi."""
import os
import subprocess

from PIL import Image, ImageDraw, ImageFilter

from config import DATA

HERE = os.path.dirname(os.path.abspath(__file__))


def stars(size=1024):
    """Te same trzy gwiazdki co w pasku Lumi."""
    unit = size / 54
    shape = Image.new("L", (size, size))
    draw = ImageDraw.Draw(shape)
    for x, y, r in ((22, 29, 20), (41, 13, 10), (39, 44, 7)):
        points = []
        corners = ((0, -r), (r, 0), (0, r), (-r, 0), (0, -r))
        for (ax, ay), (bx, by) in zip(corners, corners[1:]):
            for i in range(30):  # ten sam luk co quadTo przez srodek
                t = i / 30
                points.append(((x + ax * (1 - t) ** 2 + bx * t ** 2) * unit, (y + ay * (1 - t) ** 2 + by * t ** 2) * unit))
        draw.polygon(points, fill=255)
    colors = Image.new("RGB", (256, 256))
    paint = ImageDraw.Draw(colors)
    stops = ((255, 241, 214), (255, 159, 208), (230, 184, 119))
    for k in range(511):
        f = k / 510 * 2
        i = min(int(f), 1)
        color = tuple(int(u + (v - u) * (f - i)) for u, v in zip(stops[i], stops[i + 1]))
        paint.line((k, 0, k - 255, 255), fill=color)
    image = colors.resize((size, size)).convert("RGBA")
    image.putalpha(shape)
    return image.resize((256, 256), Image.LANCZOS)


def logo():
    """Ciemne tlo, poswiata, orbita i gwiazdki."""
    size = 1024
    image = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(image)
    for y in range(size):
        f = y / size
        draw.line((0, y, size, y), fill=(int(48 - 30 * f), int(14 - 9 * f), int(52 - 34 * f), 255))

    def add(paint, blur):
        nonlocal image
        part = Image.new("RGBA", (size, size))
        paint(ImageDraw.Draw(part))
        image = Image.alpha_composite(image, part.filter(ImageFilter.GaussianBlur(blur)))

    add(lambda d: d.ellipse((190, 210, 800, 820), fill=(255, 60, 160, 110)), 130)
    add(lambda d: d.ellipse((560, 80, 980, 500), fill=(150, 90, 255, 80)), 120)
    add(lambda d: d.arc((100, 300, 924, 740), 15, 215, fill=(246, 210, 154, 150), width=9), 1)
    add(lambda d: d.arc((140, 250, 884, 790), 200, 330, fill=(255, 150, 210, 110), width=6), 1)
    for x, y, r in ((190, 230, 11), (850, 720, 14), (300, 840, 7), (780, 160, 6)):
        add(lambda d: d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 225, 240, 230)), 2)
    sparkle = stars().resize((700, 700), Image.LANCZOS)
    glow = Image.new("RGBA", (size, size))
    glow.paste(sparkle, (162, 162), sparkle)
    image = Image.alpha_composite(image, glow.filter(ImageFilter.GaussianBlur(28)))
    image = Image.alpha_composite(image, glow)
    mask = Image.new("L", (size, size))
    ImageDraw.Draw(mask).rounded_rectangle((8, 8, size - 8, size - 8), radius=230, fill=255)
    image.putalpha(mask)
    add(lambda d: d.rounded_rectangle((14, 14, size - 14, size - 14), radius=224, outline=(255, 130, 200, 190), width=10), 1)
    return image.resize((256, 256), Image.LANCZOS)


def save_to(folder):
    png, ico = os.path.join(folder, "lumi.png"), os.path.join(folder, "lumi.ico")
    image = logo()
    image.save(png)
    image.save(ico)
    return png


def install():
    return save_to(DATA)


if __name__ == "__main__":
    save_to(HERE)
