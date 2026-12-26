#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
极简本地 PDF 翻译网页 —— 不依赖 Gradio / 不依赖任何外部前端资源。
选文件 -> 点开始 -> 后台调 build\\pdf2zh.exe -> 出两个下载链接。

启动：.venv\\Scripts\\pythonw.exe web_simple.py   （或 Start-PDFSimple.bat）
访问：http://localhost:7861
"""

import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid

BASE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(BASE, "build", "pdf2zh.exe")
IN_DIR = os.path.join(BASE, "_simple_in")
OUT_DIR = os.path.join(BASE, "_simple_out")
PORT = int(os.environ.get("PDFSIMPLE_PORT") or "7861")

os.makedirs(IN_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)

JOBS = {}
JOBS_LOCK = threading.Lock()

PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PDF 翻译（本地版）</title>
<style>
  :root { --blue:#2f6fed; --gray:#6b7280; --line:#e5e7eb; }
  * { box-sizing: border-box; }
  body { margin:0; padding:32px 20px 60px; font-family: system-ui,-apple-system,"Microsoft YaHei",Arial,sans-serif;
         background:#f6f7f9; color:#1f2937; }
  .wrap { max-width: 720px; margin:0 auto; }
  h1 { font-size: 22px; margin:0 0 6px; }
  .sub { color:var(--gray); font-size:13px; margin-bottom:22px; }
  .card { background:#fff; border:1px solid var(--line); border-radius:14px; padding:22px; margin-bottom:16px; }
  .drop { border:2px dashed #c7d2fe; border-radius:12px; padding:26px 18px; text-align:center;
          background:#fbfcff; cursor:pointer; transition:.15s; }
  .drop:hover, .drop.hot { border-color:var(--blue); background:#f2f6ff; }
  .drop .big { font-size:15px; font-weight:600; color:var(--blue); }
  .drop .hint { font-size:13px; color:var(--gray); margin-top:6px; }
  .picked { margin-top:14px; font-size:14px; color:#111827; word-break:break-all; }
  .picked b { color:var(--blue); }
  .row { display:flex; gap:12px; align-items:center; margin-top:18px; flex-wrap:wrap; }
  button.main { background:var(--blue); color:#fff; border:0; border-radius:10px; padding:12px 26px;
                font-size:15px; font-weight:600; cursor:pointer; }
  button.main:disabled { background:#9db8f5; cursor:not-allowed; }
  button.sub { background:#fff; color:#374151; border:1px solid var(--line); border-radius:10px;
               padding:12px 18px; font-size:14px; cursor:pointer; }
  .opts { font-size:13px; color:var(--gray); margin-top:14px; line-height:1.8; }
  .grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; margin-top:18px; }
  .grid label { display:block; font-size:13px; color:var(--gray); }
  .grid select, .grid input { width:100%; margin-top:6px; padding:10px 12px; font-size:14px;
        border:1px solid var(--line); border-radius:10px; background:#fff; color:#111827; }
  .grid .wide { grid-column:1 / -1; }
  @media (max-width:560px) { .grid { grid-template-columns:1fr; } }
  #status { margin-top:16px; font-size:14px; color:#374151; white-space:pre-wrap; }
  .bar { height:6px; background:#eef1f6; border-radius:99px; overflow:hidden; margin-top:12px; display:none; }
  .bar > i { display:block; height:100%; width:30%; background:var(--blue); border-radius:99px;
             animation: slide 1.1s infinite ease-in-out; }
  @keyframes slide { 0%{margin-left:-30%} 100%{margin-left:100%} }
  .result { display:none; }
  .file { display:flex; justify-content:space-between; align-items:center; gap:10px;
          border:1px solid var(--line); border-radius:10px; padding:12px 14px; margin-top:10px; font-size:14px; }
  .file a { color:var(--blue); text-decoration:none; font-weight:600; }
  .tag { font-size:12px; color:var(--gray); }
  .err { color:#b91c1c; }
  .ok { color:#15803d; }
  .engrow { display:flex; gap:8px; align-items:stretch; margin-top:6px; }
  .engrow select { margin-top:0; flex:1 1 auto; min-width:0; }
  .engrow select.bad { border-color:#e5a3a3; background:#fff7f7; }
  .mini { background:#fff; color:#374151; border:1px solid var(--line); border-radius:10px;
          padding:0 14px; font-size:13px; cursor:pointer; white-space:nowrap; }
  .mini:disabled { color:#9ca3af; cursor:not-allowed; }
  .pmsg { font-size:12px; margin-top:5px; min-height:15px; color:var(--gray); }
</style>
</head>
<body>
<div class="wrap">
  <h1>PDF 翻译（本地版）</h1>
  <div class="sub">默认：Google 引擎、自动识别源语言 → 简体中文、整份全部页。输出两个文件：纯译文 / 左右对照。</div>

  <div class="card">
    <div class="drop" id="drop">
      <div class="big">点这里选择 PDF 文件</div>
      <div class="hint">或者直接把 PDF 拖到这块区域里</div>
      <input type="file" id="f" accept=".pdf,application/pdf" style="display:none">
    </div>
    <div class="picked" id="picked"></div>
    <div class="row">
      <button class="main" id="go" disabled>开始翻译</button>
      <button class="sub" id="reset" style="display:none">换个文件</button>
    </div>

    <div class="grid">
      <label>引擎
        <div class="engrow">
          <select id="service">
            <option value="google" selected>Google</option>
            <option value="bing">Bing</option>
            <option value="deepl">DeepL</option>
            <option value="ollama">Ollama</option>
          </select>
          <button class="mini" id="probe" type="button">检测</button>
        </div>
        <div class="pmsg" id="probeMsg"></div>
      </label>
      <label>页范围
        <select id="pages">
          <option value="all" selected>全部页</option>
          <option value="first">只要第 1 页</option>
          <option value="first5">前 5 页</option>
          <option value="custom">自定义（在下方填写）</option>
        </select>
      </label>
      <label>源语言
        <select id="langIn">
          <option value="auto" selected>自动检测</option>
          <option value="en">English</option>
          <option value="zh">中文</option>
          <option value="ja">日本語</option>
          <option value="ko">한국어</option>
          <option value="fr">Français</option>
          <option value="de">Deutsch</option>
          <option value="ru">Русский</option>
          <option value="es">Español</option>
        </select>
      </label>
      <label>目标语言
        <select id="langOut">
          <option value="zh" selected>简体中文</option>
          <option value="en">English</option>
          <option value="zh-TW">繁體中文</option>
          <option value="ja">日本語</option>
          <option value="ko">한국어</option>
          <option value="fr">Français</option>
          <option value="de">Deutsch</option>
          <option value="ru">Русский</option>
          <option value="es">Español</option>
        </select>
      </label>
      <label class="wide" id="rangeBox" style="display:none">自定义页号（填在这里，例如 1-5 或 1,3,7）
        <input id="range" type="text" placeholder="1-5">
      </label>
    </div>
    <div class="opts">默认：Google 引擎、自动识别源语言 → 简体中文、全部页。输出两个文件：纯译文 / 左右对照。<br>
      选了「只要第 1 页 / 前 5 页」时只翻这些页，但输出 PDF 仍保留全部页，没选的页保持原文。</div>
    <div class="bar" id="bar"><i></i></div>
    <div id="status"></div>
  </div>

  <div class="card result" id="result">
    <div style="font-size:15px;font-weight:600;margin-bottom:4px">翻译完成</div>
    <div class="file"><span><span class="tag">纯译文</span><br><span id="nameMono"></span></span><a id="linkMono" href="#">下载</a></div>
    <div class="file"><span><span class="tag">左右对照</span><br><span id="nameDual"></span></span><a id="linkDual" href="#">下载</a></div>
    <div class="opts" id="outDir"></div>
  </div>
</div>

<script>
var file = null, jobId = null, timer = null;

var drop = document.getElementById('drop');
var input = document.getElementById('f');
var picked = document.getElementById('picked');
var go = document.getElementById('go');
var resetBtn = document.getElementById('reset');
var statusEl = document.getElementById('status');
var bar = document.getElementById('bar');
var resultBox = document.getElementById('result');

function pick(f) {
  if (!f) return;
  if (!/\.pdf$/i.test(f.name)) { statusEl.className = 'err'; statusEl.textContent = '请选 PDF 文件'; return; }
  file = f;
  picked.innerHTML = '已选择：<b>' + f.name + '</b>（' + (f.size/1024).toFixed(1) + ' KB）';
  go.disabled = false;
  statusEl.textContent = '';
  resultBox.style.display = 'none';
  bar.style.display = 'none';
  resetBtn.style.display = 'none';
}

drop.onclick = function () { input.click(); };
input.onchange = function () { pick(input.files && input.files[0]); };

drop.addEventListener('dragover', function (e) { e.preventDefault(); drop.classList.add('hot'); });
drop.addEventListener('dragleave', function () { drop.classList.remove('hot'); });
drop.addEventListener('drop', function (e) {
  e.preventDefault(); drop.classList.remove('hot');
  var dt = e.dataTransfer;
  if (dt && dt.files && dt.files.length) { pick(dt.files[0]); }
});

resetBtn.onclick = function () {
  file = null; input.value = ''; picked.textContent = ''; go.disabled = true;
  statusEl.textContent = ''; resultBox.style.display = 'none'; resetBtn.style.display = 'none';
  bar.style.display = 'none';
};

var pagesSel = document.getElementById('pages');
var rangeBox = document.getElementById('rangeBox');
var rangeInput = document.getElementById('range');

pagesSel.onchange = function () {
  rangeBox.style.display = (pagesSel.value === 'custom') ? 'block' : 'none';
};

function pagesParam() {
  var v = pagesSel.value;
  if (v === 'first') return '1';
  if (v === 'first5') return '1-5';
  if (v === 'custom') return (rangeInput.value || '').trim();
  return '';
}

// ---- 引擎可用性：手工检测 + 结果记录（不自动轮询，检测过就一直沿用记录）----
var svcSel = document.getElementById('service');
var probeBtn = document.getElementById('probe');
var probeMsg = document.getElementById('probeMsg');
var engStatus = {};       // 从后端读回的历史记录
var KNOWN = ['google', 'bing', 'deepl', 'ollama'];

function showStatus(svc) {
  probeMsg.className = 'pmsg';
  svcSel.classList.remove('bad');
  var rec = engStatus[svc];
  if (!rec) { probeMsg.textContent = '还没检测过，点右边「检测」'; return; }
  if (rec.ok) {
    probeMsg.className = 'pmsg ok';
    probeMsg.textContent = '可用（' + rec.at + ' 检测）';
  } else {
    probeMsg.className = 'pmsg err';
    svcSel.classList.add('bad');
    probeMsg.textContent = '不通：' + rec.msg + '（' + rec.at + '）';
  }
}

function doProbe(svc, firstRun) {
  probeBtn.disabled = true;
  probeMsg.className = 'pmsg';
  probeMsg.textContent = (firstRun ? '首次打开，正在检测 ' : '正在检测 ') + svc + '…';
  fetch('/probe?service=' + encodeURIComponent(svc)).then(function (r) { return r.json(); }).then(function (j) {
    probeBtn.disabled = false;
    engStatus[svc] = { ok: !!j.ok, msg: j.msg || '', at: j.at || '' };
    if (svc === svcSel.value) showStatus(svc);
  }).catch(function (e) {
    probeBtn.disabled = false;
    probeMsg.className = 'pmsg err';
    probeMsg.textContent = '检测请求本身失败：' + e.message;
  });
}

probeBtn.onclick = function () { doProbe(svcSel.value, false); };
svcSel.onchange = function () { showStatus(svcSel.value); };

fetch('/status').then(function (r) { return r.json(); }).then(function (j) {
  engStatus = j.engines || {};
  var have = false;
  KNOWN.forEach(function (k) { if (engStatus[k]) have = true; });
  if (!engStatus.google) {
    doProbe('google', true);      // 首次打开只测 Google
  } else {
    showStatus(svcSel.value);
  }
}).catch(function () { showStatus(svcSel.value); });

go.onclick = function () {
  if (!file) return;
  go.disabled = true;
  bar.style.display = 'block';
  statusEl.className = '';
  statusEl.textContent = '正在上传…';

  var q = '?service=' + encodeURIComponent(document.getElementById('service').value)
        + '&from=' + encodeURIComponent(document.getElementById('langIn').value)
        + '&to=' + encodeURIComponent(document.getElementById('langOut').value)
        + '&pages=' + encodeURIComponent(pagesParam());

  fetch('/translate' + q, {
    method: 'POST',
    headers: { 'X-Filename': encodeURIComponent(file.name) },
    body: file
  }).then(function (r) { return r.json(); }).then(function (j) {
    if (j.error) { throw new Error(j.error); }
    jobId = j.id;
    statusEl.textContent = '已上传，正在翻译…（长文档要几分钟，别关页面）';
    poll();
  }).catch(function (e) {
    go.disabled = false; bar.style.display = 'none';
    statusEl.className = 'err'; statusEl.textContent = '上传失败：' + e.message;
  });
};

function poll() {
  fetch('/job/' + jobId).then(function (r) { return r.json(); }).then(function (j) {
    if (j.state === 'running') {
      statusEl.textContent = j.msg || '翻译中…';
      timer = setTimeout(poll, 2000);
      return;
    }
    bar.style.display = 'none';
    resetBtn.style.display = 'inline-block';
    if (j.state === 'done') {
      statusEl.textContent = '翻译完成，用时 ' + j.seconds + ' 秒。';
      document.getElementById('nameMono').textContent = j.mono_name || '';
      document.getElementById('nameDual').textContent = j.dual_name || '';
      document.getElementById('linkMono').href = j.mono_url || '#';
      document.getElementById('linkDual').href = j.dual_url || '#';
      document.getElementById('outDir').textContent = '文件也保存在本机：' + j.out_dir;
      resultBox.style.display = 'block';
      go.disabled = false;
    } else {
      statusEl.className = 'err';
      statusEl.textContent = '翻译失败：' + (j.msg || '未知错误');
      go.disabled = false;
    }
  }).catch(function () { timer = setTimeout(poll, 3000); });
}
</script>
</body>
</html>
"""

