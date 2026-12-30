"""Puts the recorded app on the monitor of the rendered room.

comp.py ROOM APP OUT [K/N]: ROOM is a folder of frames or the video of them, APP
the recording of the monitor, K/N one part of the work out of N. The picture is laid on the glass where
path.py says the glass is, moment by moment while the shutter is open, as light
added to the glass's reflections. Then the lens blooms around what is bright.
"""
import os
import subprocess
import sys
from multiprocessing import Pool

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import path

W, H = 1920, 1080
FRAMES = list(path.frames())


def linear(v):
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def encode(v):
    v = np.clip(v, 0, 1)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


TABLE = linear(np.arange(256) / 255.0).astype(np.float32)


def quad(t):
    return np.array(path.corners(t, W, H), np.float32)


def lay(screen, t):
    """The monitor's picture as it falls on the frame at `t`, twice as fine and then halved."""
    q = quad(t)
    wide = np.linalg.norm(q[1] - q[0])
    src = screen
    while src.shape[1] > wide * 2.6:
        src = cv2.resize(src, (src.shape[1] // 2, src.shape[0] // 2), interpolation=cv2.INTER_AREA)
    h, w = src.shape[:2]
    m = cv2.getPerspectiveTransform(np.array([(0, 0), (w, 0), (w, h), (0, h)], np.float32) - 0.5, q * 2 - 0.5)
    big = cv2.warpPerspective(src, m, (W * 2, H * 2), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA)


def bloom(v, much):
    hot = np.maximum(v - 0.35, 0)
    small = cv2.resize(hot, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    glow = sum(k * cv2.GaussianBlur(small, (0, 0), s) for k, s in ((0.10, 2.0), (0.07, 7.0), (0.06, 22.0), (0.05, 60.0)))
    return v + much * cv2.resize(glow, (W, H), interpolation=cv2.INTER_LINEAR) * np.array([0.92, 0.95, 1.0], np.float32)


def compose(room, screen, f):
    """`room` in 16 bits and `screen` in 8, both BGR, to the finished frame in 16 bits."""
    base = linear(room.astype(np.float32) / 65535.0).astype(np.float32)
    light = TABLE[screen]
    first, last = path.open_shutter(f, 2)
    streak = 2 * np.abs(np.clip(quad(last), -W, 2 * W) - np.clip(quad(first), -W, 2 * W)).max()
    times = path.open_shutter(f, max(1, min(24, round(streak / 1.5))))
    picture = sum(lay(light, t) for t in times) / len(times)
    near = path.arrival(f / path.FPS)
    if near > 0:
        base *= 1 - near * lay(np.ones((270, 480, 3), np.float32), f / path.FPS)
    out = encode(bloom(base + picture * (0.94 + 0.06 * near), 1 - near))
    grain = np.random.default_rng(f).normal(0, 1.0 / 255 / 3, (H, W, 1))
    return (np.clip(out + grain, 0, 1) * 65535 + 0.5).astype(np.uint16)


def reader(video, first, count, w, h, fmt, size):
    """`count` frames of a video from its frame `first`."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, first - 0.5) / path.FPS:.6f}", "-i", video, "-frames:v", str(count), "-f", "rawvideo",
                          "-vf", "scale=in_color_matrix=bt709:in_range=tv:flags=accurate_rnd+full_chroma_int", "-pix_fmt", fmt, "-"], stdout=subprocess.PIPE)
    for _ in range(count):
        data = p.stdout.read(w * h * 3 * size)
        if len(data) < w * h * 3 * size:
            raise SystemExit(f"{video} ends before frame {first + count}")
        yield np.frombuffer(data, np.uint8 if size == 1 else np.uint16).reshape(h, w, 3)
    p.stdout.close()
    p.wait()


def rooms(room, i, count):
    if os.path.isdir(room):
        for f in FRAMES[i:i + count]:
            yield cv2.imread(os.path.join(room, f"{f:04d}.png"), cv2.IMREAD_UNCHANGED)
    else:
        yield from reader(room, i, count, W, H, "bgr48le", 2)


def piece(job):
    """One run of frames that follow each other in the film, as a video of its own."""
    room, app, out, i, count = job
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr48le", "-s", f"{W}x{H}", "-r", str(path.FPS), "-i", "-",
                            "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int", "-pix_fmt", "yuv444p10le", "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-g", "30",
                            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", out], stdin=subprocess.PIPE)
    screens = reader(app, FRAMES[i], count, 3840, 2160, "bgr24", 1)
    for k, (r, s) in enumerate(zip(rooms(room, i, count), screens)):
        enc.stdin.write(compose(r, s, FRAMES[i + k]).tobytes())
    enc.stdin.close()
    if enc.wait():
        raise SystemExit(out)
    return out


def main():
    cv2.setNumThreads(1)
    room, app, out = sys.argv[1:4]
    jobs, i = [], 0
    while i < len(FRAMES):
        n = 1
        while n < 24 and i + n < len(FRAMES) and FRAMES[i + n] == FRAMES[i] + n:
            n += 1
        jobs.append((room, app, f"{out}.{len(jobs):03d}.mp4", i, n))
        i += n
    if len(sys.argv) > 4:
        k, n = map(int, sys.argv[4].split("/"))
        jobs = jobs[len(jobs) * (k - 1) // n:len(jobs) * k // n]
    with Pool(int(os.environ.get("JOBS", os.cpu_count()))) as pool:
        parts = pool.map(piece, jobs, 1)
    with open(out + ".txt", "w") as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", out + ".txt", "-c", "copy", out], check=True)
    for p in parts + [out + ".txt"]:
        os.remove(p)


if __name__ == "__main__":
    main()
