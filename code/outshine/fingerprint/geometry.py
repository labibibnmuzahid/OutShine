"""Geometric verification of image copies with local features.

Perceptual hashes compare images in a fixed frame, so they fail when a copy is
rotated or cropped off centre.  This second stage extracts SIFT keypoints from
a thumbnail, finds registered images that share many descriptors through an
approximate nearest-neighbour index, and verifies the best candidates: the
score is the number of matches consistent with one similarity transform
(translation, rotation, scale) estimated with RANSAC.

Requires opencv-python-headless and faiss-cpu.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps


@dataclass
class LocalFeatures:
    xy: np.ndarray            # (n, 2) keypoint positions in the thumbnail
    desc: np.ndarray          # (n, 128) RootSIFT descriptors, float32


class GeometricVerifier:
    def __init__(self, side: int = 320, n_features: int = 256, n_lists: int = 256, probes: int = 16,
                 candidates: int = 10, ratio: float = 0.85, tolerance: float = 4.0):
        import cv2
        import faiss
        self.cv2, self.faiss = cv2, faiss
        self.side, self.candidates, self.ratio, self.tol = side, candidates, ratio, tolerance
        self.n_lists, self.probes = n_lists, probes
        self.sift = cv2.SIFT_create(nfeatures=n_features, contrastThreshold=0.02)
        self.items: list[LocalFeatures] = []

    def features(self, data: bytes) -> LocalFeatures:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("L")
        s = self.side / max(img.size)
        img = img.resize((max(16, round(img.width * s)), max(16, round(img.height * s))), Image.Resampling.LANCZOS)
        kp, d = self.sift.detectAndCompute(np.asarray(img), None)
        if d is None:
            return LocalFeatures(np.zeros((0, 2), np.float32), np.zeros((0, 128), np.float32))
        d = np.sqrt(d / np.maximum(d.sum(axis=1, keepdims=True), 1e-9))          # RootSIFT
        return LocalFeatures(np.array([k.pt for k in kp], np.float32), d.astype(np.float32))

    def build(self, items: list[LocalFeatures]) -> None:
        self.items = items
        x = np.concatenate([i.desc for i in items])
        self.own = np.repeat(np.arange(len(items)), [len(i.desc) for i in items])
        quant = self.faiss.IndexFlatL2(128)
        self.index = self.faiss.IndexIVFScalarQuantizer(quant, 128, self.n_lists, self.faiss.ScalarQuantizer.QT_8bit)
        self.index.train(x)
        self.index.add(x)
        self.index.nprobe = self.probes

    def shortlist(self, q: LocalFeatures, k: int = 8) -> np.ndarray:
        """Registered images that collect the most descriptor votes (a descriptor votes once per image)."""
        if len(q.desc) == 0:
            return np.zeros(0, int)
        dist, idx = self.index.search(q.desc, k)
        votes = np.zeros(len(self.items))
        w = np.maximum(dist[:, -1:] - dist, 0.0)                                  # weight by distinctiveness
        for row, wr in zip(idx, w):
            ok = row >= 0
            own, first = np.unique(self.own[row[ok]], return_index=True)
            votes[own] += wr[ok][first]
        top = np.argsort(-votes)[: self.candidates]
        return top[votes[top] > 0]

    def inliers(self, q: LocalFeatures, r: LocalFeatures) -> int:
        """Matches consistent with one similarity transform between query and registered image."""
        if len(q.desc) < 4 or len(r.desc) < 4:
            return 0
        sim = q.desc @ r.desc.T                                                   # RootSIFT vectors have unit length
        best = sim.argmax(axis=1)
        s = np.partition(sim, -2, axis=1)[:, -2:]
        d1, d2 = np.sqrt(np.maximum(2 - 2 * s[:, 1], 0)), np.sqrt(np.maximum(2 - 2 * s[:, 0], 0))
        i = np.flatnonzero((d1 < self.ratio * d2) & (sim.argmax(axis=0)[best] == np.arange(len(best))))
        if len(i) < 4:
            return 0
        self.cv2.setRNGSeed(1)
        m, mask = self.cv2.estimateAffinePartial2D(q.xy[i], r.xy[best[i]], method=self.cv2.RANSAC,
                                                   ransacReprojThreshold=self.tol, maxIters=1000, confidence=0.995)
        if m is None:
            return 0
        scale = float(np.hypot(m[0, 0], m[1, 0]))
        if not 0.2 <= scale <= 5.0:                                               # degenerate collapse
            return 0
        return int(len(np.unique(r.xy[best[i]][mask.ravel() == 1].round(), axis=0)))

    def best(self, q: LocalFeatures, extra: np.ndarray | None = None) -> tuple[int, int]:
        """(inliers, registered image) of the best verified candidate; ``extra`` adds candidates of other stages."""
        cand = self.shortlist(q)
        if extra is not None:
            cand = np.unique(np.concatenate([cand, extra]))
        if len(cand) == 0:
            return 0, -1
        n = [self.inliers(q, self.items[c]) for c in cand]
        j = int(np.argmax(n))
        return n[j], int(cand[j])
