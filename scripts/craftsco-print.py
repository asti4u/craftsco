#!/usr/bin/env python3.12
"""craftsco-print — print text/images on the CRAFTS&CO|4777 (D1N-4777)
Bluetooth thermal printer. Everything is rendered to a 384px 1-bit raster
(the printer's built-in font is useless) and sent in <=40-row GS v 0 chunks.

Usage:
  craftsco-print.py [--bold] [--double] [--font N] [--width N] "line 1" "line 2" ...
  somecommand | craftsco-print.py
  craftsco-print.py --image photo.png [--dither] [--invert]
"""
import argparse, socket, sys, time
from PIL import Image, ImageDraw, ImageFont

ADDR = "55:55:09:00:04:0B"
CH = 1
PRINT_PX = 384          # calibrated: wb=48 works, wb=56/58 rejected
BYTES = PRINT_PX // 8
CHUNK_ROWS = 40         # per-GS-v0-block limit (row buffer); blocks print gapless
FEED_DOTS = 80
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

def connect():
    s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
    s.settimeout(12)
    s.connect((ADDR, CH))
    return s

def rd(s, secs=1.5):
    s.settimeout(secs)
    try: return s.recv(256)
    except Exception: return b""

def send_chunk(s, payload):
    for i in range(0, len(payload), 4096):
        s.sendall(payload[i:i+4096])
        time.sleep(0.02)

def wait_free(s):
    """Poll status 10 FF 40 until 'is printing' bit is clear (max ~8 s)."""
    for _ in range(16):
        s.sendall(bytes([0x10, 0xFF, 0x40]))
        d = rd(s, 1.0)
        if not d or not (d[0] & 0x01):
            return True
        time.sleep(0.5)
    return False

def blank_job(s, n):
    """Send an all-white raster job of n rows: completes/flushes any half-received
    raster left in the printer buffer after a dropped link."""
    s.sendall(b"\x00" * 12); time.sleep(0.05)
    s.sendall(bytes([0x10, 0xFF, 0xFE, 0x01])); time.sleep(0.05)
    send_chunk(s, bytes([0x1D, 0x76, 0x30, 0x00, BYTES, 0x00, n & 0xFF, (n >> 8) & 0xFF]) + b"\x00" * (BYTES * n))
    time.sleep(0.4)
    s.sendall(bytes([0x10, 0xFF, 0xFE, 0x45])); rd(s, 2)

def send_raster_chunks(s, img, density):
    """Send a whole 384px image in ONE session as gapless <=CHUNK_ROWS GS v 0
    blocks; feed only once at the end (inter-chunk feeds left visible 3 mm gaps)."""
    rows = img.height
    y = 0
    while y < rows:
        n = min(CHUNK_ROWS, rows - y)
        header = bytes([0x1D, 0x76, 0x30, 0x00, BYTES, 0x00, n & 0xFF, (n >> 8) & 0xFF])
        send_chunk(s, header + img.crop((0, y, PRINT_PX, y + n)).tobytes())
        time.sleep(0.1)
        y += n
    s.sendall(bytes([0x1B, 0x4A, FEED_DOTS]))
    time.sleep(0.3)

def print_raster(img, density=2):
    """img: PIL mode '1', width 384. Session per portion (<=400 rows: dense long
    runs overheat the head and drop the RFCOMM link), chunks inside each session,
    cooldown between portions; on a dropped link the partial raster is flushed."""
    portions = (img.height + 399) // 400
    for p in range(portions):
        sub = img.crop((0, p * 400, PRINT_PX, min(img.height, (p + 1) * 400)))
        for attempt in range(3):
            s = None
            try:
                s = connect()
                wait_free(s)
                if attempt > 0:
                    blank_job(s, 80)     # drain stale partial raster
                    wait_free(s)
                s.sendall(bytes([0x10, 0xFF, 0x10, 0x00, density])); time.sleep(0.1); rd(s)
                s.sendall(bytes([0x10, 0xFF, 0x84, 0x02])); time.sleep(0.05)  # paper continuous
                s.sendall(b"\x00" * 12); time.sleep(0.05)                     # wakeup
                s.sendall(bytes([0x10, 0xFF, 0xFE, 0x01])); time.sleep(0.05)  # enable
                send_raster_chunks(s, sub, density)
                time.sleep(0.5)
                s.sendall(bytes([0x10, 0xFF, 0xFE, 0x45])); rd(s, 2)          # stop
            except (ConnectionError, OSError) as e:
                print(f"  portion {p+1} attempt {attempt+1} failed: {e}", file=sys.stderr)
                time.sleep(3.0 * (attempt + 1))
                continue
            break
        else:
            raise RuntimeError("printer link keeps dropping")
        if p < portions - 1:
            time.sleep(2.5)   # head cooldown between portions

