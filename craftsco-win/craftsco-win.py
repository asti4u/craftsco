#!/usr/bin/env python3
"""craftsco-win — Windows 11 print driver backend for CRAFTS&CO|4777 (D1N-4777).

How it works as a "driver":
  Any Windows app  ->  Microsoft Print to PDF (custom paper 47.77mm wide)
                  ->  this watcher renders each PDF page to an exact 384px
                      1-bit raster and streams it to the printer in 80-row
                      GS v 0 chunks (the printer has no usable text font).

Transports:
  bt   - direct Bluetooth Classic SPP (RFCOMM channel 1). Needs the printer
         paired in Windows Settings AND Python >= 3.9 (AF_BLUETOOTH on Windows).
  net  - TCP bridge to the Linux box running craftsco-serve.py (port 9100).
  serial - a Bluetooth COM port (if Windows created one for the printer).

Usage:
  python craftsco-win.py                 # watch the print folder forever
  python craftsco-win.py --pdf file.pdf  # print one file now
  python craftsco-win.py --text "Hallo Welt"
  python craftsco-win.py --test-bt       # check the Bluetooth link
Edit settings in craftsco-win.ini next to this script.
"""
import argparse
import base64
import configparser
import io
import json
import os
import socket
import sys
import time

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None
from PIL import Image

CONFIG_NAMES = ("craftsco-win.ini",)

def load_config(path):
    cp = configparser.ConfigParser()
    cp.read(path, encoding="utf-8")
    g = cp["printer"] if cp.has_section("printer") else {}
    return {
        "transport": g.get("transport", "bt").strip().lower(),
        "addr": g.get("addr", "55:55-09-00-04-0B").strip(),
        "channel": int(g.get("channel", "1")),
        "net_host": g.get("net_host", "192.168.178.121"),
        "net_port": int(g.get("net_port", "9100")),
        "serial_port": g.get("serial_port", "COM5"),
        "serial_baud": int(g.get("serial_baud", "9600")),
        "watch_dir": g.get("watch_dir",
                           os.path.join(os.path.expanduser("~"), "Documents", "PrintToPDF")),
        "density": int(g.get("density", "2")),
        "delete_after_print": cp.getboolean("printer", "delete_after_print", fallback=True),
    }

PRINT_PX = 384           # 47.77 mm print head at 203 dpi
BYTES = PRINT_PX // 8
CHUNK_ROWS = 80          # verified 1:1 on this printer family
FEED_DOTS = 80
MAX_ROWS = 4096

# ---------------- raster helpers ----------------

def pack_1bit(img):
    img = img.convert("L")
    return img.point(lambda x: 1 if x < 128 else 0, "1")

def load_image(path):
    img = Image.open(path).convert("L")
    w, h = img.size
    nh = int(h * PRINT_PX / w)
    img = img.resize((PRINT_PX, min(nh, MAX_ROWS)), Image.LANCZOS)
    return pack_1bit(img)

def pdf_pages(path):
    if fitz is None:
        raise RuntimeError("pymupdf not installed: pip install pymupdf")
    doc = fitz.open(path)
    out = []
    for page in doc:
        rect = page.rect
        zoom = PRINT_PX / rect.width if rect.width > 0 else 2.0
        if rect.height * zoom > MAX_ROWS:
            zoom = MAX_ROWS / rect.height
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
        img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        out.append(pack_1bit(img))
    doc.close()
    return out

