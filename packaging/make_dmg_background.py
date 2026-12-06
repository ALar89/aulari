"""Draw the background of the macOS disk image window, with the standard library only.

Run from the project folder:
    python packaging/make_dmg_background.py

It writes packaging/dmg-background.png (the size of the window) and
packaging/dmg-background@2x.png (for Retina screens), in the blue and gold
of Aulari (qt/theme.py): the name of the app, a white card under Aulari.app, a dashed drop target
under the Applications shortcut, an arrow between them and two waves at the
bottom. The only text is the name, so it needs no translation. The icon
positions are in packaging/dmg_layout.py.

Everything is drawn from signed distances (negative inside a shape), which
gives smooth edges and soft shadows without any imaging library. All lengths
are in window points. Ported from pull request #11 by wilantr0, with the
colours of the Qt interface.
"""

import math
import struct
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = (
    (1, ROOT / "packaging" / "dmg-background.png"),
    (2, ROOT / "packaging" / "dmg-background@2x.png"),
)
WIDTH = 600
HEIGHT = 400

# Light colours: Finder writes the icon names in black over a background image.
TOP_COLOUR = (251, 252, 255)
BOTTOM_COLOUR = (228, 234, 248)
BLUE = (31, 58, 138)  # the colour of the logo, #1F3A8A
LIGHT_BLUE = (92, 124, 210)
NAVY = (11, 26, 51)
GOLD = (201, 162, 39)  # the gold accent, #C9A227
WHITE = (255, 255, 255)

# Cards behind the two icons and their names: (left, top, right, bottom).
APP_CARD = (62.0, 94.0, 238.0, 284.0)
TARGET_CARD = (362.0, 94.0, 538.0, 284.0)
CARD_RADIUS = 24.0
DASH_LENGTH = 8.0
DASH_GAP = 9.0
DASH_RADIUS = 1.2

# The arrow of the logo, turned to the right; its corners are rounded by ARROW_RADIUS.
ARROW_POINTS = (
    (262.0, 171.0),
    (306.0, 171.0),
    (306.0, 157.0),
    (339.0, 180.0),
    (306.0, 203.0),
    (306.0, 189.0),
    (262.0, 189.0),
)
ARROW_RADIUS = 4.0

# Waves at the bottom: (height of the middle line, amplitude, length, phase, opacity).
WAVES = ((322.0, 13.0, 96.0, 0.6, 0.07), (344.0, 10.0, 68.0, 2.9, 0.10))

# The name, drawn with round strokes: letters 30 points high on a baseline.
NAME_BASELINE = 66.0
NAME_SPACING = 11.0
NAME_RADIUS = 2.9
DOT_RADIUS = 3.5
ARC_STEPS = 40

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
COLOR_TYPE_RGB = 2
BIT_DEPTH = 8


@dataclass
class Canvas:
    """The image being drawn: pixels per point and rows of colours."""

    scale: int
    rows: list[list[tuple]]


@dataclass
class Fill:
    """How a shape is painted; 'blur' is the width of a soft edge, for shadows."""

    colour: tuple
    opacity: float = 1.0
    blur: float = 0.0


def segment_distance(x: float, y: float, segment: tuple) -> float:
    """Return the distance from a point to a line segment."""
    (start_x, start_y), (end_x, end_y) = segment
    delta_x = end_x - start_x
    delta_y = end_y - start_y
    length_squared = delta_x * delta_x + delta_y * delta_y
    position = 0.0
    if length_squared > 0:
        position = ((x - start_x) * delta_x + (y - start_y) * delta_y) / length_squared
        position = min(1.0, max(0.0, position))
    result = math.hypot(x - start_x - position * delta_x, y - start_y - position * delta_y)
    return result


def path_distance(x: float, y: float, shape: tuple) -> float:
    """Return the signed distance to a round stroke along a path: (points, radius)."""
    points, radius = shape
    distance = min(
        segment_distance(x, y, (points[index - 1], points[index]))
        for index in range(1, len(points))
    )
    return distance - radius


def rounded_box_distance(x: float, y: float, shape: tuple) -> float:
    """Return the signed distance to a rounded rectangle: (box, radius)."""
    (left, top, right, bottom), radius = shape
    outside_x = abs(x - (left + right) / 2) - ((right - left) / 2 - radius)
    outside_y = abs(y - (top + bottom) / 2) - ((bottom - top) / 2 - radius)
    corner = math.hypot(max(outside_x, 0.0), max(outside_y, 0.0))
    return corner + min(max(outside_x, outside_y), 0.0) - radius


def polygon_distance(x: float, y: float, shape: tuple) -> float:
    """Return the signed distance to a polygon grown by a radius: (points, radius)."""
    points, radius = shape
    distance = math.inf
    inside = False
    for index, end in enumerate(points):
        start = points[index - 1]
        distance = min(distance, segment_distance(x, y, (start, end)))
        # Even-odd rule: count the edges crossed by a ray going to the right.
        if (start[1] > y) != (end[1] > y):
            crossing = start[0] + (y - start[1]) * (end[0] - start[0]) / (end[1] - start[1])
            if x < crossing:
                inside = not inside
    if inside:
        distance = -distance
    return distance - radius


