"""Escudos y logos inventados para la semilla de demo, como PNG.

Sin dependencias (ni Pillow): la imagen se arma pixel por pixel y se codifica con
`zlib`. El escudo es un blasón con el color principal, el borde y una banda del
secundario y la sigla; el logo del sponsor, un rectángulo redondeado con su nombre.
Son dibujos geométricos simples: no copian ninguna marca real.
"""

import struct
import unicodedata
import zlib
from collections.abc import Callable

Color = tuple[int, int, int, int]
TRANSPARENT: Color = (0, 0, 0, 0)
WHITE: Color = (255, 255, 255, 255)

# Una letra de 5 x 7 pixeles por carácter (solo mayúsculas, números y algunos signos).
FONT: dict[str, tuple[str, ...]] = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": ("..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


def rgb(hex_color: str) -> Color:
    """`#RRGGBB` como color opaco."""
    value = hex_color.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), 255)


def png(width: int, height: int, pixel: Callable[[int, int], Color]) -> bytes:
    """Codifica una imagen RGBA de `width` x `height`; `pixel(x, y)` da cada color."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # sin filtro
        for x in range(width):
            rows.extend(pixel(x, y))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


def _letters(text: str) -> str:
    """El texto en mayúsculas, sin tildes y solo con lo que tiene la letra."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c for c in plain.upper() if c in FONT).strip()


def _text_mask(text: str, box: tuple[int, int, int, int]) -> Callable[[int, int], bool]:
    """Si el pixel (x, y) es parte del texto, centrado en `box` (x0, y0, x1, y1) y
    con el tamaño más grande que entra."""
    x0, y0, x1, y1 = box
    columns = max(len(text) * 6 - 1, 1)
    scale = max(1, min((x1 - x0) // columns, (y1 - y0) // 7))
    left = x0 + ((x1 - x0) - columns * scale) // 2
    top = y0 + ((y1 - y0) - 7 * scale) // 2

    def inside(x: int, y: int) -> bool:
        cx, cy = (x - left) // scale, (y - top) // scale
        if x < left or y < top or cy >= 7 or cx >= columns:
            return False
        index, column = divmod(cx, 6)
        return column < 5 and FONT[text[index]][cy][column] == "#"

    return inside


def crest(short_name: str, primary: str, secondary: str, size: int = 192) -> bytes:
    """El escudo de un equipo: un blasón del color principal, con borde y banda del
    secundario y la sigla en el medio."""
    fill, accent = rgb(primary), rgb(secondary)
    top, side, shoulder = size * 0.06, size * 0.08, size * 0.58
    bottom = size * 0.95
    center = size / 2
    border = size * 0.05

    def half_width(y: float, inset: float) -> float:
        """El medio ancho del blasón a la altura `y` (0 si está afuera)."""
        if y < top + inset or y > bottom - inset * 1.6:
            return 0.0
        width = center - side - inset
        if y <= shoulder:
            return width
        t = (y - shoulder) / (bottom - inset * 1.6 - shoulder)
        return float(width * max(0.0, 1 - t) ** 0.6)

    text = _text_mask(
        _letters(short_name)[:4] or "?",
        (
            int(side + border * 2),
            int(size * 0.2),
            int(size - side - border * 2),
            int(size * 0.5),
        ),
    )
    band = (size * 0.56, size * 0.66)

    def pixel(x: int, y: int) -> Color:
        dx = abs(x + 0.5 - center)
        if dx > half_width(y + 0.5, 0):
            return TRANSPARENT
        if dx > half_width(y + 0.5, border):
            return accent
        if band[0] <= y < band[1] or text(x, y):
            return accent
        return fill

    return png(size, size, pixel)


def logo(name: str, color: str, width: int = 360, height: int = 120) -> bytes:
    """El logo de un sponsor: un rectángulo redondeado de su color con el nombre en
    blanco."""
    fill = rgb(color)
    radius = height * 0.25
    text = _text_mask(_letters(name) or "?", (24, 24, width - 24, height - 24))

    def pixel(x: int, y: int) -> Color:
        # Las esquinas redondeadas: afuera del círculo de cada esquina, transparente.
        cx = min(max(x + 0.5, radius), width - radius)
        cy = min(max(y + 0.5, radius), height - radius)
        if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 > radius**2:
            return TRANSPARENT
        return WHITE if text(x, y) else fill

    return png(width, height, pixel)
