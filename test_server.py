import asyncio
import json
import os
import struct
from http import HTTPStatus
import websockets
from websockets.http11 import Request, Response
from dotenv import load_dotenv
from clinic_functions import FUNCTION_MAP

load_dotenv()

API_KEY = os.getenv("DEEPGRAM_API_KEY")
if not API_KEY:
    raise Exception("DEEPGRAM_API_KEY not found in .env")

with open("config.json") as f:
    CONFIG = json.load(f)

DG_URL = "wss://agent.deepgram.com/v1/agent/converse"

BIAS = 0x84
CLIP = 32635

def ulaw2lin(b):
    u = ~b & 0xFF
    sign = u & 0x80
    exp = (u >> 4) & 0x07
    mant = u & 0x0F
    val = ((mant << 4) + 0x100) << (exp - 1) if exp else (mant << 4) + 8
    val -= BIAS
    return -val if sign else val

def lin2ulaw(sample):
    sign = (sample >> 8) & 0x80
    if sign:
        sample = -sample
    if sample > CLIP:
        sample = CLIP
    sample += BIAS
    for exp in range(7, -1, -1):
        if sample >= (0x80 << exp):
            break
    else:
        exp = 0
    mant = (sample >> (exp + 3)) & 0x0F
    return ~(sign | (exp << 4) | mant) & 0xFF

def lin16_to_ulaw(data):
    count = len(data) // 2
    samples = struct.unpack(f"<{count}h", data)
    return bytes(lin2ulaw(s) for s in samples)

