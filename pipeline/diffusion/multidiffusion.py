"""MultiDiffusion för en första Yadong-omritning.

En tile, inte hela staden. RTX 5070 med 12 GB: fönster 768–1024 px,
överlapp 128–256 px. Prompten är fast. Qwen-vikter laddas inte ner.
Saknas ett Cesium-färgpass används en lokal dummy-flygbild.

Kör från repots rot:

    python diffusion/multidiffusion.py
    python diffusion/multidiffusion.py --check
"""

from __future__ import annotations

import argparse
import importlib.util
import struct
import sys
import zlib
from array import array
from pathlib import Path


PROMPT = "Redraw this aerial view as detailed isometric pixel art."

WINDOW_MIN = 768
WINDOW_MAX = 1024
OVERLAP_MIN = 128
OVERLAP_MAX = 256
TILE_MIN = 1024
TILE_MAX = 1280
DEFAULT_TILE = 1024
DEFAULT_STEPS = 4

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out"


def window_origins(length: int, window: int, overlap: int) -> list[int]:
    """Överlappande fönster. Sista fönstret ligger kant i kant med bilden."""
    if length <= 0 or window <= 0:
        raise ValueError("ogiltig storlek")
    if window > length:
        raise ValueError("fönstret får inte vara större än tilen")
    if overlap < 1 or overlap >= window:
        raise ValueError("överlapp måste vara minst 1 och mindre än fönstret")
    if length == window:
        return [0]
    stride = window - overlap
    origins = [0]
    pos = 0
    while pos + window < length:
        nxt = pos + stride
        if nxt + window > length:
            nxt = length - window
        if nxt <= pos:
            break
        origins.append(nxt)
        pos = nxt
    return origins


def validate_rtx(window: int, overlap: int, tile: int) -> None:
    """Avvisa allt som inte ryms i en 5070-tile. Inte hela staden."""
    if tile < TILE_MIN or tile > TILE_MAX:
        raise ValueError(
            f"första omritningen tar en tile på {TILE_MIN}–{TILE_MAX} px, fick {tile}"
        )
    if window < WINDOW_MIN or window > WINDOW_MAX:
        raise ValueError(
            f"fönster måste vara {WINDOW_MIN}–{WINDOW_MAX} px, fick {window}"
        )
    if overlap < OVERLAP_MIN or overlap > OVERLAP_MAX:
        raise ValueError(
            f"överlapp måste vara {OVERLAP_MIN}–{OVERLAP_MAX} px, fick {overlap}"
        )
    if overlap >= window or window > tile:
        raise ValueError("fönstret ryms inte i tilen med det här överlappet")


def params_for_tile(size: int) -> tuple[int, int]:
    """768/128 på 1024 px så fyra fönster faktiskt överlappar. 1024/256 på större tile."""
    validate_rtx(WINDOW_MIN, OVERLAP_MIN, TILE_MIN if size < TILE_MIN else min(size, TILE_MAX))
    if size < TILE_MIN or size > TILE_MAX:
        raise ValueError(
            f"första omritningen tar en tile på {TILE_MIN}–{TILE_MAX} px, fick {size}"
        )
    if size <= TILE_MIN:
        return WINDOW_MIN, OVERLAP_MIN
    return WINDOW_MAX, OVERLAP_MAX


def load_style_lora() -> object:
    path = ROOT / "style-lora" / "placeholder.py"
    if not path.is_file():
        return _MissingLora()
    spec = importlib.util.spec_from_file_location("style_lora_placeholder", path)
    if spec is None or spec.loader is None:
        return _MissingLora()
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.StyleLoraPlaceholder(path.parent)


class _MissingLora:
    weight_path = None

    def apply(self, pipeline: object | None) -> dict[str, object]:
        return {
            "status": "passthrough",
            "loaded": False,
            "weight_path": None,
            "pipeline": pipeline is not None,
        }


def _paeth(left: int, up: int, up_left: int) -> int:
    estimate = left + up - up_left
    dl = abs(estimate - left)
    du = abs(estimate - up)
    dul = abs(estimate - up_left)
    if dl <= du and dl <= dul:
        return left
    if du <= dul:
        return up
    return up_left


