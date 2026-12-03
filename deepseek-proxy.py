#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local DeepSeek/OpenAI-compatible proxy.

The browser never sees the API key. Put it in .env next to this file:
    DEEPSEEK_API_KEY=sk-...
The proxy reads .env on every request, so you do not need to restart it after
filling in the key. It only listens on 127.0.0.1 by default.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
DEFAULT_API_URL = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-chat"
MAX_BODY_BYTES = 2 * 1024 * 1024


def load_env():
    data = {}
    try:
        text = ENV_FILE.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return data
    except OSError:
        return data
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        data[key] = value
    return data


def setting(name, default=""):
    value = os.environ.get(name)
    if value is not None and value != "":
        return value
    return load_env().get(name, default) or default


def save_api_key(api_key):
    lines = []
    if ENV_FILE.exists():
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    replaced = False
    output = []
    for line in lines:
        if line.strip().startswith("DEEPSEEK_API_KEY="):
            if not replaced:
                output.append("DEEPSEEK_API_KEY=" + api_key)
                replaced = True
            continue
        output.append(line)
    if not replaced:
        output.append("DEEPSEEK_API_KEY=" + api_key)
    temp = ENV_FILE.with_name(".env.tmp")
    temp.write_text("\n".join(output) + "\n", encoding="utf-8")
    os.chmod(temp, 0o600)
    os.replace(temp, ENV_FILE)

