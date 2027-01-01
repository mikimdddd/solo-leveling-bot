import os
import threading
import traceback
from http.server import HTTPServer, BaseHTTPRequestHandler

def load_and_fix_bot():
    with open("bot.py", "r", encoding="utf-8") as f:
        lines = f.read().replace("\t", "    ").splitlines()

    # مرحله ۱: اصلاح فاصله‌های اضافی بخش دکمه‌های گیت (f_atk)
    start_f = None
    for i, line in enumerate(lines):
        if 'if data in ("f_atk"' in line:
            start_f = i
            break
    if start_f is not None:
        orig_indent = len(lines[start_f]) - len(lines[start_f].lstrip(" "))
        if orig_indent > 4:
            shift = orig_indent - 4
            for i in range(start_f, len(lines)):
                line = lines[i]
                if not line.strip():
                    continue
                cur_indent = len(line) - len(line.lstrip(" "))
                if i > start_f and cur_indent < orig_indent:
                    break
                if line.startswith(" " * shift):
                    lines[i] = line[shift:]

    # مرحله ۲: اطمینان از اینکه خط gratk دقیقاً ۴ فاصله داره
    for i, line in enumerate(lines):
        if 'if data.startswith(("gratk:"' in line:
            lines[i] = "    " + line.lstrip(" ")
            break

    return "\n".join(lines) + "\n"

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

def run_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), HealthHandler).serve_forever()

threading.Thread(target=run_server, daemon=True).start()

try:
    fixed_code = load_and_fix_bot()
    ns = {"__name__": "bot_module"}
    exec(compile(fixed_code, "bot.py", "exec"), ns)
    ns["main"]()
except Exception:
    traceback.print_exc()