# 翻译参数：源语言自动 -> 简体中文，引擎 google
ARGS = ["-s", "google", "-lo", "zh"]

STATUS_FILE = os.path.join(BASE, "_work", "engine_status.json")
STATUS_LOCK = threading.Lock()
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0")


def load_engine_status():
    try:
        with open(STATUS_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_engine_status(d):
    try:
        os.makedirs(os.path.dirname(STATUS_FILE), exist_ok=True)
        with open(STATUS_FILE, "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False, indent=1)
    except Exception:
        pass


def probe_engine(svc):
    """只测这一个引擎，返回 (ok, 说明)。走的是 pdf2zh 实际使用的那条通道。"""
    try:
        import requests
    except Exception as e:
        return False, "缺少 requests 库：%s" % e

    def short(e):
        s = str(e)
        return (s.splitlines()[0] if s else e.__class__.__name__)[:120]

    try:
        if svc == "google":
            r = requests.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": "en", "tl": "zh-CN", "dt": "t", "q": "hello"},
                timeout=15)
            if r.status_code != 200:
                return False, "接口返回 HTTP %d" % r.status_code
            txt = (r.text or "").strip()
            if not txt.startswith("["):
                return False, "返回内容不是翻译结果"
            return True, "通"

        if svc == "bing":
            s = requests.Session()
            s.headers["User-Agent"] = UA
            r = s.get("https://www.bing.com/translator", timeout=15)
            if r.status_code != 200:
                return False, "打开页面 HTTP %d" % r.status_code
            ig = re.findall(r'"ig":"(.*?)"', r.text)
            iid = re.findall(r'data-iid="(.*?)"', r.text)
            kt = re.findall(r'params_AbusePreventionHelper\s=\s\[(.*?),(.*?),"', r.text)
            if not ig or not iid or not kt:
                return False, "页面里拿不到会话参数"
            base = r.url[:-10]
            p = s.post(
                "%sttranslatev3?IG=%s&IID=%s" % (base, ig[0], iid[-1]),
                data={"fromLang": "auto", "to": "zh-Hans", "text": "hello",
                      "token": kt[0][1].strip().strip('"'), "key": kt[0][0].strip()},
                timeout=15)
            if p.status_code != 200:
                return False, "翻译接口 HTTP %d（国内端点常封脚本）" % p.status_code
            if not p.text.strip().startswith("["):
                return False, "返回内容不是翻译结果"
            return True, "通"

        if svc == "deepl":
            key = os.environ.get("DEEPL_AUTH_KEY")
            env_file = os.path.join(BASE, ".env")
            if not key and os.path.exists(env_file):
                try:
                    for ln in open(env_file, encoding="utf-8"):
                        if ln.strip().startswith("DEEPL_AUTH_KEY"):
                            key = ln.split("=", 1)[1].strip().strip('"').strip("'")
                except Exception:
                    pass
            if not key:
                return False, "没配 DeepL 密钥（DEEPL_AUTH_KEY）"
            host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
            r = requests.post("https://%s/v2/translate" % host,
                              data={"auth_key": key, "text": "hello", "target_lang": "ZH"},
                              timeout=15)
            if r.status_code != 200:
                return False, "接口返回 HTTP %d（%s）" % (
                    r.status_code,
                    "密钥无效" if r.status_code in (403, 456) else "请求被拒")
            return True, "通"

        if svc == "ollama":
            s = requests.Session()
            s.trust_env = False          # 本机地址不能走代理
            host = os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434"
            host = host.rstrip("/")
            if not host.startswith("http"):
                host = "http://" + host
            try:
                r = s.get(host + "/api/tags", timeout=8)
            except Exception:
                return False, "Ollama 没在运行（%s 连不上）" % host.replace("http://", "")
            if r.status_code != 200:
                return False, "Ollama 接口 HTTP %d" % r.status_code
            models = [m.get("name") for m in (r.json().get("models") or [])]
            if not models:
                return False, "Ollama 在跑，但一个模型都没装"
            return True, "通（模型 %s）" % models[0]

        return False, "未知引擎"
    except Exception as e:
        return False, short(e)


def safe_stem(name):
    stem = os.path.splitext(os.path.basename(name))[0]
    stem = re.sub(r'[\\/:*?"<>|]+', "_", stem).strip() or "document"
    return stem[:60]


def run_job(job_id, pdf_path, stem, cli_args):
    started = time.time()
    cmd = [EXE, pdf_path] + cli_args + ["-o", OUT_DIR]
    try:
        proc = subprocess.run(
            cmd, cwd=BASE, capture_output=True, text=True,
            encoding="utf-8", errors="ignore", timeout=1800
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        tail = "\n".join([ln.strip() for ln in out.strip().splitlines() if ln.strip()][-3:])
        # pdf2zh names its output after the INPUT file, which we saved as
        # "<jobid>_<stem>.pdf", so the outputs carry the same job prefix.
        base = os.path.splitext(os.path.basename(pdf_path))[0]
        mono = os.path.join(OUT_DIR, base + "-mono.pdf")
        dual = os.path.join(OUT_DIR, base + "-dual.pdf")
        with JOBS_LOCK:
            job = JOBS[job_id]
            job["seconds"] = int(time.time() - started)
            job["out_dir"] = OUT_DIR
            if os.path.exists(mono) or os.path.exists(dual):
                job["state"] = "done"
                job["msg"] = tail
                if os.path.exists(mono):
                    job["mono_name"] = stem + "-mono.pdf"
                    job["mono_path"] = mono
                    job["mono_url"] = "/file/" + job_id + "/mono"
                if os.path.exists(dual):
                    job["dual_name"] = stem + "-dual.pdf"
                    job["dual_path"] = dual
                    job["dual_url"] = "/file/" + job_id + "/dual"
            else:
                job["state"] = "error"
                job["msg"] = tail or "没有生成输出文件（返回码 %s）" % proc.returncode
    except subprocess.TimeoutExpired:
        with JOBS_LOCK:
            JOBS[job_id].update(state="error", msg="翻译超时（30 分钟）")
    except Exception as e:
        with JOBS_LOCK:
            JOBS[job_id].update(state="error", msg="调用翻译程序出错：%s" % e)


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "PDFSimple/1.0"
    # HTTP/1.1 so browsers keep the connection and reuse it (every reply carries
    # an explicit Content-Length below). pythonw.exe has sys.stderr == None,
    # so logging must never assume a stream exists.
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        try:
            if sys.stderr is not None:
                sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))
                sys.stderr.flush()
        except Exception:
            pass

    def log_error(self, fmt, *args):
        self.log_message(fmt, *args)

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        try:
            self._do_get()
        except Exception as e:
            try:
                self._send(500, json.dumps({"error": "internal: %s" % e}))
            except Exception:
                pass

    def _do_get(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if path == "/status":
            with STATUS_LOCK:
                d = load_engine_status()
            return self._send(200, json.dumps({"engines": d}, ensure_ascii=False))
        if path == "/probe":
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            svc = (qs.get("service") or ["google"])[0].strip()
            if svc not in ("google", "bing", "deepl", "ollama"):
                return self._send(400, json.dumps({"error": "unsupported engine"}))
            ok, msg = probe_engine(svc)
            at = time.strftime("%m-%d %H:%M")
            with STATUS_LOCK:
                d = load_engine_status()
                d[svc] = {"ok": ok, "msg": msg, "at": at}
                save_engine_status(d)
            return self._send(200, json.dumps({"ok": ok, "msg": msg, "at": at}, ensure_ascii=False))
        if path.startswith("/job/"):
            jid = path[len("/job/"):]
            with JOBS_LOCK:
                job = JOBS.get(jid)
            if not job:
                return self._send(404, json.dumps({"error": "no such job"}))
            return self._send(200, json.dumps({k: v for k, v in job.items() if not k.endswith("_path")}))
        if path.startswith("/file/"):
            parts = path.split("/", 3)  # ['', 'file', jid, kind]
            if len(parts) < 4:
                return self._send(404, "not found", "text/plain; charset=utf-8")
            jid, kind = parts[2], parts[3]
            with JOBS_LOCK:
                job = JOBS.get(jid) or {}
            p = job.get("mono_path") if kind == "mono" else job.get("dual_path")
            name = job.get("mono_name") if kind == "mono" else job.get("dual_name")
            if not p or not name or not os.path.exists(p):
                return self._send(404, "file gone", "text/plain; charset=utf-8")
            with open(p, "rb") as fh:
                data = fh.read()
            # HTTP headers must stay pure ASCII (http.server encodes them as
            # latin-1), so the visible fallback name is ASCII and the real
            # Chinese filename travels in the RFC 5987 filename* parameter.
            disp = "attachment; filename=\"%s.pdf\"; filename*=UTF-8''%s" % (
                kind, urllib.parse.quote(name))
            return self._send(200, data, "application/pdf", {
                "Content-Disposition": disp
            })
        return self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        try:
            self._do_post()
        except Exception as e:
            try:
                self._send(500, json.dumps({"error": "internal: %s" % e}))
            except Exception:
                pass

    def _do_post(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path != "/translate":
            return self._send(404, json.dumps({"error": "not found"}))

        qs = urllib.parse.parse_qs(parsed.query)

        def pick(key, default, pattern):
            val = (qs.get(key) or [default])[0].strip()
            if not re.match(pattern, val):
                return default
            return val

        # whitelist-style validation: these values end up as pdf2zh CLI flags
        service = pick("service", "google", r"^[a-z]{2,10}$")
        src = pick("from", "auto", r"^(auto|[a-zA-Z]{2,6})$")
        dst = pick("to", "zh", r"^[a-zA-Z]{2,6}(?:-[a-zA-Z]{2,4})?$")
        pages = pick("pages", "", r"^[0-9,\-]{1,120}$")

        cli_args = ["-s", service, "-lo", dst]
        if src.lower() != "auto":
            cli_args += ["-li", src]
        if pages:
            cli_args += ["-p", pages]

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return self._send(400, json.dumps({"error": "空文件"}))
        raw_name = urllib.parse.unquote(self.headers.get("X-Filename") or "document.pdf")
        stem = safe_stem(raw_name)
        jid = uuid.uuid4().hex[:12]
        pdf_path = os.path.join(IN_DIR, jid + "_" + stem + ".pdf")
        remaining = length
        with open(pdf_path, "wb") as fh:
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                fh.write(chunk)
                remaining -= len(chunk)
        if os.path.getsize(pdf_path) < 100:
            return self._send(400, json.dumps({"error": "文件太小，可能不是有效的 PDF"}))
        with JOBS_LOCK:
            JOBS[jid] = {"state": "running", "msg": "排队中…", "seconds": 0, "out_dir": OUT_DIR,
                         "opts": " ".join(cli_args)}
        t = threading.Thread(target=run_job, args=(jid, pdf_path, stem, cli_args), daemon=True)
        t.start()
        return self._send(200, json.dumps({"id": jid}))


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    if not os.path.exists(EXE):
        print("[ERROR] 找不到 " + EXE)
        sys.exit(1)
    srv = Server(("127.0.0.1", PORT), Handler)
    print("PDF 翻译（本地版）已启动: http://localhost:%d" % PORT)
    print("翻译程序: " + EXE)
    print("输出目录: " + OUT_DIR)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("bye")


if __name__ == "__main__":
    main()
