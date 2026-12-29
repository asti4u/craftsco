#!/usr/bin/env python3.12
"""craftsco-serve — print bridge on the Linux box (TCP :9100).

Protocol: one JSON object per connection, newline-terminated:
  {"png_b64": "<base64 1-bit/gray PNG>", "density": 2}
  {"file": "<path on this machine>", "density": 2}
  {"text": "...", "bold": false, "font": 24}
Renders (PNG scaled to exact 384px width) and prints via craftsco-print.py.
"""
import base64, io, json, socket, sys, traceback, importlib.util
from PIL import Image

spec = importlib.util.spec_from_file_location("cp", "/home/asti/bin/craftsco-print.py")
cp = importlib.util.module_from_spec(spec); spec.loader.exec_module(cp)

def load_pdf(path):
    import pymupdf as fitz
    doc = fitz.open(path)
    imgs = [cp.pdf_page_to_img(pg) for pg in doc]
    doc.close()
    return imgs

def load(path):
    if path.lower().endswith(".pdf"):
        return load_pdf(path)
    return [cp.load_image(path, dither=False, invert=False)]

def raster_from_b64(b64):
    img = Image.open(io.BytesIO(base64.b64decode(b64)))
    w, h = img.size
    nh = max(1, int(h * cp.PRINT_PX / w))
    img = img.convert("L").resize((cp.PRINT_PX, nh), Image.LANCZOS)
    return cp.pack_1bit(img)

srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("0.0.0.0", 9100)); srv.listen(5)
print("craftsco-serve on 0.0.0.0:9100", flush=True)

while True:
    c, addr = srv.accept()
    try:
        c.settimeout(180)
        data = b""
        while b"\n" not in data:
            chunk = c.recv(65536)
            if not chunk:
                break
            data += chunk
        req = json.loads(data.decode())
        density = int(req.get("density", 2))
        pages = 0
        if "png_b64" in req:
            cp.print_raster(raster_from_b64(req["png_b64"]), density=density)
            pages = 1
        elif "file" in req:
            for img in load(req["file"]):
                cp.print_raster(img, density=density)
                pages += 1
        elif "text" in req:
            from PIL import ImageFont
            font = ImageFont.truetype(cp.FONT, int(req.get("font", 24)))
            lines = cp.wrap(req["text"], int(cp.PRINT_PX / font.getlength("M")))
            cp.print_raster(cp.render_text(lines, int(req.get("font", 24)),
                                           bool(req.get("bold")), False), density=density)
            pages = 1
        else:
            raise ValueError("no png_b64/file/text in request")
        c.sendall(json.dumps({"ok": True, "pages": pages}).encode() + b"\n")
    except Exception:
        try:
            c.sendall(json.dumps({"ok": False, "error": traceback.format_exc()[-400:]}).encode() + b"\n")
        except Exception:
            pass
    finally:
        c.close()
