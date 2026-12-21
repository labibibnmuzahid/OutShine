"""Image attacks (Copydays / DISC-2021 style) and a synthetic UI-design generator."""

from __future__ import annotations

import colorsys
import io
import random

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps


def to_jpeg(img: Image.Image, q: int = 92) -> bytes:
    b = io.BytesIO()
    img.convert("RGB").save(b, "JPEG", quality=q)
    return b.getvalue()


def to_png(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, "PNG", optimize=False)
    return b.getvalue()


def _hue_rotate(img: Image.Image, shift: float) -> Image.Image:
    hsv = np.asarray(img.convert("HSV"), dtype=np.int16).copy()
    hsv[..., 0] = (hsv[..., 0] + int(shift * 255)) % 256
    return Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB")


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def watermark(img: Image.Image, rng: random.Random) -> Image.Image:
    base = img.convert("RGBA")
    over = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    w, h = base.size
    f = _font(max(12, h // 9))
    d.text((int(0.06 * w), int(0.42 * h)), "(c) my portfolio", font=f, fill=(255, 255, 255, 140))
    d.rectangle([int(0.78 * w), int(0.82 * h), int(0.96 * w), int(0.95 * h)], fill=(30, 30, 30, 160))
    return Image.alpha_composite(base, over).convert("RGB")


def crop_frac(img: Image.Image, keep: float, rng: random.Random | None = None, centred: bool = True) -> Image.Image:
    w, h = img.size
    cw, ch = int(round(keep * w)), int(round(keep * h))
    if centred:
        x0, y0 = (w - cw) // 2, (h - ch) // 2
    else:
        x0, y0 = rng.randint(0, w - cw), rng.randint(0, h - ch)
    return img.crop((x0, y0, x0 + cw, y0 + ch))


TRANSFORMS = ["I0_exact", "I1_jpeg90", "I2_jpeg50", "I3_resize50", "I4_resize200", "I5_crop10",
              "I6_crop20_off", "I7_rotate5", "I8_bright_contrast", "I9_hue", "I10_gray", "I11_noise",
              "I12_watermark", "I13_mirror", "I14_screenshot", "I15_combo"]


def apply(name: str, data: bytes, rng: random.Random) -> bytes:
    if name == "I0_exact":
        return data
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    w, h = img.size
    if name == "I1_jpeg90":
        return to_jpeg(img, 90)
    if name == "I2_jpeg50":
        return to_jpeg(img, 50)
    if name == "I3_resize50":
        return to_jpeg(img.resize((max(8, w // 2), max(8, h // 2)), Image.Resampling.BILINEAR))
    if name == "I4_resize200":
        return to_jpeg(img.resize((w * 2, h * 2), Image.Resampling.BICUBIC))
    if name == "I5_crop10":
        return to_jpeg(crop_frac(img, 0.90))
    if name == "I6_crop20_off":
        return to_jpeg(crop_frac(img, 0.80, rng, centred=False))
    if name == "I7_rotate5":
        return to_jpeg(img.rotate(rng.choice([-5, 5]), resample=Image.Resampling.BICUBIC, fillcolor=(0, 0, 0)))
    if name == "I8_bright_contrast":
        return to_jpeg(ImageEnhance.Contrast(ImageEnhance.Brightness(img).enhance(1.3)).enhance(1.2))
    if name == "I9_hue":
        return to_jpeg(_hue_rotate(img, 0.08))
    if name == "I10_gray":
        return to_jpeg(ImageOps.grayscale(img).convert("RGB"))
    if name == "I11_noise":
        arr = np.asarray(img, dtype=np.float64)
        nrng = np.random.default_rng(rng.randint(0, 2**31))
        arr = np.clip(arr + nrng.normal(0, 12, arr.shape), 0, 255).astype(np.uint8)
        return to_jpeg(Image.fromarray(arr))
    if name == "I12_watermark":
        return to_jpeg(watermark(img, rng))
    if name == "I13_mirror":
        return to_jpeg(ImageOps.mirror(img))
    if name == "I14_screenshot":
        pad = int(0.08 * max(w, h))
        framed = ImageOps.expand(img, border=pad, fill=(236, 236, 236))
        fw, fh = framed.size
        return to_jpeg(framed.resize((int(fw * 0.8), int(fh * 0.8)), Image.Resampling.BILINEAR), 80)
    if name == "I15_combo":
        x = crop_frac(img, 0.90)
        x = x.resize((int(x.size[0] * 0.75), int(x.size[1] * 0.75)), Image.Resampling.BILINEAR)
        return to_jpeg(ImageEnhance.Brightness(x).enhance(1.15), 70)
    raise KeyError(name)


# ------------------------------------------------------------- synthetic designs
_LEX = ("design portfolio project mobile banking app dashboard analytics travel booking "
        "food delivery fitness tracker learning platform crypto wallet health clinic "
        "smart home music player weather finance shop checkout profile settings").split()


def _palette(rng: random.Random):
    h = rng.random()
    s = rng.uniform(0.35, 0.85)

    def c(hh, ss, vv):
        r, g, b = colorsys.hsv_to_rgb(hh % 1.0, min(1, ss), min(1, vv))
        return (int(r * 255), int(g * 255), int(b * 255))
    return {"bg": c(h, s * 0.15, rng.uniform(0.92, 1.0)) if rng.random() < 0.6 else c(h, s, 0.18),
            "primary": c(h, s, 0.85), "accent": c(h + rng.choice([0.33, 0.5, 0.08]), s, 0.9),
            "text": c(h, 0.2, 0.15), "muted": c(h, 0.1, 0.75), "card": c(h, s * 0.1, 0.98)}


def synthetic_design(seed: int) -> Image.Image:
    """A random UI / landing-page mock-up standing in for a design portfolio item."""
    rng = random.Random(seed)
    W, H = rng.choice([(1200, 800), (1080, 1080), (900, 1200), (1280, 720)])
    p = _palette(rng)
    img = Image.new("RGB", (W, H), p["bg"])
    d = ImageDraw.Draw(img)
    # header
    hh = int(H * rng.uniform(0.07, 0.11))
    if rng.random() < 0.6:
        d.rectangle([0, 0, W, hh], fill=p["primary"])
    d.ellipse([int(0.03 * W), int(0.2 * hh), int(0.03 * W) + int(0.6 * hh), int(0.8 * hh)], fill=p["accent"])
    for i in range(rng.randint(3, 5)):
        x = int(W * (0.45 + 0.1 * i))
        d.rounded_rectangle([x, int(0.4 * hh), x + int(0.07 * W), int(0.55 * hh)], 4, fill=p["muted"])
    # hero
    y = hh + int(H * 0.06)
    d.text((int(0.06 * W), y), " ".join(rng.sample(_LEX, 3)).title(), font=_font(int(H * 0.06)), fill=p["text"])
    y += int(H * 0.1)
    for _ in range(rng.randint(2, 3)):
        d.rounded_rectangle([int(0.06 * W), y, int(0.06 * W) + int(W * rng.uniform(0.3, 0.5)), y + int(H * 0.018)],
                            6, fill=p["muted"])
        y += int(H * 0.035)
    d.rounded_rectangle([int(0.06 * W), y + 10, int(0.06 * W) + int(0.16 * W), y + 10 + int(H * 0.06)], 12,
                        fill=p["accent"])
    # hero illustration
    cx, cy, r = int(W * 0.75), int(hh + H * 0.2), int(min(W, H) * rng.uniform(0.1, 0.16))
    for k in range(rng.randint(2, 4)):
        rr = int(r * (1 - 0.25 * k))
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=p["primary"] if k % 2 == 0 else p["accent"])
    # card grid
    cols, rows = rng.randint(2, 4), rng.randint(1, 2)
    top = int(H * 0.52)
    gw = (W - int(0.12 * W)) // cols
    gh = (H - top - int(0.08 * H)) // rows
    for rr_ in range(rows):
        for cc in range(cols):
            x0 = int(0.06 * W) + cc * gw + 8
            y0 = top + rr_ * gh + 8
            d.rounded_rectangle([x0, y0, x0 + gw - 16, y0 + gh - 16], 14, fill=p["card"], outline=p["muted"])
            d.rounded_rectangle([x0 + 12, y0 + 12, x0 + gw - 28, y0 + int(0.55 * gh)], 10,
                                fill=p["primary"] if (rr_ + cc) % 2 else p["accent"])
            d.text((x0 + 14, y0 + int(0.6 * gh)), rng.choice(_LEX).title(), font=_font(max(10, int(gh * 0.09))),
                   fill=p["text"])
            d.rounded_rectangle([x0 + 14, y0 + int(0.78 * gh), x0 + int(0.6 * gw), y0 + int(0.82 * gh)], 4,
                                fill=p["muted"])
    return img
