# -*- coding: utf-8 -*-
"""
Lightning Empire 終極端 · 改進版生溫 + 獨立風停止
Pydroid3 / Android 相容版
pure software simulation, physical_control = False
"""

import json
import math
import os
import random
import threading
import time
from dataclasses import dataclass, asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Any
from urllib.parse import urlparse, parse_qs

TOKEN = "ultimate-v3-local"
HOST = os.environ.get("ULTIMATE_HOST", "127.0.0.1")
PORT = int(os.environ.get("ULTIMATE_PORT", "8765"))
PHYSICAL_CONTROL = False

POLE_SETPOINT = -30.0
ORBIT_SETPOINT = 25.0
RING_SETPOINT = 27.0

K_POLE_ORBIT = 0.02
K_ORBIT_RING = 0.035
THERMAL_NOISE = 0.05

WIND_BASE_SPEED = 12.0
WIND_BASE_DIR = 45.0
TICK = 0.5

@dataclass
class State:
    physical_control: bool = PHYSICAL_CONTROL
    running: bool = False
    tick: int = 0
    sim_seconds: float = 0.0
    speed: float = 1.0
    pole_c: float = POLE_SETPOINT
    orbit_c: float = ORBIT_SETPOINT
    ring_c: float = RING_SETPOINT
    humidity_percent: float = 60.0
    pressure_hpa: float = 1013.0
    wind_running: bool = True
    wind_speed_mps: float = WIND_BASE_SPEED
    wind_direction_deg: float = WIND_BASE_DIR
    wind_status: str = "RUNNING"
    magnetic_x: float = 0.0
    magnetic_y: float = 0.0
    magnetic_z: float = 1.0
    updated_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["layers"] = {
            "pole_c": self.pole_c,
            "orbit_c": self.orbit_c,
            "ring_c": self.ring_c,
        }
        d["weather"] = {
            "temperature_c": self.ring_c,
            "humidity_percent": self.humidity_percent,
            "pressure_hpa": self.pressure_hpa,
        }
        d["magnetic"] = {"x": self.magnetic_x, "y": self.magnetic_y, "z": self.magnetic_z}
        return d

LOCK = threading.Lock()
STATE = State()

def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))

def heat_transfer():
    d_po = STATE.orbit_c - STATE.pole_c
    STATE.pole_c += K_POLE_ORBIT * d_po * TICK
    STATE.orbit_c -= K_POLE_ORBIT * d_po * 0.4 * TICK

    d_or = STATE.ring_c - STATE.orbit_c
    STATE.orbit_c += K_ORBIT_RING * d_or * 0.6 * TICK
    STATE.ring_c -= K_ORBIT_RING * d_or * TICK

    STATE.pole_c += random.uniform(-THERMAL_NOISE, THERMAL_NOISE)
    STATE.orbit_c += random.uniform(-THERMAL_NOISE, THERMAL_NOISE)
    STATE.ring_c += random.uniform(-THERMAL_NOISE, THERMAL_NOISE)

    STATE.pole_c = clamp(STATE.pole_c, -40.0, -15.0)
    STATE.orbit_c = clamp(STATE.orbit_c, 15.0, 35.0)
    STATE.ring_c = clamp(STATE.ring_c, 18.0, 36.0)