def wave_distance(x: float, y: float, shape: tuple) -> float:
    """Return an approximate signed distance to the area under a wave."""
    middle, amplitude, length, phase = shape
    return middle + amplitude * math.sin(x / length + phase) - y


def mix(first: tuple, second: tuple, amount: float) -> tuple:
    """Return the colour that is 'amount' (0 to 1) of the way from first to second."""
    return tuple(a + (b - a) * amount for a, b in zip(first, second, strict=True))


def new_canvas(scale: int) -> Canvas:
    """Return a canvas filled with the vertical gradient."""
    rows = []
    for row in range(HEIGHT * scale):
        colour = mix(TOP_COLOUR, BOTTOM_COLOUR, (row + 0.5) / scale / HEIGHT)
        rows.append([colour] * (WIDTH * scale))
    return Canvas(scale, rows)


def paint(
    canvas: Canvas,
    area: tuple,
    distance: Callable[[float, float, tuple], float],
    shape: tuple,
    fill: Fill,
) -> None:
    """Blend a shape into the canvas, looking only at the pixels of 'area'."""
    scale = canvas.scale
    softness = max(fill.blur, 1.0 / scale)
    first_row = max(0, int(area[1] * scale))
    last_row = min(len(canvas.rows), math.ceil(area[3] * scale))
    first_column = max(0, int(area[0] * scale))
    last_column = min(len(canvas.rows[0]), math.ceil(area[2] * scale))
    for row in range(first_row, last_row):
        pixels = canvas.rows[row]
        y = (row + 0.5) / scale
        for column in range(first_column, last_column):
            x = (column + 0.5) / scale
            coverage = min(1.0, max(0.0, 0.5 - distance(x, y, shape) / softness))
            if coverage > 0:
                pixels[column] = mix(pixels[column], fill.colour, coverage * fill.opacity)


def grown(box: tuple, margin: float) -> tuple:
    """Return a box made larger on every side."""
    left, top, right, bottom = box
    return (left - margin, top - margin, right + margin, bottom + margin)


def paint_stroke(canvas: Canvas, points: list[tuple], radius: float, colour: tuple) -> None:
    """Paint one round stroke along a path."""
    columns = [x for x, _y in points]
    heights = [y for _x, y in points]
    box = (min(columns), min(heights), max(columns), max(heights))
    paint(canvas, grown(box, radius + 1), path_distance, (points, radius), Fill(colour))


def arc_points(centre: tuple, radius: float, start: float, end: float) -> list[tuple]:
    """Return points along a circle arc; angles in degrees, clockwise on screen."""
    result = []
    for step in range(ARC_STEPS + 1):
        angle = math.radians(start + (end - start) * step / ARC_STEPS)
        result.append((centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle)))
    return result


def letters() -> list[tuple[float, list[list[tuple]]]]:
    """Return (width, paths) of the letters of 'Aulari', with the baseline at y = 0."""
    capital_a = [[(0, 0), (13, -30), (26, 0)], [(5, -11), (21, -11)]]
    letter_u = [[(0, -21), *arc_points((9, -9), 9, 180, 0), (18, -21)], [(18, -9), (18, 0)]]
    letter_l = [[(0, -30), (0, 0)]]
    letter_a = [arc_points((10.5, -10.5), 10.5, 0, 360), [(21, -21), (21, 0)]]
    letter_r = [[(0, -21), (0, 0)], arc_points((11, -10), 11, 180, 285)]
    letter_i = [[(0, -21), (0, 0)]]
    result = [
        (26, capital_a),
        (18, letter_u),
        (0, letter_l),
        (21, letter_a),
        (13, letter_r),
        (0, letter_i),
    ]
    return result


def name_paths() -> tuple[list[list[tuple]], tuple]:
    """Return the paths of the name, centred, and the centre of the dot of the i."""
    alphabet = letters()
    total = sum(width for width, _paths in alphabet) + NAME_SPACING * (len(alphabet) - 1)
    left = (WIDTH - total) / 2
    result = []
    last_left = left
    for width, paths in alphabet:
        for path in paths:
            result.append([(left + x, NAME_BASELINE + y) for x, y in path])
        last_left = left
        left = left + width + NAME_SPACING
    return result, (last_left, NAME_BASELINE - 30.0)


def outline_points(box: tuple, radius: float) -> list[tuple]:
    """Return the closed outline of a rounded rectangle, clockwise from the top."""
    left, top, right, bottom = box
    result = [(left + radius, top)]
    result.extend(arc_points((right - radius, top + radius), radius, 270, 360))
    result.extend(arc_points((right - radius, bottom - radius), radius, 0, 90))
    result.extend(arc_points((left + radius, bottom - radius), radius, 90, 180))
    result.extend(arc_points((left + radius, top + radius), radius, 180, 270))
    result.append((left + radius, top))
    return result


def path_segments(points: list[tuple]) -> list[tuple]:
    """Return the segments that join consecutive points."""
    return [(points[index - 1], points[index]) for index in range(1, len(points))]