SETUP_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DeepSeek Key 设置</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin:0; min-height:100vh; display:grid; place-items:center; background:#050708; color:#d8e3df; font:14px/1.7 "PingFang SC","Microsoft YaHei",sans-serif; }
  main { width:min(520px, calc(100vw - 32px)); border:1px solid rgba(159,213,200,.22); background:rgba(10,18,20,.9); padding:28px; }
  h1 { margin:0 0 6px; font-size:20px; font-weight:500; letter-spacing:.08em; }
  p { margin:0 0 22px; color:#849691; font-size:12px; }
  label { display:block; margin-bottom:8px; color:#b8c9c3; font-size:12px; }
  input { width:100%; padding:12px; border:1px solid rgba(159,213,200,.28); background:#071011; color:#eef5f1; outline:none; font:13px/1.4 ui-monospace, monospace; }
  input:focus { border-color:#9fd5c8; }
  button { margin-top:12px; padding:10px 18px; border:1px solid rgba(214,165,102,.5); background:rgba(214,165,102,.1); color:#f0c38b; cursor:pointer; letter-spacing:.1em; }
  button:disabled { opacity:.5; cursor:default; }
  #status { margin-top:16px; min-height:22px; color:#9fd5c8; font-size:12px; }
  #status.error { color:#e09a86; }
  a { color:#d6a566; }
  code { color:#add8cc; }
</style>
</head>
<body>
<main>
  <h1>DeepSeek API Key</h1>
  <p>密钥只写入本机 <code>orbital-station/.env</code>，不会进入网页或对话记录。</p>
  <label for="key">API Key</label>
  <input id="key" type="password" autocomplete="off" spellcheck="false" placeholder="sk-...">
  <button id="save" type="button">保存到本机 .env</button>
  <div id="status">正在检查当前配置…</div>
  <p style="margin-top:22px;margin-bottom:0">保存后无需重启代理，回到 <a href="http://127.0.0.1:8765/">空间站页面</a> 直接发消息即可。</p>
</main>
<script>
  const input = document.getElementById('key');
  const button = document.getElementById('save');
  const status = document.getElementById('status');
  fetch('/api/health').then(r => r.json()).then(data => {
    status.textContent = data.configured ? '当前已配置密钥，可直接覆盖。' : '当前未配置密钥。';
  }).catch(() => { status.textContent = '无法读取代理状态。'; status.className = 'error'; });
  button.addEventListener('click', async () => {
    const apiKey = input.value.trim();
    if (!apiKey) { status.textContent = '请先粘贴 API Key。'; status.className = 'error'; return; }
    button.disabled = true;
    status.textContent = '正在保存…'; status.className = '';
    try {
      const response = await fetch('/api/save-key', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apiKey })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data?.error?.message || ('保存失败：' + response.status));
      input.value = '';
      status.textContent = '已保存。回到空间站页面直接发消息即可。';
      status.className = '';
    } catch (error) {
      status.textContent = error.message;
      status.className = 'error';
    } finally {
      button.disabled = false;
    }
  });
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "dsh-deepseek-proxy/1.0"

    def cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Max-Age", "600")

    def end_headers(self):
        self.cors_headers()
        super().end_headers()

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.path == "/setup":
            body = SETUP_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/":
            self.send_response(302)
            self.send_header("Location", "/setup")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path != "/api/health":
            self.send_json(404, {"error": {"message": "not found"}})
            return
        key = setting("DEEPSEEK_API_KEY")
        self.send_json(200, {
            "ok": True,
            "service": "deepseek-proxy",
            "configured": bool(key and not key.upper().startswith("YOUR_")),
            "model": setting("DEEPSEEK_MODEL", DEFAULT_MODEL),
            "apiUrl": setting("DEEPSEEK_API_URL", DEFAULT_API_URL),
        })

    def do_POST(self):
        if self.path == "/api/save-key":
            origin = self.headers.get("Origin", "")
            allowed = ("", "http://127.0.0.1:8787", "http://localhost:8787")
            if origin and origin not in allowed:
                self.send_json(403, {"error": {"message": "origin not allowed"}})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0 or length > 8192:
                self.send_json(400, {"error": {"message": "invalid request body"}})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self.send_json(400, {"error": {"message": "invalid json"}})
                return
            api_key = payload.get("apiKey") if isinstance(payload, dict) else None
            if not isinstance(api_key, str):
                self.send_json(400, {"error": {"message": "apiKey is required"}})
                return
            api_key = api_key.strip()
            if not api_key or len(api_key) > 512 or "\n" in api_key or "\r" in api_key:
                self.send_json(400, {"error": {"message": "invalid apiKey"}})
                return
            save_api_key(api_key)
            self.send_json(200, {"ok": True, "configured": True})
            return
        if self.path != "/api/chat":
            self.send_json(404, {"error": {"message": "not found"}})
            return

        key = setting("DEEPSEEK_API_KEY")
        if not key or key.upper().startswith("YOUR_") or "REPLACE" in key.upper():
            self.send_json(503, {
                "error": {
                    "message": "DEEPSEEK_API_KEY 未配置。请在 orbital-station/.env 中填写后重试。"
                }
            })
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY_BYTES:
            self.send_json(400, {"error": {"message": "invalid request body"}})
            return

        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(400, {"error": {"message": "invalid json"}})
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
            self.send_json(400, {"error": {"message": "messages is required"}})
            return

        payload["model"] = setting("DEEPSEEK_MODEL", DEFAULT_MODEL)
        payload.pop("stream", None)

        api_url = setting("DEEPSEEK_API_URL", DEFAULT_API_URL)
        request = urllib.request.Request(
            api_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": "Bearer " + key,
                "User-Agent": "orbital-station-deepseek-proxy/1.0",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                status = response.status
                content_type = response.headers.get("Content-Type", "application/json")
                body = response.read()
        except urllib.error.HTTPError as error:
            status = error.code
            content_type = error.headers.get("Content-Type", "application/json") if error.headers else "application/json"
            body = error.read()
        except Exception as error:
            self.send_json(502, {"error": {"message": "无法连接 DeepSeek：" + str(error)}})
            return

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, fmt, *args):
        # Keep request logs free of prompts and secrets.
        print("  %s" % (fmt % args), flush=True)


def main():
    port = int(setting("DEEPSEEK_PROXY_PORT", "8787"))
    model = setting("DEEPSEEK_MODEL", DEFAULT_MODEL)
    print("")
    print("  DeepSeek 本地代理已启动")
    print("  对话地址：http://127.0.0.1:%d/api/chat" % port)
    print("  Key 设置：http://127.0.0.1:%d/setup" % port)
    print("  模型：%s" % model)
    print("  密钥文件：%s" % ENV_FILE)
    print("")
    print("  在 .env 中填写 DEEPSEEK_API_KEY 后即可使用；每次请求都会重新读取。")
    print("  停止：Ctrl+C")
    print("")
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\n  已停止")


if __name__ == "__main__":
    main()
