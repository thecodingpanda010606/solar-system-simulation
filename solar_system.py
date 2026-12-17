"""
Terminal Solar System 
=============================================
  * Physics : Kepler's laws + Kepler's equation (Newton's method)
  * Maths   : ellipses, rotation, a tilted-plane projection, Lambert shading
  * CS      : braille pixels (2x4 dots / character), ordered (Bayer) dithering,
              256-colour palettes, delta-time game loop, curses UI

Run:      python solar_system_v2.py        (full-screen the terminal!)
Windows:  pip install windows-curses
Needs a 256-colour terminal and a font with braille glyphs.

Keys:  Up/Down = FPS   Left/Right = time speed   Space = pause
       s = sound   o = orbits   h = hints (planet names)   q = quit
"""
import curses
import locale
import math
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

AUTHOR = "The Coding Panda"
WEBSITE = "https://thecodingpanda010606.blogspot.com"
VERSION = "0.2.0"

# --------------------------------------------------------------------------
# 1. DATA  (J2000 epoch: 2000-01-01 12:00 UTC)
# --------------------------------------------------------------------------
J2000 = datetime(2000, 1, 1, 12, 0, tzinfo=timezone.utc)
YEAR_DAYS = 365.256363
MOON_PERIOD = 27.32

# Colour ramps = xterm-256 colour numbers, dark -> bright
SUN_RAMP = [166, 202, 208, 214, 220, 226, 227]          # edge -> centre
GLOW_RAMP = [52, 94, 130, 136, 172, 178]
MERCURY = [236, 240, 244, 248, 252, 255]
VENUS = [94, 137, 180, 223, 229, 230]
OCEAN = [17, 18, 24, 31, 39, 45]
LAND = [22, 28, 34, 70, 106, 148]
MARS = [52, 88, 124, 160, 196, 209]
JUPITER = [94, 130, 137, 173, 180, 223]
SATURN = [94, 137, 143, 180, 222, 230]
URANUS = [23, 30, 37, 44, 80, 123]
NEPTUNE = [17, 19, 21, 27, 33, 69]
MOONC = [238, 242, 246, 250, 255]
RING = [137, 143, 180, 222, 137, 180, 143]
STAR = [238, 242, 246, 250, 255]
ORBIT = 101
BELT = [240, 244, 137, 143, 180]


@dataclass
class Planet:
    name: str
    a: float          # semi-major axis, AU
    e: float          # eccentricity
    varpi: float      # longitude of perihelion, degrees
    L0: float         # mean longitude at J2000, degrees
    frac: float       # radius as a fraction of the lane gap
    ramp: list
    kind: str = "plain"       # plain | banded | earth
    ring: bool = False

    @property
    def period(self) -> float:
        """Kepler's 3rd law: T^2 = a^3."""
        return YEAR_DAYS * self.a ** 1.5


PLANETS = [
    Planet("Mercury", 0.38710, 0.2056, 77.46, 252.25, 0.14, MERCURY),
    Planet("Venus",   0.72333, 0.0068, 131.53, 181.98, 0.24, VENUS),
    Planet("Earth",   1.00000, 0.0167, 102.94, 100.46, 0.25, OCEAN, "earth"),
    Planet("Mars",    1.52368, 0.0934, 336.04, 355.45, 0.18, MARS),
    Planet("Jupiter", 5.20260, 0.0484, 14.75, 34.40, 0.52, JUPITER, "banded"),
    Planet("Saturn",  9.55491, 0.0541, 92.43, 49.94, 0.40, SATURN, "banded", True),
    Planet("Uranus", 19.21845, 0.0472, 170.96, 313.23, 0.30, URANUS),
    Planet("Neptune", 30.11039, 0.0086, 44.97, 304.88, 0.30, NEPTUNE),
]
MAX_VISUAL_ECC = 0.12      # Mercury's real 0.2056 would look lopsided


# --------------------------------------------------------------------------
# 2. PHYSICS / MATHS
# --------------------------------------------------------------------------
def solve_kepler(M: float, e: float, iterations: int = 8) -> float:
    """Solve M = E - e*sin(E) with Newton's method:
       E <- E - (E - e sin E - M) / (1 - e cos E)"""
    M %= math.tau
    E = M if e < 0.8 else math.pi
    for _ in range(iterations):
        E -= (E - e * math.sin(E) - M) / (1.0 - e * math.cos(E))
    return E


