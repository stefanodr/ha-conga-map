"""Decode and draw Tuya v2 laser maps. Pure CPU work: run it in an executor."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
import struct

from PIL import Image, ImageDraw, ImageFont

HEADER = struct.Struct(">BHBHHHHHHHIH")
PATH_HEADER_SIZE = 13
ROOM_RECORD_SIZE = 47
WALL = 241
OUTSIDE = 224
MAX_SIDE = 2000
SCALE = 5
PALETTE = (
    (150, 196, 240), (247, 190, 140), (170, 222, 160), (214, 180, 232),
    (250, 222, 130), (244, 168, 176), (150, 220, 214), (210, 205, 150),
)


class MapError(Exception):
    """The file is not a supported map."""


@dataclass
class MapData:
    width: int
    height: int
    origin: tuple[float, float]
    dock: tuple[float, float]
    resolution_cm: int
    pixels: bytes
    rooms: dict[int, str]
    path: list[tuple[float, float]]


def lz4_block(data: bytes, size: int) -> bytes:
    """Decompress a raw LZ4 block of known output size."""
    out = bytearray()
    pos = 0

    def length(value: int) -> int:
        nonlocal pos
        if value == 15:
            while True:
                extra = data[pos]
                pos += 1
                value += extra
                if extra != 255:
                    break
        return value

    try:
        while pos < len(data):
            token = data[pos]
            pos += 1
            literals = length(token >> 4)
            if pos + literals > len(data) or len(out) + literals > size:
                raise MapError("Corrupt map data")
            out += data[pos : pos + literals]
            pos += literals
            if pos == len(data):
                break
            offset = data[pos] | data[pos + 1] << 8
            pos += 2
            match = length(token & 15) + 4
            if not 0 < offset <= len(out) or len(out) + match > size:
                raise MapError("Corrupt map data")
            start = len(out) - offset
            if offset >= match:
                out += out[start : start + match]
            else:
                out += (out[start:] * (match // offset + 1))[:match]
    except IndexError:
        raise MapError("Truncated map data") from None
    if len(out) != size:
        raise MapError("Unexpected map size")
    return bytes(out)


def _rooms(data: bytes) -> dict[int, str]:
    rooms: dict[int, str] = {}
    if len(data) < 2:
        return rooms
    pos = 2
    for _ in range(data[1]):
        record = data[pos : pos + ROOM_RECORD_SIZE]
        if len(record) < ROOM_RECORD_SIZE:
            break
        room_id = int.from_bytes(record[:2], "big")
        # Name: one length byte followed by a fixed 19 byte field, then vertex count.
        name = record[27 : 27 + min(record[26], 19)].decode("utf-8", "replace")
        rooms[room_id] = name or f"Room{room_id}"
        pos += ROOM_RECORD_SIZE + record[-1] * 4
    return rooms


def decode(blob: bytes) -> MapData:
    """Decode a saved map file (layout, rooms and cleaning path)."""
    if len(blob) < HEADER.size:
        raise MapError("File too short")
    (version, _, _, width, height, ox, oy, resolution, dock_x, dock_y,
     total, packed) = HEADER.unpack_from(blob)
    if version != 2:
        raise MapError(f"Unsupported map version {version}")
    if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
        raise MapError("Invalid map dimensions")
    if not width * height <= total <= width * height + 65536:
        raise MapError("Invalid map length")
    end = HEADER.size + packed
    if not packed or end > len(blob):
        raise MapError("Unsupported or truncated map")
    raw = lz4_block(blob[HEADER.size : end], total)
    origin = (ox / 10, oy / 10)

    path: list[tuple[float, float]] = []
    tail = blob[end:]
    if len(tail) >= PATH_HEADER_SIZE:
        count = int.from_bytes(tail[5:9], "big")
        if PATH_HEADER_SIZE + count * 4 <= len(tail):
            points = tail[PATH_HEADER_SIZE : PATH_HEADER_SIZE + count * 4]
            path = [
                (origin[0] + x / 10, origin[1] - y / 10)
                for x, y in struct.iter_unpack(">hh", points)
            ]

    return MapData(
        width, height, origin, (dock_x / 10, dock_y / 10), resolution,
        raw[: width * height], _rooms(raw[width * height :]), path,
    )


def render(data: MapData, names: dict[str, str], show_path: bool) -> bytes:
    """Return the map as PNG."""
    colors = {room: PALETTE[i % len(PALETTE)] for i, room in enumerate(sorted(data.rooms))}
    image = Image.new("RGB", (data.width, data.height), "white")
    pix = image.load()
    cells: dict[int, list[int]] = {}
    xs: list[int] = []
    ys: list[int] = []
    for index, value in enumerate(data.pixels):
        if value == OUTSIDE:
            continue
        y, x = divmod(index, data.width)
        xs.append(x)
        ys.append(y)
        room = value >> 3
        if value == WALL:
            pix[x, y] = (70, 80, 95)
        elif value & 7 == 7 and room in colors:
            pix[x, y] = colors[room]
            total = cells.setdefault(room, [0, 0, 0])
            total[0] += x
            total[1] += y
            total[2] += 1
        else:
            pix[x, y] = (200, 200, 200)
    if not xs:
        raise MapError("Empty map")

    big = image.resize((data.width * SCALE, data.height * SCALE), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(big)

    def screen(point: tuple[float, float]) -> tuple[float, float]:
        return ((point[0] + 0.5) * SCALE, (point[1] + 0.5) * SCALE)

    if show_path and len(data.path) > 1:
        draw.line([screen(p) for p in data.path], fill=(40, 60, 90), width=1)

    def dot(point: tuple[float, float], color: tuple[int, int, int]) -> None:
        x, y = screen(point)
        draw.ellipse((x - 9, y - 9, x + 9, y + 9), fill=color, outline="white", width=3)

    dot(data.dock, (0, 160, 60))
    if data.path:
        dot(data.path[-1], (220, 30, 30))

    font = ImageFont.load_default(size=22)
    for room, (sum_x, sum_y, count) in cells.items():
        draw.text(
            screen((sum_x / count, sum_y / count)),
            names.get(str(room)) or data.rooms[room],
            font=font, fill="black", anchor="mm", stroke_width=3, stroke_fill="white",
        )

    margin = 6
    box = (
        max(min(xs) - margin, 0) * SCALE,
        max(min(ys) - margin, 0) * SCALE,
        min(max(xs) + margin + 1, data.width) * SCALE,
        min(max(ys) + margin + 1, data.height) * SCALE,
    )
    output = BytesIO()
    big.crop(box).save(output, "PNG", optimize=True)
    return output.getvalue()


def parse_extend(extend: str) -> dict:
    """Read start time, duration and area from the record description."""
    parts = str(extend).split("_")
    try:
        return {
            "cleaning_start": datetime.strptime(
                parts[1] + parts[2], "%Y%m%d%H%M%S"
            ).isoformat(),
            "cleaning_duration_min": int(parts[3]),
            "cleaned_area_m2": int(parts[4]),
        }
    except (IndexError, ValueError):
        return {}
