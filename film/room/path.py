"""When things happen in the film, and where its camera is.

The room (room.py), the picture on the monitor (comp.py) and the close views
(film/ovel_night) all follow this file. Times are seconds at 120 BPM. The
monitor shows 480 by 270 units; an Eye is the unit in the middle of the frame
and the scale at which the whole monitor fills it at 1.
"""
import math
import struct
import sys

FPS = 60
FLAT, FLAT_FOR = 2.2, 0.1        # the room melts into the close views
CUT_DARK = 7.8
CUT_DESK = 12.0
AGAIN = 13.25                    # the task is put off once more
CUT_END = 14.0
END = 17.0

DARK = 7.5                       # Enter: the dark theme, then the lamp
LAMP_OFF = 8.0
NIGHT = 9.5                      # the hours start to fly
DAWN = 11.7
MUGS = (10.0, 10.5, 11.0, 11.5)

LENS, SENSOR = 35.0, 36.0
SCREEN_W, SCREEN_H = 0.60, 0.3375
SCREEN = (-0.10, -0.345, 1.045)  # the middle of the monitor's picture, which faces -y
UNIT = SCREEN_W / 480.0


def clamp01(x):
    return min(1.0, max(0.0, x))


def lerp(a, b, u):
    return a + (b - a) * u


def mix(a, b, u):
    return tuple(lerp(p, q, u) for p, q in zip(a, b))


def bezier(u, x1, y1, x2, y2):
    if u <= 0.0 or u >= 1.0:
        return float(u > 0.0)
    lo, hi = 0.0, 1.0
    for _ in range(40):
        s = (lo + hi) / 2
        if 3 * s * (1 - s) ** 2 * x1 + 3 * s * s * (1 - s) * x2 + s ** 3 < u:
            lo = s
        else:
            hi = s
    s = (lo + hi) / 2
    return 3 * s * (1 - s) ** 2 * y1 + 3 * s * s * (1 - s) * y2 + s ** 3


def rail(t, at, dur):
    """A camera on a rail: a quick start and a long settle."""
    return bezier((t - at) / dur, 0.5, 0.0, 0.14, 1.0)


def travel(a, b, u):
    """The scale grows by equal factors, and the point both frames agree on stays."""
    z = math.exp(lerp(math.log(a[2]), math.log(b[2]), u))
    span = 1 / a[2] - 1 / b[2]
    w = u if abs(span) < 0.03 else (1 / a[2] - 1 / z) / span
    return (lerp(a[0], b[0], w), lerp(a[1], b[1], w), z)


FIELD = (164.0, 92.0, 2.2)
PANEL = (312.0, 111.0, 1.54)
MOVES = [
    (1.15, 1.85, FIELD),
    (3.35, 1.05, PANEL),
    (5.75, 0.95, (240.0, 118.0, 1.72)),
    (6.60, 1.50, (240.0, 112.0, 2.05)),
]


def creep(e, t):
    """A close view never quite stops: it comes nearer by a hundredth a second."""
    return (e[0], e[1], e[2] * math.exp(0.01 * max(0.0, t)))


def eye(t):
    if t >= CUT_DESK:
        e = travel((318.0, 114.0, 1.43), PANEL, bezier((t - CUT_DESK) / 1.3, 0.2, 0.6, 0.4, 1.0))
        return creep(travel(e, (310.0, 76.0, 2.45), rail(t, AGAIN + 0.1, 0.85)), t - CUT_DESK)
    e = (240.0, 135.0, 0.72)
    for at, dur, to in MOVES:
        e = travel(e, to, rail(t, at, dur))
    return creep(e, t - FLAT - FLAT_FOR)


def facing(e):
    """Where the camera stands to see the monitor as `e`, and the point it looks at."""
    at = (SCREEN[0] + (e[0] - 240.0) * UNIT, SCREEN[1], SCREEN[2] - (e[1] - 135.0) * UNIT)
    return (at[0], at[1] - SCREEN_W / e[2] * LENS / SENSOR, at[2]), at


def pose(t):
    """Position and target of the camera in the room, in metres."""
    if t < CUT_DARK:
        near, at = facing(eye(t))
        u = bezier((t - 0.0) / 2.1, 0.55, 0.02, 0.35, 1.0)
        far = mix((0.80, -2.80, 1.38), (0.70, -2.50, 1.34), t / 2.1)
        return mix(far, near, u), mix((0.50, -0.3, 1.075), at, bezier(t / 2.0, 0.45, 0.0, 0.3, 1.0))
    if t < CUT_DESK:
        u = rail(t, CUT_DARK - 0.25, 2.6)
        v = (t - CUT_DARK) / (CUT_DESK - CUT_DARK)
        pos = mix((0.16, -1.55, 1.20), (0.86, -3.10, 1.42), u)
        at = mix((0.10, -0.3, 1.04), (0.60, -0.3, 0.98), u)
        return mix(pos, (0.98, -3.32, 1.46), v * v * 0.6), at
    v = bezier((t - CUT_END) / (END - CUT_END), 0.1, 0.5, 0.5, 1.0)
    return mix((1.40, -3.45, 1.66), (1.32, -3.80, 1.74), v), mix((1.26, -0.2, 1.11), (1.22, -0.2, 1.05), v)


def arrival(t):
    """How near the camera is to going through the glass, where its reflections and glow end."""
    return bezier((t - 1.2) / 0.85, 0.4, 0.0, 0.6, 1.0) if t < CUT_DARK else 0.0


def axes(t):
    """The camera's position, right, up and back."""
    pos, at = pose(t)
    back = [p - a for p, a in zip(pos, at)]
    n = math.sqrt(sum(v * v for v in back))
    back = [v / n for v in back]
    flat = math.hypot(back[0], back[1])
    right = (-back[1] / flat, back[0] / flat, 0.0)
    up = (back[1] * right[2] - back[2] * right[1], back[2] * right[0] - back[0] * right[2], back[0] * right[1] - back[1] * right[0])
    return pos, right, up, tuple(back)


def project(t, p, w, h):
    """Pixel of a `w` by `h` frame where a point of the room shows."""
    pos, right, up, back = axes(t)
    d = [a - b for a, b in zip(p, pos)]
    x, y, z = (sum(a * b for a, b in zip(d, v)) for v in (right, up, back))
    k = LENS / SENSOR * w / -z
    return w / 2 + x * k, h / 2 - y * k


def corners(t, w, h):
    """The monitor's picture in the frame: top left, top right, bottom right, bottom left."""
    x, y, z = SCREEN
    a, b = SCREEN_W / 2, SCREEN_H / 2
    return [project(t, p, w, h) for p in ((x - a, y, z + b), (x + a, y, z + b), (x + a, y, z - b), (x - a, y, z - b))]


SHOTS = [("in", 0.0, FLAT + FLAT_FOR), ("out", CUT_DARK, CUT_DESK), ("end", CUT_END, END)]


def open_shutter(f, taps):
    """The moments frame `f` is exposed at: half its time around it, within its shot."""
    a, b = next((a, b) for _, a, b in SHOTS if round(a * FPS) <= f < round(b * FPS))
    return [min(max((f + 0.5 * ((k + 0.5) / taps - 0.5)) / FPS, a), b - 1e-6) for k in range(taps)]


def frames():
    for _, a, b in SHOTS:
        yield from range(round(a * FPS), round(b * FPS))


if __name__ == "__main__":
    with open(sys.argv[1], "wb") as f:
        for i in range(round(END * FPS) * 4 + 4):
            f.write(struct.pack("<3I", *(round(v * 65536) for v in eye(i / FPS / 4))))
