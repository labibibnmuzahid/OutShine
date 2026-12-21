"""Image fingerprinting: exact digests and perceptual hashes.

Implemented hashes (64-bit; pHash and RPF also in a 256-bit variant):

* aHash  - 8x8 grey thumbnail thresholded at its mean (Krawetz, 2011).
* dHash  - sign of horizontal gradients on a 9x8 thumbnail (Krawetz, 2013).
* pHash  - sign of the 8x8 lowest DCT-II coefficients of a 32x32 thumbnail
           relative to their median (Zauner, 2010; the widely used
           ``imagehash`` formulation).
* RPF    - OutShine's *robust perceptual fingerprint*: the global pHash,
           the pHash of the mirror image, and pHashes of eleven sub-regions
           (a 90 % central crop, a 3x3 grid of 80 % crops and a 60 %
           central crop) computed on a 256-pixel thumbnail.  Matching is
           symmetric: the query's global/mirror hashes are compared with
           every stored region (the query is a crop of a registered work),
           and the query's regions are compared with the stored global hash
           (the registered work was framed, padded or screenshotted).  The
           minimum Hamming distance is used.  This restores robustness to
           cropping, framing and mirroring, which defeat a single pHash.

``digest_canonical`` hashes the decoded RGB pixel array, so it survives
metadata stripping and lossless re-encoding but not lossy compression.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import List

import numpy as np
from PIL import Image, ImageOps
from scipy.fft import dct

from .hashing import sha256

_RESAMPLE = Image.Resampling.LANCZOS


def hamming64(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def _bits_to_int(bits: np.ndarray) -> int:
    out = 0
    for i, b in enumerate(bits.ravel()):
        if b:
            out |= 1 << i
    return out


def _grey(img: Image.Image, size: tuple[int, int]) -> np.ndarray:
    return np.asarray(img.convert("L").resize(size, _RESAMPLE), dtype=np.float64)


def ahash(img: Image.Image) -> int:
    px = _grey(img, (8, 8))
    return _bits_to_int(px > px.mean())


def dhash(img: Image.Image) -> int:
    px = _grey(img, (9, 8))
    return _bits_to_int(px[:, 1:] > px[:, :-1])


def phash(img: Image.Image, size: int = 8) -> int:
    """pHash with ``size*size`` bits (64-bit by default, 256-bit for size=16)."""
    px = _grey(img, (4 * size, 4 * size))
    coeffs = dct(dct(px, axis=0, norm="ortho"), axis=1, norm="ortho")
    low = coeffs[:size, :size]
    return _bits_to_int(low > np.median(low))


def _crop_frac(img: Image.Image, x0: float, y0: float, x1: float, y1: float) -> Image.Image:
    w, h = img.size
    return img.crop((int(round(x0 * w)), int(round(y0 * h)),
                     int(round(x1 * w)), int(round(y1 * h))))


def region_crops(img: Image.Image) -> List[Image.Image]:
    """Eleven overlapping sub-regions (fractions of width/height)."""
    crops = [_crop_frac(img, 0.05, 0.05, 0.95, 0.95)]            # 90 % centre
    for oy in (0.0, 0.1, 0.2):                                   # 3x3 grid of 80 % crops
        for ox in (0.0, 0.1, 0.2):
            crops.append(_crop_frac(img, ox, oy, ox + 0.8, oy + 0.8))
    crops.append(_crop_frac(img, 0.2, 0.2, 0.8, 0.8))            # 60 % centre
    return crops


@dataclass
class ImageFingerprint:
    digest_raw: bytes
    digest_canonical: bytes
    ahash: int
    dhash: int
    phash: int
    phash_mirror: int
    region_phashes: List[int] = field(default_factory=list)
    phash256: int = 0
    phash256_mirror: int = 0
    region_phashes256: List[int] = field(default_factory=list)


class ImageFingerprinter:
    def __init__(self, thumb: int = 256):
        self.thumb = thumb

    @staticmethod
    def load(data: bytes) -> Image.Image:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
        return img.convert("RGB")

    def fingerprint(self, data: bytes) -> ImageFingerprint:
        img = self.load(data)
        canon = sha256(img.size[0].to_bytes(4, "big") + img.size[1].to_bytes(4, "big")
                       + np.asarray(img, dtype=np.uint8).tobytes())
        small = img.copy()
        small.thumbnail((self.thumb, self.thumb), _RESAMPLE)
        crops = region_crops(small)
        mirror = ImageOps.mirror(img)
        return ImageFingerprint(
            digest_raw=sha256(data),
            digest_canonical=canon,
            ahash=ahash(img), dhash=dhash(img), phash=phash(img),
            phash_mirror=phash(mirror),
            region_phashes=[phash(r) for r in crops],
            phash256=phash(img, 16), phash256_mirror=phash(mirror, 16),
            region_phashes256=[phash(r, 16) for r in crops],
        )

    @staticmethod
    def rpf_distance(query: ImageFingerprint, ref: ImageFingerprint, symmetric: bool = True) -> int:
        """Minimum Hamming distance used by the OutShine RPF matcher."""
        stored = [ref.phash] + list(ref.region_phashes)
        qs = (query.phash, query.phash_mirror)
        d = min(hamming64(q, s) for q in qs for s in stored)
        if symmetric:
            d = min(d, min(hamming64(q, ref.phash) for q in query.region_phashes))
        return d

    @staticmethod
    def rpf256_distance(query: ImageFingerprint, ref: ImageFingerprint, symmetric: bool = True) -> int:
        """RPF-256: the same matcher on 256-bit pHashes (16x16 DCT of a 64x64 image).

        This is the image detector evaluated in the paper; the experiment
        script ``exp1_image.py`` computes the same distance in vectorized form.
        """
        stored = [ref.phash256] + list(ref.region_phashes256)
        qs = (query.phash256, query.phash256_mirror)
        d = min((q ^ s).bit_count() for q in qs for s in stored)
        if symmetric:
            d = min(d, min((q ^ ref.phash256).bit_count() for q in query.region_phashes256))
        return d
