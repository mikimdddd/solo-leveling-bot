import os
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

def fix_bot():
    if not os.path.exists("bot.py"):
        return
    with open("bot.py", "r", encoding="utf-8") as f:
        lines = f.read().replace("\t", "    ").splitlines()
    start = None
    for i, l in enumerate(lines):
        if 'if data in ("f_atk"' in l:
            start = i
            break
    if start is not None:
        lead = len(lines[start]) - len(lines[start].lstrip(" "))
        shift = lead - 4
        if shift > 0:
            end = len(lines)
            for j in range(start + 1, len(lines)):
                if 'if data.startswith(("gratk:"' in lines[j]:
                    end = j
                    break
            for i in range(start, end):
                if lines[i].startswith(" " * shift):
                    lines[i] = lines[i][shift:]
            with open("bot.py", "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")

fix_bot()
import bot

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

def run_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), HealthHandler).serve_forever()

threading.Thread(target=run_server, daemon=True).start()
bot.main()
