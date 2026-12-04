# -*- coding: utf-8 -*-
"""本地转发：浏览器只连 127.0.0.1，key 由本脚本从 .env 读，不落浏览器、不进对话。
用途：验证页面的 AI 抽取真实链路（fetch / 解析 / 判分 / 报告）。"""
import json, io, os, sys, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV = r"D:\work\.env"
KEY = None
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
for line in io.open(ENV, encoding="utf-8", errors="ignore"):
    s = line.strip()
    if s.startswith("DASHSCOPE_API_KEY="):
        KEY = s.split("=", 1)[1].strip().strip('"').strip("'")
    if s.startswith("DASHSCOPE_BASE="):
        BASE = s.split("=", 1)[1].strip().strip('"').strip("'")
BASE = BASE.rstrip("/")
# 走系统代理（用户已开），比直连稳
OPENER = urllib.request.build_opener()
OPENER_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "content-type, authorization",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Max-Age": "600",
}


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        for k, v in CORS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204)

    def do_POST(self):
        if not self.path.endswith("/chat/completions"):
            self._send(404, b'{"error":"not found"}')
            return
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        last = None
        for attempt, opener in enumerate((OPENER, OPENER, OPENER_DIRECT)):
            try:
                req = urllib.request.Request(
                    BASE + "/chat/completions",
                    data=raw,
                    headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY},
                )
                r = opener.open(req, timeout=90)
                body = r.read()
                self._send(r.status, body)
                return
            except urllib.error.HTTPError as e:
                # 4xx 是请求本身的问题，重试没用
                if 400 <= e.code < 500:
                    self._send(e.code, e.read()[:800])
                    return
                last = e
            except Exception as e:
                last = e
            time.sleep(0.8 * (attempt + 1))
        self._send(502, json.dumps({"error": type(last).__name__ + ": " + str(last)[:200]}).encode())


if __name__ == "__main__":
    if not KEY:
        print("no key"); sys.exit(1)
    port = 8799
    print("proxy on 127.0.0.1:%d -> %s (key len %d)" % (port, BASE, len(KEY)))
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