def ulaw_to_lin16(data):
    return struct.pack(f"<{len(data)}h", *(ulaw2lin(b) for b in data))

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Clinic Voice Agent — Test Call</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{background:linear-gradient(135deg,#0f0c29,#302b63,#24243e);min-height:100vh;display:flex;justify-content:center;align-items:center;font-family:-apple-system,system-ui,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#fff}
.phone{background:#1a1a2e;border-radius:40px;padding:24px;width:380px;box-shadow:0 20px 60px rgba(0,0,0,.5);border:1px solid rgba(255,255,255,.08)}
.status{text-align:center;margin-bottom:20px}
.status .label{font-size:13px;color:#888;text-transform:uppercase;letter-spacing:1.5px}
.avatar{width:100px;height:100px;border-radius:50%;background:linear-gradient(135deg,#667eea,#764ba2);margin:20px auto;display:flex;align-items:center;justify-content:center;font-size:40px;transition:.3s}
.avatar.active{box-shadow:0 0 30px rgba(102,126,234,.6)}
.avatar.ringing{animation:pulse 1.2s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(102,126,234,.7)}70%{box-shadow:0 0 0 25px rgba(102,126,234,0)}100%{box-shadow:0 0 0 0 rgba(102,126,234,0)}}
.clinic-name{font-size:20px;font-weight:600;margin-bottom:4px}
.subtext{font-size:14px;color:#aaa;margin-bottom:24px}
.timer{font-size:32px;font-family:monospace;margin-bottom:20px;display:none}
.btn-group{display:flex;gap:16px;justify-content:center;margin-bottom:20px}
.btn{width:64px;height:64px;border-radius:50%;border:none;cursor:pointer;font-size:24px;transition:.2s;display:flex;align-items:center;justify-content:center}
.btn:hover{transform:scale(1.05)}
.btn-answer{background:#2ecc71;color:#fff;display:flex}
.btn-answer:hover{background:#27ae60}
.btn-end{background:#e74c3c;color:#fff;display:none}
.btn-end:hover{background:#c0392b}
.log{background:rgba(0,0,0,.3);border-radius:16px;padding:16px;height:220px;overflow-y:auto;font-size:13px;line-height:1.5;display:none}
.log div{margin-bottom:8px;padding:6px 10px;border-radius:8px}
.log .agent{background:rgba(102,126,234,.15);color:#c8d6e5}
.log .function{background:rgba(46,204,113,.12);color:#7bed9f;font-family:monospace}
.log .user{background:rgba(52,152,219,.12);color:#85c1e9}
.log .error{background:rgba(231,76,60,.15);color:#ff6b6b}
.log .info{background:rgba(255,255,255,.05);color:#999}
.log::-webkit-scrollbar{width:4px}
.log::-webkit-scrollbar-thumb{background:#444;border-radius:2px}
</style>
</head>
<body>
<div class="phone" id="app">
  <div class="status">
    <div class="label" id="statusLabel">Incoming Call</div>
  </div>
  <div class="avatar ringing" id="avatar">🏥</div>
  <div class="clinic-name">Harmony Medical Clinic</div>
  <div class="subtext">Virtual Assistant</div>
  <div class="timer" id="timer">00:00</div>
  <div class="btn-group">
    <button class="btn btn-answer" id="btnAnswer" onclick="answer()">📞</button>
    <button class="btn btn-end" id="btnEnd" onclick="hangup()">📞</button>
  </div>
  <div class="log" id="log"></div>
</div>

<script>
let ws, ctx, processor, stream;
let startTime, timerInterval;
let nextPlayTime = 0;
let activeSources = [];

function log(msg, type) {
  const el = document.getElementById('log');
  el.style.display = 'block';
  const d = document.createElement('div');
  d.className = type || 'info';
  d.textContent = typeof msg === 'string' ? msg : JSON.stringify(msg, null, 2);
  el.appendChild(d);
  el.scrollTop = el.scrollHeight;
}

async function answer() {
  document.getElementById('btnAnswer').style.display = 'none';
  document.getElementById('btnEnd').style.display = 'flex';
  document.getElementById('statusLabel').textContent = 'Connecting...';
  document.getElementById('avatar').classList.remove('ringing');
  document.getElementById('avatar').classList.add('active');

  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch(e) {
    log('Microphone access denied: ' + e.message, 'error');
    return;
  }

  ctx = new AudioContext();
  const source = ctx.createMediaStreamSource(stream);
  const ratio = ctx.sampleRate / 8000;

  processor = ctx.createScriptProcessor(4096, 1, 1);
  processor.onaudioprocess = (e) => {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const input = e.inputBuffer.getChannelData(0);
    const outLen = Math.floor(input.length / ratio);
    const buf = new Int16Array(outLen);
    for (let j = 0; j < outLen; j++) {
      const src = j * ratio;
      const i0 = Math.floor(src);
      const i1 = Math.min(i0 + 1, input.length - 1);
      const f = src - i0;
      const s = input[i0] * (1 - f) + input[i1] * f;
      buf[j] = Math.max(-32768, Math.min(32767, s * 32768));
    }
    ws.send(buf.buffer);
  };
  source.connect(processor);
  const mute = ctx.createGain();
  mute.gain.value = 0;
  processor.connect(mute);
  mute.connect(ctx.destination);

  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  ws = new WebSocket(proto + '//' + window.location.host + '/ws');
  ws.binaryType = 'arraybuffer';

  ws.onopen = () => {
    document.getElementById('statusLabel').textContent = 'Connected';
    log('Connected. Speak to test the agent...', 'info');
  };

  ws.onmessage = (e) => {
    if (e.data instanceof ArrayBuffer) {
      const int16 = new Int16Array(e.data);
      const float32 = new Float32Array(int16.length);
      for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768;
      const buffer = ctx.createBuffer(1, float32.length, 8000);
      buffer.getChannelData(0).set(float32);
      const src = ctx.createBufferSource();
      src.buffer = buffer;
      src.connect(ctx.destination);
      const now = ctx.currentTime;
      if (nextPlayTime < now) nextPlayTime = now;
      src.start(nextPlayTime);
      nextPlayTime += buffer.duration;
      activeSources.push(src);
    } else {
      try {
        const data = JSON.parse(e.data);
        if (data.type === 'log') {
          const d = data.data;
          if (d.type === 'ConversationText') {
            const who = d.role === 'assistant' ? 'Assistant' : 'You';
            log(who + ': ' + d.content, d.role === 'assistant' ? 'agent' : 'user');
          } else if (d.type === 'FunctionCallRequest') {
            log('→ ' + (d.functions || []).map(f => f.name + '(' + f.arguments + ')').join(', '), 'function');
          } else if (d.type === 'FunctionCallResult') {
            log('  → Result: ' + JSON.stringify(d.result), 'function');
          } else if (d.type === 'UserStartedSpeaking') {
            nextPlayTime = 0;
            for (const s of activeSources) { try { s.stop(); } catch(e) {} }
            activeSources = [];
          } else if (d.type !== 'Metadata') {
            log(JSON.stringify(d), 'info');
          }
        }
      } catch(e) {}
    }
  };

  ws.onclose = () => {
    document.getElementById('statusLabel').textContent = 'Call Ended';
    document.getElementById('avatar').classList.remove('active');
    stopTimer();
    cleanup();
  };

  ws.onerror = (e) => {
    log('WebSocket error', 'error');
  };

  startTimer();
}

function hangup() {
  if (ws) ws.close();
}

function cleanup() {
  if (processor) { processor.disconnect(); processor = null; }
  if (ctx) { ctx.close(); ctx = null; }
  if (stream) { stream.getTracks().forEach(t => t.stop()); stream = null; }
  nextPlayTime = 0;
  for (const s of activeSources) { try { s.stop(); } catch(e) {} }
  activeSources = [];
  document.getElementById('btnAnswer').style.display = 'flex';
  document.getElementById('btnEnd').style.display = 'none';
}

function startTimer() {
  startTime = Date.now();
  document.getElementById('timer').style.display = 'block';
  timerInterval = setInterval(() => {
    const s = Math.floor((Date.now() - startTime) / 1000);
    const m = String(Math.floor(s / 60)).padStart(2, '0');
    const sec = String(s % 60).padStart(2, '0');
    document.getElementById('timer').textContent = m + ':' + sec;
  }, 100);
}

function stopTimer() {
  clearInterval(timerInterval);
}
</script>
</body>
</html>"""


async def process_request(connection, request: Request) -> Response | None:
    if request.method == "HEAD":
        return connection.respond(HTTPStatus.OK, "")

    if request.path == "/":
        response = connection.respond(HTTPStatus.OK, HTML)
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        return response

    if request.path == "/ws":
        return None

    return connection.respond(HTTPStatus.NOT_FOUND, "Not found")


async def handle_function_call(data, dg_ws, browser_ws):
    try:
        for fc in data.get("functions", []):
            name = fc["name"]
            fid = fc["id"]
            args = json.loads(fc["arguments"])
            result = FUNCTION_MAP[name](**args) if name in FUNCTION_MAP else {"error": f"Unknown: {name}"}
            resp = {"type": "FunctionCallResponse", "id": fid, "name": name, "content": json.dumps(result)}
            await dg_ws.send(json.dumps(resp))
            await browser_ws.send(json.dumps({
                "type": "log",
                "data": {"type": "FunctionCallResult", "name": name, "result": result}
            }))
            print(f"  Function: {name}({args}) -> {result}")
    except Exception as e:
        print(f"  Function error: {e}")


async def browser_handler(browser_ws):
    try:
        async with websockets.connect(DG_URL, subprotocols=["token", API_KEY]) as dg_ws:
            await dg_ws.send(json.dumps(CONFIG))

            async def to_deepgram():
                async for msg in browser_ws:
                    if isinstance(msg, (bytes, bytearray)):
                        mulaw = lin16_to_ulaw(msg)
                        await dg_ws.send(mulaw)
                    elif isinstance(msg, str):
                        try:
                            data = json.loads(msg)
                            if data.get("type") == "ping":
                                await browser_ws.send(json.dumps({"type": "pong"}))
                        except json.JSONDecodeError:
                            pass

            async def from_deepgram():
                async for msg in dg_ws:
                    try:
                        if isinstance(msg, str):
                            data = json.loads(msg)
                            if data.get("type") == "FunctionCallRequest":
                                await handle_function_call(data, dg_ws, browser_ws)
                            await browser_ws.send(json.dumps({"type": "log", "data": data}))
                        else:
                            lin16 = ulaw_to_lin16(msg)
                            await browser_ws.send(lin16)
                    except:
                        break

            await asyncio.wait([
                asyncio.ensure_future(to_deepgram()),
                asyncio.ensure_future(from_deepgram()),
            ])
    except websockets.exceptions.ConnectionClosed:
        pass
    except Exception as e:
        print(f"Handler error: {e}")


async def main():
    async def ws_handler(ws):
        if ws.path == "/ws":
            await browser_handler(ws)

    async with websockets.serve(
        ws_handler, "0.0.0.0", 8000,
        process_request=process_request,
    ):
        print(f"  Server     → http://0.0.0.0:8000")
        print(f"  API key    → {'set' if API_KEY else 'MISSING'}")
        print()
        print(f"  Local:     http://localhost:8000")
        print(f"  Tunnel:    point a tunnel (ngrok/Cloudflare) at port 8000")
        print()
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