def rotate(x, y, w):
    return x * math.cos(w) - y * math.sin(w), x * math.sin(w) + y * math.cos(w)


# --------------------------------------------------------------------------
# 3. BRAILLE CANVAS
# --------------------------------------------------------------------------
BIT = [0x01, 0x02, 0x04, 0x40,     # left column  (rows 0..3)
       0x08, 0x10, 0x20, 0x80]     # right column (rows 0..3)
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def threshold(x, y):
    """4x4 ordered-dither threshold in (0,1)."""
    return (BAYER[y & 3][x & 3] + 0.5) / 16.0


class Canvas:
    """(cols*2) x (rows*4) dots; one colour per character cell."""

    def __init__(self, cols, rows):
        self.cols, self.rows = cols, rows
        self.w, self.h = cols * 2, rows * 4
        self.clear()

    def clear(self):
        self.bits = [[0] * self.cols for _ in range(self.rows)]
        self.col = [[0] * self.cols for _ in range(self.rows)]

    def plot(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            cx, cy = x >> 1, y >> 2
            self.bits[cy][cx] |= BIT[(x & 1) * 4 + (y & 3)]
            self.col[cy][cx] = color

    def erase(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            cx, cy = x >> 1, y >> 2
            self.bits[cy][cx] &= ~BIT[(x & 1) * 4 + (y & 3)]
            if not self.bits[cy][cx]:
                self.col[cy][cx] = 0


def pick(ramp, v):
    """Pick a colour from a ramp for v in [0,1]."""
    return ramp[int(max(0.0, min(0.999, v)) * len(ramp))]


# --------------------------------------------------------------------------
# 4. RENDERING PRIMITIVES
# --------------------------------------------------------------------------
def shade_sphere(cv, px, py, r, planet, lx, ly, lz, t):
    """
    Lambert shading: brightness = max(0, N . L), where N is the surface normal
    of a sphere at that dot and L points from the planet towards the Sun.
    Bright areas are solid; the terminator is stippled with Bayer dithering.
    """
    ramp, kind = planet.ramp, planet.kind
    for dy in range(-r, r + 1):
        half = int(math.sqrt(r * r - dy * dy) + 0.5)
        ny = dy / r
        for dx in range(-half, half + 1):
            nx = dx / r
            d2 = min(1.0, nx * nx + ny * ny)
            nz = math.sqrt(1.0 - d2)
            lum = 0.10 + 0.90 * max(0.0, nx * lx + ny * ly + nz * lz)

            if kind == "banded":                       # gas-giant stripes
                lum *= 0.86 + 0.14 * math.sin(ny * 11 + 0.7 * math.sin(nx * 3))
                color = pick(ramp, lum)
            elif kind == "earth":                      # spinning "continents"
                lat = math.asin(max(-1.0, min(1.0, ny)))
                cl = max(1e-3, math.cos(lat))
                lon = math.asin(max(-1.0, min(1.0, nx / cl))) + t * 0.9
                land = (math.sin(2.1 * lon) + math.sin(3.3 * lat + 1.0)
                        + math.sin(1.3 * lon + 2 * lat)) > 1.15
                if abs(ny) > 0.86:
                    color = pick([244, 248, 252, 255, 255, 255], lum)
                else:
                    color = pick(LAND if land else OCEAN, lum)
            else:
                color = pick(ramp, lum)

            x, y = px + dx, py + dy
            cv.erase(x, y)
            if r <= 2:                                 # tiny: always visible
                cv.plot(x, y, pick(ramp, 0.45 + 0.55 * lum))
            elif min(1.0, lum * 1.5) > threshold(x, y):
                cv.plot(x, y, color)


def draw_sun(cv, cx, cy, r, t):
    # corona: dithered glow whose pattern slowly shimmers
    gr = r * 1.6
    sx, sy = int(t * 5), int(t * 3)
    for dy in range(-int(gr), int(gr) + 1):
        half = int(math.sqrt(gr * gr - dy * dy))
        for dx in range(-half, half + 1):
            d = math.hypot(dx, dy)
            if d <= r:
                continue
            inten = (1.0 - (d - r) / (gr - r)) ** 2 * 0.85
            if inten > threshold(cx + dx + sx, cy + dy + sy):
                cv.plot(cx + dx, cy + dy, pick(GLOW_RAMP, inten * 1.3))
    # surface: radial gradient + moving "granulation"
    for dy in range(-r, r + 1):
        half = int(math.sqrt(r * r - dy * dy) + 0.5)
        for dx in range(-half, half + 1):
            tt = min(1.0, math.hypot(dx, dy) / r)
            noise = 0.5 + 0.5 * math.sin(dx * 0.45 + t * 0.8) * math.sin(dy * 0.5 - t * 0.6)
            v = (1.0 - tt * tt) * 0.82 + 0.18 * noise
            cv.erase(cx + dx, cy + dy)
            cv.plot(cx + dx, cy + dy, pick(SUN_RAMP, v))


def ring_arc(cv, px, py, rx, ry, front):
    """Saturn's rings: dense concentric ellipses; draw back half or front half."""
    scales = [0.62, 0.67, 0.72, 0.86, 0.91, 0.96, 1.0]       # gap = Cassini division
    for f, color in zip(scales, RING):
        steps = int(math.tau * rx * f / 1.2) + 16
        for i in range(steps):
            a = math.tau * i / steps
            s = math.sin(a)
            if (s >= 0) != front:
                continue
            cv.plot(px + round(rx * f * math.cos(a)), py + round(ry * f * s), color)


# --------------------------------------------------------------------------
# 5. SCENE
# --------------------------------------------------------------------------
class Body:
    def __init__(self, p, A, B, e_vis, size, orbit, trail):
        self.p, self.A, self.B, self.e = p, A, B, e_vis
        self.size, self.orbit, self.trail = size, orbit, trail


class Scene:
    def build(self, cols, rows):
        """Everything that depends on the terminal size is computed here."""
        self.cv = cv = Canvas(cols, rows)
        W, H = cv.w, cv.h
        self.cx, self.cy = W // 2, H // 2

        # The orbital plane is viewed at an angle: y is squashed by `tilt`.
        ry_max = H / 2 - 3
        rx_max = W / 2 - 4
        self.tilt = tilt = max(0.30, min(1.0, ry_max / rx_max))
        Rl = min(rx_max, ry_max / tilt)                     # outermost lane radius

        k = 0.75 * tilt
        self.sun_r = sun_r = int(min(0.12 * Rl, k * Rl / (8 - 7 * k)))
        gap = (Rl - sun_r) / 8                              # evenly spaced lanes
        self.gap = gap

        self.bodies = []
        for i, p in enumerate(PLANETS):
            A = sun_r + gap * (i + 1)
            e = min(p.e, MAX_VISUAL_ECC)
            B = A * math.sqrt(1 - e * e)
            w = math.radians(p.varpi)
            steps = max(90, int(math.tau * A / 2.3))
            orbit = []
            for j in range(steps):
                E = math.tau * j / steps
                X, Y = rotate(A * (math.cos(E) - e), B * math.sin(E), w)
                orbit.append((round(self.cx + X), round(self.cy - Y * tilt)))
            size = max(2, round(p.frac * gap))
            self.bodies.append(Body(p, A, B, e, size, orbit, steps // 7))

        rnd = random.Random(11)
        r_in = sun_r + gap * 4 + gap * 0.22                 # between Mars & Jupiter
        r_out = sun_r + gap * 5 - gap * 0.22
        self.belt = []
        for _ in range(330):
            a = rnd.uniform(2.1, 3.3)
            rd = rnd.uniform(r_in, r_out)
            self.belt.append((rd, rnd.uniform(0, math.tau),
                              math.tau / (YEAR_DAYS * a ** 1.5), rnd.choice(BELT)))
        self.stars = [(rnd.random(), rnd.random(), rnd.uniform(0, math.tau))
                      for _ in range(220)]

    def position(self, b, days):
        """Kepler: time -> mean anomaly M -> eccentric anomaly E -> (x, y)."""
        p = b.p
        M = math.radians(p.L0 - p.varpi) + math.tau * days / p.period
        E = solve_kepler(M, b.e)
        X = b.A * (math.cos(E) - b.e)            # -e*A: origin at the focus (Sun)
        Y = b.B * math.sin(E)
        X, Y = rotate(X, Y, math.radians(p.varpi))
        return X, Y, E

    def draw(self, days, t, show_orbits):
        cv, cx, cy, tilt = self.cv, self.cx, self.cy, self.tilt
        cv.clear()

        for u, v, ph in self.stars:                                   # stars
            s = math.sin(t * 1.3 + ph)
            if s > -0.5:
                cv.plot(int(u * cv.w), int(v * cv.h), pick(STAR, (s + 1) / 2))

        if show_orbits:                                               # orbits
            for b in self.bodies:
                for x, y in b.orbit:
                    cv.plot(x, y, ORBIT)

        for rd, ph, om, col in self.belt:                             # asteroids
            ang = ph + om * days
            cv.plot(cx + round(rd * math.cos(ang)),
                    cy - round(rd * math.sin(ang) * tilt), col)

        positions = []
        for b in self.bodies:                                         # trails
            X, Y, E = self.position(b, days)
            px, py = cx + round(X), cy - round(Y * tilt)
            positions.append((px, py))
            n = len(b.orbit)
            idx = int(E / math.tau * n) % n
            for k in range(1, b.trail):
                x, y = b.orbit[(idx - k) % n]
                cv.plot(x, y, pick(b.p.ramp, 0.75 - 0.6 * k / b.trail))

        draw_sun(cv, cx, cy, self.sun_r + round(math.sin(t * 2.5) * 0.6), t)

        labels = []
        for b, (px, py) in zip(self.bodies, positions):               # planets
            vx, vy = cx - px, cy - py
            n = math.hypot(vx, vy) or 1.0
            lx, ly, lz = vx / n * 0.87, vy / n * 0.87, 0.5            # light -> Sun
            r = b.size
            if b.p.ring:
                rx = r * 2.15
                ring_arc(cv, px, py, rx, rx * 0.30, front=False)
            shade_sphere(cv, px, py, r, b.p, lx, ly, lz, t)
            if b.p.ring:
                ring_arc(cv, px, py, rx, rx * 0.30, front=True)
            if b.p.name == "Earth":                                   # the Moon
                ang = math.tau * days / MOON_PERIOD
                mr = r + max(4, r // 2)
                moon = Planet("Moon", 1, 0, 0, 0, 0, MOONC)
                shade_sphere(cv, px + round(mr * math.cos(ang)),
                             py - round(mr * math.sin(ang) * 0.5),
                             max(1, r // 4), moon, lx, ly, lz, t)
            off = (r * 2.4 if b.p.ring else r) + 3
            labels.append((int(px + off) // 2, py // 4, b.p.name, b.p.ramp[-2]))
        return labels


# --------------------------------------------------------------------------
# 6. TERMINAL UI + LOOP
# --------------------------------------------------------------------------
SPEEDS = [1, 5, 10, 30, 60, 120, 365, 1000]       # simulated days per second


def xterm_rgb(n):
    if n >= 232:
        v = 8 + 10 * (n - 232)
        return v, v, v
    n -= 16
    lv = lambda c: 0 if c == 0 else 55 + 40 * c
    return lv(n // 36), lv((n // 6) % 6), lv(n % 6)


class Colors:
    """Turns xterm-256 colour numbers into curses attributes (lazily)."""

    def __init__(self):
        self.cache, self.next_pair = {}, 1
        self.rich = curses.COLORS >= 256

    def __call__(self, n):
        if n == 0:
            return 0
        if n in self.cache:
            return self.cache[n]
        dim = False
        if self.rich:
            fg = n
        else:                                       # 8-colour fallback
            r, g, b = xterm_rgb(n)
            m = max(r, g, b)
            if m < 90:
                fg, dim = 7, True
            else:
                fg = (r > 0.55 * m) | ((g > 0.55 * m) << 1) | ((b > 0.55 * m) << 2)
                dim = m < 150
        if self.next_pair >= curses.COLOR_PAIRS:
            attr = curses.color_pair(1)
        else:
            curses.init_pair(self.next_pair, fg, -1)
            attr = curses.color_pair(self.next_pair)
            self.next_pair += 1
        if dim:
            attr |= curses.A_DIM
        self.cache[n] = attr
        return attr


def safe_add(win, y, x, text, attr=0):
    try:
        win.addstr(y, x, text, attr)
    except curses.error:
        pass


def blit(win, cv, colors):
    for r in range(cv.rows):
        bits, cols = cv.bits[r], cv.col[r]
        c = 0
        while c < cv.cols:
            col = cols[c]
            if col == 0:
                c += 1
                continue
            start = c
            while c < cv.cols and cols[c] == col:
                c += 1
            text = "".join(chr(0x2800 + b) for b in bits[start:c])
            safe_add(win, r, start, text, colors(col))


def run(stdscr):
    locale.setlocale(locale.LC_ALL, "")
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    curses.start_color()
    curses.use_default_colors()
    colors = Colors()
    stdscr.nodelay(True)
    stdscr.keypad(True)

    scene, built = Scene(), False
    size = (0, 0)
    fps, speed_i = 20, 3
    sound = orbits = True
    hints = paused = False
    days = (datetime.now(timezone.utc) - J2000).total_seconds() / 86400.0
    last_year = int(days // YEAR_DAYS)
    t0 = last = time.perf_counter()

    while True:
        h, w = stdscr.getmaxyx()
        if (h, w) != size:
            size = (h, w)
            stdscr.clear()
            built = w >= 50 and h >= 16
            if built:
                scene.build(w, h - 1)

        while (k := stdscr.getch()) != -1:                      # input
            if k in (ord("q"), 27):
                return
            elif k == curses.KEY_UP:
                fps = min(60, fps + 1)
            elif k == curses.KEY_DOWN:
                fps = max(5, fps - 1)
            elif k == curses.KEY_RIGHT:
                speed_i = min(len(SPEEDS) - 1, speed_i + 1)
            elif k == curses.KEY_LEFT:
                speed_i = max(0, speed_i - 1)
            elif k == ord("s"):
                sound = not sound
            elif k == ord("o"):
                orbits = not orbits
            elif k == ord("h"):
                hints = not hints
            elif k == ord(" "):
                paused = not paused

        now = time.perf_counter()                               # update
        dt, last = now - last, now
        if not paused:
            days += dt * SPEEDS[speed_i]
        year = int(days // YEAR_DAYS)
        if year != last_year:
            last_year = year
            if sound:
                curses.beep()

        stdscr.erase()                                          # render
        if not built:
            safe_add(stdscr, 0, 0, "Terminal too small - please enlarge it")
        else:
            labels = scene.draw(days, now - t0, orbits)
            blit(stdscr, scene.cv, colors)
            if hints:
                for lx, ly, name, col in labels:
                    if 0 <= ly < h - 1 and lx + len(name) < w:
                        safe_add(stdscr, ly, lx, name, colors(col) | curses.A_BOLD)
            try:
                date = (J2000 + timedelta(days=days)).strftime("%Y-%m-%d")
            except OverflowError:
                date = "far future"
            safe_add(stdscr, 0, 2, AUTHOR, curses.A_BOLD)
            safe_add(stdscr, 1, 2, "website: " + WEBSITE, colors(46))
            safe_add(stdscr, 3, 2, f"date: {date}   speed: {SPEEDS[speed_i]} days/s"
                                   + ("   [paused]" if paused else ""), colors(250))
            dot = lambda on: "◉" if on else "○"
            bar = (f"{fps} FPS (press ↑ or ↓) {dot(sound)} sound (press s) "
                   f"{dot(orbits)} orbits (press o) {dot(hints)} hints (press h)"
                   f"   ←/→ speed  space pause  q quit")
            safe_add(stdscr, h - 1, 0, bar[: w - 1], colors(250))
            ver = f"ver. {VERSION}"
            safe_add(stdscr, h - 1, max(0, w - len(ver) - 1), ver, colors(250))
        stdscr.refresh()

        spare = 1.0 / fps - (time.perf_counter() - now)         # frame limiter
        if spare > 0:
            time.sleep(spare)


if __name__ == "__main__":
    try:
        curses.wrapper(run)
    except KeyboardInterrupt:
        pass