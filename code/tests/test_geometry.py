"""Geometric verification of images (needs opencv-python-headless and faiss-cpu; skipped without them)."""

import io
import os
import sys

import numpy as np
import pytest

pytest.importorskip("cv2")
pytest.importorskip("faiss")
from PIL import Image, ImageDraw  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from outshine.fingerprint.geometry import GeometricVerifier  # noqa: E402


def picture(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", (480, 360), tuple(int(x) for x in rng.integers(0, 255, 3)))
    d = ImageDraw.Draw(img)
    for _ in range(90):
        x, y, w, h = rng.integers(0, 440), rng.integers(0, 320), rng.integers(8, 90), rng.integers(8, 70)
        shape = d.ellipse if rng.random() < 0.5 else d.rectangle
        shape((int(x), int(y), int(x + w), int(y + h)), fill=tuple(int(v) for v in rng.integers(0, 255, 3)))
    return img


def jpeg(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, "JPEG", quality=85)
    return b.getvalue()


def test_rotated_and_cropped_copies_are_attributed():
    registered = [picture(s) for s in range(12)]
    G = GeometricVerifier()
    G.build([G.features(jpeg(p)) for p in registered])
    unrelated = max(G.best(G.features(jpeg(picture(100 + s))), np.arange(12))[0] for s in range(4))
    for i, p in enumerate(registered[:4]):
        for attack in (p.rotate(17, resample=Image.Resampling.BICUBIC), p.crop((130, 90, 440, 330)), p.resize((300, 225)).rotate(-40)):
            n, best = G.best(G.features(jpeg(attack)), np.arange(12))
            assert best == i and n > 2 * unrelated, (i, n, unrelated)