def simulate_loop():
    while True:
        with LOCK:
            if STATE.running:
                STATE.tick += 1
                STATE.sim_seconds += TICK * STATE.speed
                t = STATE.sim_seconds

                heat_transfer()

                STATE.humidity_percent = clamp(
                    STATE.humidity_percent + random.uniform(-0.8, 0.8), 30.0, 90.0
                )
                STATE.pressure_hpa = clamp(
                    STATE.pressure_hpa + random.uniform(-0.25, 0.25), 990.0, 1035.0
                )

                STATE.magnetic_x += random.uniform(-0.008, 0.008)
                STATE.magnetic_y += random.uniform(-0.008, 0.008)
                STATE.magnetic_z = clamp(STATE.magnetic_z + random.uniform(-0.015, 0.015), 0.5, 2.0)

            if STATE.wind_running and STATE.running:
                t = STATE.sim_seconds
                STATE.wind_speed_mps = round(
                    WIND_BASE_SPEED * (1.0 + 0.12 * math.sin(t * 0.04)), 2
                )
                STATE.wind_direction_deg = round(
                    (WIND_BASE_DIR + t * 0.008) % 360.0, 2
                )
                STATE.wind_status = "RUNNING"
            elif not STATE.wind_running:
                STATE.wind_status = "FROZEN"

            STATE.updated_at = time.time()
        time.sleep(TICK)

HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lightning Empire 終極端 · 改進生溫版</title>
<style>
body{font-family:system-ui,sans-serif;background:#0f1419;color:#e6e6e6;margin:0;padding:16px}
h1{font-size:18px;margin:0 0 8px}
.note{font-size:12px;color:#9aa;margin-bottom:16px;line-height:1.5}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.card{background:#1a222b;border-radius:10px;padding:12px}
.card h2{font-size:13px;margin:0 0 8px;color:#8ab}
.val{font-size:20px;font-weight:600}
.sub{font-size:12px;color:#9aa;margin-top:4px}
button{margin:8px 6px 0 0;padding:8px 12px;border:0;border-radius:8px;background:#2d6cdf;color:#fff;font-size:13px;cursor:pointer}
button.stop{background:#c0392b}
button.reset{background:#555}
.status-on{color:#4ade80}
.status-off{color:#f87171}
</style>
</head>
<body>
<h1>Lightning Empire 終極端 · 層間熱傳導生溫 + 嚴格風凍結</h1>
<div class="note">
  純軟體模擬｜physical_control = false<br>
  開機預設停止｜熱傳導生溫模型<br>
  風停止時數值完全凍結，溫度持續依熱傳導變化
</div>
<div class="cards">
  <div class="card"><h2>系統</h2><div class="val" id="sys">停止</div><div class="sub" id="tick">tick 0</div>
    <button onclick="ctrl('start')">啟動</button>
    <button class="stop" onclick="ctrl('stop')">停止</button>
    <button class="reset" onclick="ctrl('reset')">重置</button>
  </div>
  <div class="card"><h2>極區</h2><div class="val" id="pole">--</div><div class="sub">-30°C 基準</div></div>
  <div class="card"><h2>軌道</h2><div class="val" id="orbit">--</div><div class="sub">+25°C 基準</div></div>
  <div class="card"><h2>環中</h2><div class="val" id="ring">--</div><div class="sub">+27°C 基準</div></div>
  <div class="card"><h2>風</h2><div class="val" id="wind">--</div><div class="sub" id="windst">--</div>
    <button id="btnWind" onclick="toggleWind()">停止風</button>
  </div>
</div>
<script>
const TOKEN="ultimate-v3-local";
async function api(path,method,body){
  const opts={method:method||"GET",headers:{"X-Token":TOKEN}};
  if(body){opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
  const r=await fetch(path+"?token="+TOKEN,opts);
  if(!r.ok)throw new Error("HTTP "+r.status);
  return r.json();
}
function render(s){
  document.getElementById("sys").textContent=s.running?"運行中":"已停止";
  document.getElementById("sys").className="val "+(s.running?"status-on":"status-off");
  document.getElementById("tick").textContent="tick "+s.tick+" · "+s.sim_seconds.toFixed(1)+"s";
  document.getElementById("pole").textContent=s.pole_c.toFixed(1)+" °C";
  document.getElementById("orbit").textContent=s.orbit_c.toFixed(1)+" °C";
  document.getElementById("ring").textContent=s.ring_c.toFixed(1)+" °C";
  document.getElementById("wind").textContent=(s.wind_speed_mps||0).toFixed(2)+" m/s @ "+(s.wind_direction_deg||0).toFixed(1)+"°";
  const ws=document.getElementById("windst");
  ws.textContent=s.wind_status||"--";
  ws.className="sub "+(s.wind_running?"status-on":"status-off");
  const btn=document.getElementById("btnWind");
  btn.textContent=s.wind_running?"停止風":"啟動風";
  btn.className=s.wind_running?"stop":"";
}
async function poll(){try{render(await api("/api/state"));}catch(e){}}
async function ctrl(act){
  try{render(await api("/api/"+act,"POST"));}catch(e){alert(e.message);}
}
async function toggleWind(){
  try{
    const s=await api("/api/state");
    render(await api("/api/control","POST",{wind_running:!s.wind_running}));
  }catch(e){alert(e.message);}
}
poll();setInterval(poll,1200);
</script>
</body>
</html>
"""

class Handler(BaseHTTPRequestHandler):
    server_version = "UltimateV3-Thermal/1.0"
    def log_message(self, fmt, *args):
        print("[%s] %s" % (time.strftime("%H:%M:%S"), fmt % args))

    def _token_ok(self):
        qs = parse_qs(urlparse(self.path).query)
        tok = self.headers.get("X-Token") or (qs.get("token") or [None])[0]
        return tok == TOKEN

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self._send_html(HTML)
            return
        if path == "/api/state":
            if not self._token_ok():
                self._send_json(401, {"error": "unauthorized"})
                return
            with LOCK:
                self._send_json(200, STATE.to_dict())
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if not self._token_ok():
            self._send_json(401, {"error": "unauthorized"})
            return

        length = int(self.headers.get("Content-Length", "0"))
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except Exception:
            data = {}

        with LOCK:
            if path == "/api/start":
                STATE.running = True
            elif path == "/api/stop":
                STATE.running = False
            elif path == "/api/reset":
                STATE.running = False
                STATE.tick = 0
                STATE.sim_seconds = 0.0
                STATE.pole_c = POLE_SETPOINT
                STATE.orbit_c = ORBIT_SETPOINT
                STATE.ring_c = RING_SETPOINT
                STATE.wind_running = True
                STATE.wind_speed_mps = WIND_BASE_SPEED
                STATE.wind_direction_deg = WIND_BASE_DIR
                STATE.wind_status = "RUNNING"
                STATE.magnetic_x = STATE.magnetic_y = 0.0
                STATE.magnetic_z = 1.0
            elif path == "/api/control":
                if "running" in data:
                    STATE.running = bool(data["running"])
                if "wind_running" in data:
                    STATE.wind_running = bool(data["wind_running"])
                if "speed" in data:
                    try:
                        STATE.speed = max(0.1, float(data["speed"]))
                    except Exception:
                        pass
                if data.get("reset"):
                    STATE.running = False
                    STATE.tick = 0
                    STATE.sim_seconds = 0.0
                    STATE.wind_running = True
                    STATE.wind_speed_mps = WIND_BASE_SPEED
                    STATE.wind_direction_deg = WIND_BASE_DIR
                    STATE.wind_status = "RUNNING"
            else:
                self._send_json(404, {"error": "not found"})
                return
            self._send_json(200, STATE.to_dict())

def main():
    threading.Thread(target=simulate_loop, daemon=True).start()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print("=" * 60)
    print(" Lightning Empire 終極端 · 層間熱傳導生溫 + 嚴格風凍結")
    print(" physical_control = False")
    print(" 開機預設：停止")
    print(" 風停止時數值完全凍結")
    print(" 綁定：%s:%d" % (HOST, PORT))
    print(" 瀏覽器：http://%s:%d" % (HOST, PORT))
    print(" Token：%s" % TOKEN)
    print("=" * 60)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\\n關閉中…")
    finally:
        httpd.server_close()

if __name__ == "__main__":
    main()
