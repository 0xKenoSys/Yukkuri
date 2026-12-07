#!/usr/bin/env python3
"""本地实时预览

用法:
    python3 tools/preview.py            然后开 http://localhost:8000
    python3 tools/preview.py 8080       换端口

做三件事:
  1. 把 dist/ 当网站跑起来 (不让浏览器缓存, 手机同一网络下也能开).
  2. 盯着 script/ 和 player/: 文件一保存, 自动重新导出.
  3. 导出完, 已经打开的页面自己刷新, 停在原来那一句.
只在预览时往页面里临时加一小段自动刷新的脚本, 不会写进 dist/, 不影响线上.
"""
import http.server
import os
import socket
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
WATCH = [os.path.join(ROOT, "script"), os.path.join(ROOT, "player")]
EXPORT = [sys.executable, os.path.join(ROOT, "tools", "exports", "export_json.py")]
RELOAD = (b"<script>(function(){var v=null;setInterval(function(){fetch('/__v').then(function(r){return r.text()})"
          b".then(function(t){if(v===null)v=t;else if(t!==v)location.reload()}).catch(function(){})},1000)})()</script>")
version = 0


def snapshot():
    snap = {}
    for d in WATCH:
        for base, _, names in os.walk(d):
            for n in names:
                if n.startswith(".") or n.endswith(".bak") or n.endswith("~"):
                    continue
                p = os.path.join(base, n)
                try:
                    snap[p] = os.path.getmtime(p)
                except OSError:
                    pass
    return snap


def export():
    global version
    r = subprocess.run(EXPORT, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip().splitlines()
    print(time.strftime("[%H:%M:%S]"), out[0] if out else "已导出", flush=True)
    for line in out[1:]:
        if line.lstrip().startswith("!") or r.returncode:
            print("   ", line, flush=True)
    version += 1


def watch():
    last = snapshot()
    while True:
        time.sleep(0.7)
        now = snapshot()
        if now != last:
            time.sleep(0.3)             # 等编辑器把文件写完
            last = snapshot()
            export()


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=DIST, **k)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path = self.path.split("?")[0].split("#")[0]
        if path == "/__v":
            body = str(version).encode()
        elif path in ("/", "/index.html"):
            with open(os.path.join(DIST, "index.html"), "rb") as f:
                body = f.read().replace(b"</body>", RELOAD + b"</body>")
        else:
            return super().do_GET()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8" if path != "/__v" else "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    export()
    threading.Thread(target=watch, daemon=True).start()
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"电脑上:  http://localhost:{port}")
    ip = lan_ip()
    if ip:
        print(f"手机上:  http://{ip}:{port}   (同一个 Wi-Fi 或热点下)")
    print("改 script/ 或 player/ 里的文件并保存, 页面会自己刷新. Ctrl-C 结束.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