def pack_1bit(img):
    img = img.convert("L")
    return img.point(lambda x: 1 if x < 128 else 0, "1")

def wrap(text, maxc):
    out = []
    for para in text.split("\n"):
        while len(para) > maxc:
            cut = para.rfind(" ", 0, maxc + 1)
            cut = cut if cut > 0 else maxc
            out.append(para[:cut]); para = para[cut:].lstrip()
        out.append(para)
    return out

def render_text(lines, font_px, bold, double):
    weight = "bold" if bold else "regular"
    font = ImageFont.truetype(FONT, font_px)
    if bold:
        try:
            font = ImageFont.truetype(FONT.replace(".ttf", "-Bold.ttf"), font_px)
        except Exception:
            pass
    asc, desc = font.getmetrics()
    h = asc + desc
    canvas = Image.new("L", (PRINT_PX, h * len(lines)), 255)
    d = ImageDraw.Draw(canvas); d.fontmode = "1"
    for i, line in enumerate(lines):
        f = font
        w = d.textlength(line, font=f)
        while w > PRINT_PX and f.size > 8:   # shrink-to-fit
            f = ImageFont.truetype(FONT if not bold else FONT.replace(".ttf", "-Bold.ttf"), f.size - 1)
            w = d.textlength(line, font=f)
        d.text(((PRINT_PX - w) // 2, i * h), line, fill=0, font=f)
    if double:
        canvas = canvas.resize((PRINT_PX, canvas.height * 2), Image.NEAREST)
    return pack_1bit(canvas)

def load_image(path, dither, invert):
    img = Image.open(path).convert("L")
    w, h = img.size
    nh = int(h * PRINT_PX / w)
    img = img.resize((PRINT_PX, nh), Image.LANCZOS)
    if nh > 4096:
        img = img.crop((0, 0, PRINT_PX, 4096))
    if invert:
        from PIL import ImageOps
        img = ImageOps.invert(img)
    if dither:
        return img.convert("1", dither=Image.FLOYDSTEINBERG)
    return pack_1bit(img)

def pdf_page_to_img(page):
    """PyMuPDF page -> 384px-wide 1-bit raster (47.77mm paper maps to 1:1)."""
    import pymupdf as fitz
    rect = page.rect
    zoom = PRINT_PX / rect.width if rect.width > 0 else 2.0
    if rect.height * zoom > 4096:
        zoom = 4096 / rect.height
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    return pack_1bit(img)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="*", help="lines to print")
    ap.add_argument("--image", help="print image file instead of text")
    ap.add_argument("--font", type=int, default=24, help="font px (default 24 ~3 mm tall)")
    ap.add_argument("--width", type=int, help="wrap width in chars (default: from font)")
    ap.add_argument("--bold", action="store_true")
    ap.add_argument("--double", action="store_true", help="double row height (large text)")
    ap.add_argument("--dither", action="store_true")
    ap.add_argument("--invert", action="store_true")
    ap.add_argument("--density", type=int, default=2, choices=[0, 1, 2])
    args = ap.parse_args()

    if args.image:
        img = load_image(args.image, args.dither, args.invert)
    else:
        text = "\n".join(args.text) if args.text else sys.stdin.read()
        if not text.strip():
            print("no input", file=sys.stderr); sys.exit(1)
        font = ImageFont.truetype(FONT, args.font)
        cw = font.getlength("M")
        maxc = args.width or int(PRINT_PX / max(cw, 1))
        lines = wrap(text.rstrip("\n"), maxc)
        img = render_text(lines, args.font, args.bold, args.double)

    print_raster(img, density=args.density)
    print(f"printed {img.height} raster rows (~{img.height * 0.125:.1f} mm of paper)")

if __name__ == "__main__":
    main()