def point_along(segments: list[tuple], position: float) -> tuple:
    """Return the point at a distance from the start of a chain of segments."""
    result = segments[-1][1]
    travelled = 0.0
    index = 0
    found = False
    while index < len(segments) and not found:
        start, end = segments[index]
        length = math.dist(start, end)
        if length > 0 and travelled + length >= position:
            share = (position - travelled) / length
            result = (
                start[0] + (end[0] - start[0]) * share,
                start[1] + (end[1] - start[1]) * share,
            )
            found = True
        travelled = travelled + length
        index = index + 1
    return result


def dash_paths(box: tuple, radius: float) -> list[list[tuple]]:
    """Return evenly spaced dashes around a rounded rectangle."""
    outline = path_segments(outline_points(box, radius))
    perimeter = sum(math.dist(start, end) for start, end in outline)
    count = int(perimeter / (DASH_LENGTH + DASH_GAP))
    step = perimeter / count
    result = []
    for number in range(count):
        start = number * step
        offsets = (0.0, DASH_LENGTH / 2, DASH_LENGTH)
        result.append([point_along(outline, start + offset) for offset in offsets])
    return result


def paint_waves(canvas: Canvas) -> None:
    """Paint the two translucent waves at the bottom."""
    for middle, amplitude, length, phase, opacity in WAVES:
        area = (0.0, middle - amplitude - 2, WIDTH, HEIGHT)
        shape = (middle, amplitude, length, phase)
        paint(canvas, area, wave_distance, shape, Fill(BLUE, opacity))


def paint_box(canvas: Canvas, box: tuple, fill: Fill) -> None:
    """Paint a rounded rectangle with the corners of the cards."""
    area = grown(box, fill.blur + 2)
    paint(canvas, area, rounded_box_distance, (box, CARD_RADIUS), fill)


def paint_cards(canvas: Canvas) -> None:
    """Paint the white card of the app and the dashed drop target."""
    left, top, right, bottom = APP_CARD
    paint_box(canvas, (left, top + 7, right, bottom + 7), Fill(NAVY, 0.13, 30))
    paint_box(canvas, APP_CARD, Fill(WHITE))
    paint_box(canvas, TARGET_CARD, Fill(WHITE, 0.55))
    for dash in dash_paths(TARGET_CARD, CARD_RADIUS):
        paint_stroke(canvas, dash, DASH_RADIUS, LIGHT_BLUE)


def paint_arrow(canvas: Canvas) -> None:
    """Paint the arrow with its shadow, lighter at the tail than at the tip."""
    shadow = tuple((x, y + 4) for x, y in ARROW_POINTS)
    area = (240.0, 140.0, 360.0, 224.0)
    paint(canvas, area, polygon_distance, (shadow, ARROW_RADIUS), Fill(NAVY, 0.22, 11))
    first = ARROW_POINTS[0][0] - ARROW_RADIUS
    last = max(x for x, _y in ARROW_POINTS) + ARROW_RADIUS
    columns = int((last - first) * canvas.scale) + 1
    # Vertical slices one pixel wide, each with its own shade of the gradient.
    for number in range(columns):
        left = first + number / canvas.scale
        fill = Fill(mix(LIGHT_BLUE, BLUE, number / columns))
        slice_area = (left, area[1], left + 1 / canvas.scale, area[3])
        paint(canvas, slice_area, polygon_distance, (ARROW_POINTS, ARROW_RADIUS), fill)


def paint_name(canvas: Canvas) -> None:
    """Write the name of the app at the top."""
    paths, dot = name_paths()
    for path in paths:
        paint_stroke(canvas, path, NAME_RADIUS, BLUE)
    paint_stroke(canvas, [dot, dot], DOT_RADIUS, GOLD)


def draw(scale: int) -> Canvas:
    """Return the whole background at the given scale."""
    canvas = new_canvas(scale)
    paint_waves(canvas)
    paint_cards(canvas)
    paint_arrow(canvas)
    paint_name(canvas)
    return canvas


def chunk(kind: bytes, body: bytes) -> bytes:
    """Return one PNG chunk with its length and CRC."""
    crc = zlib.crc32(kind + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def encode_png(canvas: Canvas) -> bytes:
    """Return the canvas as an RGB PNG (filter 0 on every row)."""
    raw = bytearray()
    for row in canvas.rows:
        raw.append(0)
        for colour in row:
            raw.extend(int(round(value)) for value in colour)
    header = struct.pack(
        ">IIBBBBB", len(canvas.rows[0]), len(canvas.rows), BIT_DEPTH, COLOR_TYPE_RGB, 0, 0, 0
    )
    result = (
        PNG_SIGNATURE
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    return result


def main() -> None:
    """Write both background images.

    Raises: OSError if a file cannot be written.
    """
    for scale, target in TARGETS:
        with target.open("wb") as image_file:
            image_file.write(encode_png(draw(scale)))
        print(f"Wrote {target.relative_to(ROOT)} ({WIDTH * scale} x {HEIGHT * scale} px)")


if __name__ == "__main__":
    main()
