"""Puts the shadow of the app's window on the wallpaper: shadow.py WALLPAPER_DIR OUT_DIR"""
import os
import sys

import cv2
import numpy as np

K = 8
X, Y, W, H, R = 64 * K, 33 * K, 352 * K, 204 * K, 8 * K


def window(dy=0, grow=0):
    a = np.zeros((2160, 3840), np.float32)
    x0, y0, x1, y1, r = X - grow, Y + dy - grow, X + W + grow, Y + H + dy + grow, R + grow
    cv2.rectangle(a, (x0 + r, y0), (x1 - r, y1), 1, -1)
    cv2.rectangle(a, (x0, y0 + r), (x1, y1 - r), 1, -1)
    for p in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(a, p, r, 1, -1, cv2.LINE_AA)
    return a


def blur(a, s):
    small = cv2.resize(a, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(small, (0, 0), s * K / 4), (3840, 2160), interpolation=cv2.INTER_CUBIC)


for name, dim, deep in (("wall-light", 1.0, 0.42), ("wall-dark", 0.72, 0.62)):
    im = cv2.imread(os.path.join(sys.argv[1], name + ".png")).astype(np.float32) * dim
    shade = 1 - deep * np.clip(blur(window(11 * K), 13), 0, 1)
    shade *= 1 - 0.30 * np.clip(blur(window(2 * K), 2.2), 0, 1)
    shade *= 1 - 0.16 * window(0, 3)
    cv2.imwrite(os.path.join(sys.argv[2], name + ".jpg"), np.clip(im * shade[..., None] + 0.5, 0, 255).astype(np.uint8),
                [cv2.IMWRITE_JPEG_QUALITY, 93, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