def render_text(text, font_px=24):
    from PIL import ImageDraw, ImageFont
    font = None
    for cand in ("arial.ttf", "arialbd.ttf", "segoeui.ttf"):
        try:
            font = ImageFont.truetype(cand, font_px)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    asc, desc = font.getmetrics()
    h = asc + desc
    maxc = max(1, int(PRINT_PX / max(font.getlength("M"), 1)))
    lines = []
    for para in text.split("\n"):
        while len(para) > maxc:
            cut = para.rfind(" ", 0, maxc + 1)
            cut = cut if cut > 0 else maxc
            lines.append(para[:cut]); para = para[cut:].lstrip()
        lines.append(para)
    canvas = Image.new("L", (PRINT_PX, h * max(1, len(lines))), 255)
    d = ImageDraw.Draw(canvas); d.fontmode = "1"
    for i, line in enumerate(lines):
        w = d.textlength(line, font=font)
        d.text(((PRINT_PX - w) // 2, i * h), line, fill=0, font=font)
    return pack_1bit(canvas)

# ---------------- transports ----------------

class SerialTransport:
    """RFCOMM over a Windows Bluetooth COM port."""
    def __init__(self, port, baud):
        import serial  # pyserial
        self.port, self.baud = port, baud
        self._serial = serial

    def connect(self):
        s = self._serial.Serial(self.port, self.baud, timeout=3)
        return s

class NetTransport:
    """TCP bridge to craftsco-serve.py on the Linux box (JSON GOPI protocol)."""
    def __init__(self, host, port):
        self.host, self.port = host, port

    def send_pages(self, imgs, density):
        import base64, io
        for img in imgs:
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            req = {"png_b64": base64.b64encode(buf.getvalue()).decode(), "density": density}
            with socket.create_connection((self.host, self.port), timeout=180) as s:
                s.sendall(json.dumps(req).encode() + b"\n")
                resp = json.loads(s.recv(65536).decode())
            if not resp.get("ok"):
                raise RuntimeError(f"bridge error: {resp.get('error', '?')}")

class BluetoothSocket:
    """Native Windows AF_BLUETOOTH RFCOMM (Python >= 3.9, printer paired in Settings)."""
    def __init__(self, addr, channel):
        self.addr, self.channel = addr, channel

    def connect(self):
        if not hasattr(socket, "AF_BLUETOOTH"):
            raise RuntimeError(
                "socket.AF_BLUETOOTH missing -> Python >= 3.9 required for direct Bluetooth")
        s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        s.settimeout(12)
        s.connect((self.addr.replace("-", ":").upper(), self.channel))
        return s

def make_transport(cfg):
    if cfg["transport"] == "bt":
        return BluetoothSocket(cfg["addr"], cfg["channel"])
    if cfg["transport"] == "net":
        return NetTransport(cfg["net_host"], cfg["net_port"])
    if cfg["transport"] == "serial":
        return SerialTransport(cfg["serial_port"], cfg["serial_baud"])
    raise RuntimeError(f"unknown transport {cfg['transport']}")

# ---------------- printer engine (same protocol as the Linux helper) ----------------

def rd(s, secs=1.5):
    try:
        s.settimeout(secs)
    except Exception:
        pass
    try:
        return s.recv(256)
    except Exception:
        return b""

def send_chunk(s, payload):
    for i in range(0, len(payload), 4096):
        s.sendall(payload[i:i + 4096])
        time.sleep(0.02)

def wait_free(s):
    for _ in range(16):
        s.sendall(bytes([0x10, 0xFF, 0x40]))
        d = rd(s, 1.0)
        if not d or not (d[0] & 0x01):
            return True
        time.sleep(0.5)
    return False

def blank_job(s, n):
    s.sendall(b"\x00" * 12); time.sleep(0.05)
    s.sendall(bytes([0x10, 0xFF, 0xFE, 0x01])); time.sleep(0.05)
    send_chunk(s, bytes([0x1D, 0x76, 0x30, 0x00, BYTES, 0x00, n & 0xFF, (n >> 8) & 0xFF]) + b"\x00" * (BYTES * n))
    time.sleep(0.4)
    s.sendall(bytes([0x10, 0xFF, 0xFE, 0x45])); rd(s, 2)

def print_raster(transport, img, density=2):
    """net transport: whole page via the Linux bridge. bt/serial: session per
    portion (<=400 rows; long dense runs overheat the head), chunks inside, cooldown."""
    if isinstance(transport, NetTransport):
        transport.send_pages([img], density)
        return
    portions = (img.height + 399) // 400
    for p in range(portions):
        sub = img.crop((0, p * 400, PRINT_PX, min(img.height, (p + 1) * 400)))
        for attempt in range(3):
            s = None
            try:
                s = transport.connect()
                wait_free(s)
                if attempt > 0:
                    blank_job(s, 80)
                    wait_free(s)
                s.sendall(bytes([0x10, 0xFF, 0x10, 0x00, density])); time.sleep(0.1); rd(s)
                s.sendall(bytes([0x10, 0xFF, 0x84, 0x02])); time.sleep(0.05)
                s.sendall(b"\x00" * 12); time.sleep(0.05)
                s.sendall(bytes([0x10, 0xFF, 0xFE, 0x01])); time.sleep(0.05)
                rows = sub.height; y = 0
                while y < rows:
                    n = min(CHUNK_ROWS, rows - y)
                    header = bytes([0x1D, 0x76, 0x30, 0x00, BYTES, 0x00, n & 0xFF, (n >> 8) & 0xFF])
                    send_chunk(s, header + sub.crop((0, y, PRINT_PX, y + n)).tobytes())
                    time.sleep(0.1)
                    y += n
                s.sendall(bytes([0x1B, 0x4A, FEED_DOTS]))
                time.sleep(0.3)
                time.sleep(0.5)
                s.sendall(bytes([0x10, 0xFF, 0xFE, 0x45])); rd(s, 2)
            except (ConnectionError, OSError) as e:
                print(f"  portion {p + 1} attempt {attempt + 1} failed: {e}", file=sys.stderr)
                time.sleep(3.0 * (attempt + 1))
                continue
            break
        else:
            raise RuntimeError("printer link keeps dropping")
        if p < portions - 1:
            time.sleep(2.5)

# ---------------- job handling ----------------

ACCEPT = (".pdf", ".png", ".jpg", ".jpeg", ".bmp")

def print_file(transport, cfg, path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        imgs = pdf_pages(path)
    else:
        imgs = [load_image(path)]
    for img in imgs:
        print_raster(transport, img, density=cfg["density"])
    if cfg["delete_after_print"]:
        try:
            os.remove(path)
        except OSError:
            pass
    print(f"printed {os.path.basename(path)} ({len(imgs)} page(s), {sum(i.height for i in imgs)} rows)")

def watch(transport, cfg):
    watch_dir = cfg["watch_dir"]
    os.makedirs(watch_dir, exist_ok=True)
    print(f"watching {watch_dir} (transport: {cfg['transport']}) — print anything to 'Microsoft Print to PDF' into this folder")
    known = {}
    while True:
        try:
            for name in sorted(os.listdir(watch_dir)):
                path = os.path.join(watch_dir, name)
                if not os.path.isfile(path) or os.path.splitext(name)[1].lower() not in ACCEPT:
                    continue
                st = os.stat(path)
                key = (st.st_size, int(st.st_mtime))
                if known.get(path) == key:
                    continue
                if time.time() - st.st_mtime < 2:   # file still being written
                    continue
                known[path] = key
                try:
                    print_file(transport, cfg, path)
                except Exception as e:
                    print(f"  failed {name}: {e}", file=sys.stderr)
        except Exception as e:
            print(f"watch error: {e}", file=sys.stderr)
        time.sleep(1.5)

def test_bt(cfg):
    print(f"testing RFCOMM connect to {cfg['addr']} channel {cfg['channel']} ...")
    s = BluetoothSocket(cfg["addr"], cfg["channel"]).connect()
    s.sendall(bytes([0x10, 0xFF, 0x70]))           # DLE 70: printer info query
    d = rd(s, 3)
    s.close()
    print("link OK, printer answered:", d)

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    cfg_path = next((os.path.join(here, n) for n in CONFIG_NAMES
                     if os.path.exists(os.path.join(here, n))), os.path.join(here, CONFIG_NAMES[0]))
    cfg = load_config(cfg_path)

    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", help="print one PDF now")
    ap.add_argument("--image", help="print one image now")
    ap.add_argument("--text", help="print a text line now")
    ap.add_argument("--test-bt", action="store_true", help="test Bluetooth RFCOMM link")
    ap.add_argument("--dir", help="watch a specific folder instead of the ini watch_dir")
    args = ap.parse_args()

    if args.test_bt:
        test_bt(cfg); return
    transport = make_transport(cfg)
    if args.pdf:
        print_file(transport, cfg, args.pdf)
    elif args.image:
        print_file(transport, cfg, args.image)
    elif args.text:
        print_raster(transport, render_text(args.text), density=cfg["density"])
    else:
        watch(transport, cfg)

if __name__ == "__main__":
    main()