def read_png(path: Path) -> tuple[bytearray, int, int, int]:
    """8-bit grå, RGB eller RGBA, utan interlace. Ingen extern bildmodul."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"inte en png: {path}")
    pos = 8
    width = height = color_type = None
    idat: list[bytes] = []
    while pos + 12 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        kind = data[pos : pos + 4]
        pos += 4
        chunk = data[pos : pos + length]
        pos += length
        expected = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        actual = zlib.crc32(chunk, zlib.crc32(kind)) & 0xFFFFFFFF
        if actual != expected:
            raise ValueError(f"crc-fel i {kind!r}")
        if kind == b"IHDR":
            width, height, bit, color_type, comp, filt, inter = struct.unpack(">IIBBBBB", chunk)
            if bit != 8 or comp != 0 or filt != 0 or inter != 0:
                raise ValueError("png måste vara 8-bit, utan interlace")
            if color_type not in (0, 2, 6):
                raise ValueError("png måste vara grå, RGB eller RGBA")
        elif kind == b"IDAT":
            idat.append(chunk)
        elif kind == b"IEND":
            break
    if width is None or height is None or color_type is None or not idat:
        raise ValueError(f"ofullständig png: {path}")
    channels = {0: 1, 2: 3, 6: 4}[color_type]
    raw = zlib.decompress(b"".join(idat))
    stride = width * channels
    out = bytearray(width * height * channels)
    prev = bytearray(stride)
    cursor = 0
    for y in range(height):
        if cursor + 1 + stride > len(raw):
            raise ValueError("png-raden är avklippt")
        filter_type = raw[cursor]
        cursor += 1
        row = raw[cursor : cursor + stride]
        cursor += stride
        recon = bytearray(stride)
        for x in range(stride):
            left = recon[x - channels] if x >= channels else 0
            up = prev[x]
            up_left = prev[x - channels] if x >= channels else 0
            sample = row[x]
            if filter_type == 0:
                value = sample
            elif filter_type == 1:
                value = (sample + left) & 255
            elif filter_type == 2:
                value = (sample + up) & 255
            elif filter_type == 3:
                value = (sample + ((left + up) // 2)) & 255
            elif filter_type == 4:
                value = (sample + _paeth(left, up, up_left)) & 255
            else:
                raise ValueError(f"okänt png-filter {filter_type}")
            recon[x] = value
        prev = recon
        out[y * stride : (y + 1) * stride] = recon
    return out, width, height, channels


def write_png(path: Path, rgb: bytearray, size: int) -> None:
    if len(rgb) != size * size * 3:
        raise ValueError("färgbufferten har fel längd")
    stride = size * 3
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        raw.extend(rgb[y * stride : (y + 1) * stride])
    compressed = zlib.compress(bytes(raw), 9)

    def chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(payload, zlib.crc32(kind)) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def _rgb_of(packed: bytearray, width: int, height: int, channels: int) -> bytearray:
    if channels == 3:
        return packed
    count = width * height
    rgb = bytearray(count * 3)
    if channels == 4:
        for i in range(count):
            src = i * 4
            dst = i * 3
            rgb[dst : dst + 3] = packed[src : src + 3]
        return rgb
    raise ValueError("färgpasset måste vara RGB eller RGBA")


def _height_of(packed: bytearray, width: int, height: int, channels: int) -> bytearray:
    count = width * height
    out = bytearray(count)
    if channels == 1:
        out[:] = packed
        return out
    step = channels
    for i in range(count):
        src = i * step
        out[i] = (packed[src] * 3 + packed[src + 1] * 6 + packed[src + 2]) // 10
    return out


def dummy_aerial(size: int) -> tuple[bytearray, bytearray]:
    """Flygbild att omrita när Cesium-passet inte finns. Inte ett riktigt ortofoto."""
    color = bytearray(size * size * 3)
    height = bytearray(size * size)
    block = 96
    road = 12
    for y in range(size):
        for x in range(size):
            i = y * size + x
            cell_x = x // block
            cell_y = y // block
            on_road = (x % block) < road or (y % block) < road
            water = x < size // 5 and y > size * 3 // 5
            park = (size * 5 // 8) < x < (size * 13 // 16) and (size // 8) < y < (size * 3 // 8)
            if water:
                red, green, blue, high = 36, 96, 128, 8
            elif on_road:
                red, green, blue, high = 78, 78, 82, 18
            elif park:
                red, green, blue, high = 64, 124, 72, 36
            else:
                tone = 150 + ((cell_x * 17 + cell_y * 29) % 70)
                red = tone
                green = max(0, tone - 28 + (cell_x % 3) * 10)
                blue = 110 + (cell_y % 5) * 12
                high = 90 + ((cell_x * 13 + cell_y * 11) % 140)
            o = i * 3
            color[o] = red
            color[o + 1] = green
            color[o + 2] = blue
            height[i] = high
    return color, height


def _noise(color: bytearray, seed: int) -> bytearray:
    noisy = bytearray(color)
    count = len(color) // 3
    for i in range(count):
        delta = ((i * 17 + seed) % 31) - 15
        o = i * 3
        for channel in range(3):
            value = noisy[o + channel] + delta
            if value < 0:
                value = 0
            elif value > 255:
                value = 255
            noisy[o + channel] = value
    return noisy


def _x0_pixel(red: int, green: int, blue: int, high: int) -> tuple[int, int, int]:
    """Höjden styr ett enkelt isometriskt ljus. Kvantisering håller detaljen, inte 16-bit."""
    light = 176 + (high * 79) // 255
    values = []
    for channel in (red, green, blue):
        shaded = channel * light // 255
        if shaded > 255:
            shaded = 255
        values.append(shaded & ~7)
    return values[0], values[1], values[2]


def redraw_tile(
    color: bytearray,
    height: bytearray,
    size: int,
    window: int,
    overlap: int,
    steps: int,
    prompt: str,
) -> bytearray:
    """Diffusionsloopen: varje steg skattar x0 per fönster och medelvärdesbildar överlapp."""
    if prompt != PROMPT:
        raise ValueError("prompten ska vara den enkla Yadong-raden")
    if steps < 1:
        raise ValueError("minst ett steg")
    if len(color) != size * size * 3 or len(height) != size * size:
        raise ValueError("färg- och höjdpasset måste täcka samma kvadrat")
    validate_rtx(window, overlap, size)
    origins = window_origins(size, window, overlap)
    current = _noise(color, seed=5070)
    count_pixels = size * size
    for step in range(steps):
        acc_r = array("I", b"\x00" * (count_pixels * 4))
        acc_g = array("I", b"\x00" * (count_pixels * 4))
        acc_b = array("I", b"\x00" * (count_pixels * 4))
        cover = array("H", b"\x00" * (count_pixels * 2))
        for y0 in origins:
            for x0 in origins:
                _accumulate(acc_r, acc_g, acc_b, cover, color, height, x0, y0, window, size)
        toward = step + 1
        fused = bytearray(count_pixels * 3)
        for i in range(count_pixels):
            covered = cover[i]
            if covered == 0:
                raise RuntimeError(f"pixel {i} saknar fönster")
            target_r = acc_r[i] // covered
            target_g = acc_g[i] // covered
            target_b = acc_b[i] // covered
            src = i * 3
            fused[src] = _approach(current[src], target_r, toward, steps)
            fused[src + 1] = _approach(current[src + 1], target_g, toward, steps)
            fused[src + 2] = _approach(current[src + 2], target_b, toward, steps)
        current = fused
    return current


def _accumulate(
    acc_r: array,
    acc_g: array,
    acc_b: array,
    cover: array,
    color: bytearray,
    height: bytearray,
    x0: int,
    y0: int,
    window: int,
    size: int,
) -> None:
    for yy in range(window):
        row = (y0 + yy) * size + x0
        for xx in range(window):
            i = row + xx
            src = i * 3
            red, green, blue = _x0_pixel(color[src], color[src + 1], color[src + 2], height[i])
            acc_r[i] += red
            acc_g[i] += green
            acc_b[i] += blue
            cover[i] += 1


def _approach(current: int, target: int, toward: int, steps: int) -> int:
    """Scheduler-plats. Sista steget landar på den sammanslagna x0-skattningen."""
    value = current + (target - current) * toward // steps
    if value < 0:
        return 0
    if value > 255:
        return 255
    return value


def fuse_scalar(size: int, origins: list[int], window: int, predict) -> list[int]:
    """Samma medelvärde som loopen, i en kanal. Används av självkontrollen."""
    acc = [0] * size
    cover = [0] * size
    for origin in origins:
        for x in range(origin, origin + window):
            acc[x] += predict(x, origin)
            cover[x] += 1
    if any(item == 0 for item in cover):
        raise RuntimeError("ett fönster täcker inte hela raden")
    return [acc[i] // cover[i] for i in range(size)]


def self_check() -> None:
    if PROMPT != "Redraw this aerial view as detailed isometric pixel art.":
        raise AssertionError("fel prompt")
    if window_origins(1024, 768, 128) != [0, 256]:
        raise AssertionError(f"oväntade fönster på 1024: {window_origins(1024, 768, 128)}")
    if window_origins(1280, 768, 256) != [0, 512]:
        raise AssertionError("oväntade fönster på 1280")
    if window_origins(1024, 1024, 128) != [0]:
        raise AssertionError("ett fönster som fyller tilen ska inte delas")
    if params_for_tile(1024) != (768, 128):
        raise AssertionError("1024-tilen ska köra 768/128")
    if params_for_tile(1280) != (1024, 256):
        raise AssertionError("1280-tilen ska köra 1024/256")
    validate_rtx(768, 128, 1024)
    validate_rtx(1024, 256, 1280)
    for bad in ((512, 64, 1024), (768, 32, 1024), (768, 128, 4096), (2048, 128, 1024)):
        try:
            validate_rtx(*bad)
        except ValueError:
            continue
        raise AssertionError(f"borde avvisas: {bad}")
    origins = window_origins(4, 3, 1)
    if origins != [0, 1]:
        raise AssertionError("litet överlappstest fick fel origo")
    fused = fuse_scalar(4, origins, 3, lambda _x, origin: 10 if origin == 0 else 40)
    if fused != [10, 25, 25, 40]:
        raise AssertionError(f"överlappet medelvärdesbildades inte: {fused}")
    if array("I").itemsize != 4 or array("H").itemsize != 2:
        raise AssertionError("array-storlek passar inte fönsterackumulatorn")


def _load_pair(color_path: Path | None, height_path: Path | None) -> tuple[bytearray, bytearray, int, str]:
    if color_path is None:
        color, height = dummy_aerial(DEFAULT_TILE)
        return color, height, DEFAULT_TILE, "dummy"
    packed, width, height, channels = read_png(color_path)
    if width != height:
        raise ValueError("färgpasset måste vara kvadratiskt")
    color = _rgb_of(packed, width, height, channels)
    if height_path is None:
        high = _height_of(packed, width, height, channels)
    else:
        raw, hw, hh, hc = read_png(height_path)
        if (hw, hh) != (width, height):
            raise ValueError("höjdpasset måste ha samma mått som färgpasset")
        high = _height_of(raw, hw, hh, hc)
    return color, high, width, "color-pass"


def run_first_redraw(
    color_path: Path | None = None,
    height_path: Path | None = None,
    steps: int = DEFAULT_STEPS,
) -> dict[str, object]:
    self_check()
    color, height, size, source = _load_pair(color_path, height_path)
    window, overlap = params_for_tile(size)
    lora = load_style_lora()
    lora_state = lora.apply(None)
    image = redraw_tile(color, height, size, window, overlap, steps, PROMPT)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    redraw_path = OUT_DIR / f"forsta-omritning-{size}.png"
    write_png(redraw_path, image, size)
    aerial_path = None
    if source == "dummy":
        aerial_path = OUT_DIR / f"dummy-flygbild-{size}.png"
        write_png(aerial_path, color, size)
    return {
        "prompt": PROMPT,
        "source": source,
        "tile": size,
        "window": window,
        "overlap": overlap,
        "steps": steps,
        "windows": window_origins(size, window, overlap),
        "style_lora": lora_state,
        "qwen": "inte-nedladdad-dummy-denoiser",
        "redraw": str(redraw_path),
        "aerial": None if aerial_path is None else str(aerial_path),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="En MultiDiffusion-tile, Yadong-omritning")
    parser.add_argument("--check", action="store_true", help="prova fönster och överlapp, rita ingen tile")
    parser.add_argument("--color", type=Path, help="lokalt färgpass (png) i stället för dummy")
    parser.add_argument("--height", type=Path, help="lokalt höjdpass (png), samma mått som färgpasset")
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS)
    args = parser.parse_args(argv)
    if args.check:
        self_check()
        print("Självkontroll ok.")
        print(f"prompt: {PROMPT}")
        print("tile 1024: fönster 768, överlapp 128, origo 0 och 256")
        return 0
    result = run_first_redraw(args.color, args.height, args.steps)
    print("Första omritningen klar.")
    print(f"prompt: {result['prompt']}")
    print(f"källa: {result['source']}")
    print(f"tile: {result['tile']} px")
    print(f"fönster: {result['window']} px")
    print(f"överlapp: {result['overlap']} px")
    print(f"fönsterorigo: {result['windows']}")
    print(f"steg: {result['steps']}")
    print(f"style-lora: {result['style_lora']}")
    print(f"qwen: {result['qwen']}")
    print(f"bild: {result['redraw']}")
    if result["aerial"]:
        print(f"dummy: {result['aerial']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
