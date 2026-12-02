#!/usr/bin/env python3
"""Dependency-free HTTP/WebSocket controller for the Fusion HAT PiCar-X."""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import signal
import struct
import time

HOST = "0.0.0.0"
PORT = 8000
ESP32_TCP_PORT = 8001
WATCHDOG_SECONDS = 0.30
MAX_STEERING_ANGLE = 25.0
# Measured mechanical steering center for this specific PiCar-X.
STEERING_CENTER_OFFSET = -16.0
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
X_CENTER = 1885
Y_CENTER = 1927
ADC_MIN = 0
ADC_MAX = 4095
ADC_DEAD_ZONE = 250

CONTROL_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PiCar Controller</title>
<style>
body{font-family:system-ui;background:#111;color:#eee;text-align:center;margin:0;padding:24px}
.status{font-weight:700;margin:12px}.ok{color:#55e080}.bad{color:#ff6b6b}
.grid{display:grid;grid-template-columns:90px 90px 90px;gap:12px;justify-content:center;margin:25px}
button{height:75px;font-size:30px;border:0;border-radius:14px;background:#333;color:white;touch-action:none}
button.active{background:#1687ff}.stop{background:#b21f2d!important;font-size:18px}
kbd{background:#333;border-radius:5px;padding:3px 7px}.note{color:#aaa;max-width:600px;margin:auto}
</style></head><body>
<h1>PiCar Controller</h1><div id="status" class="status bad">Connecting…</div>
<div class="grid">
 <span></span><button data-key="up">▲</button><span></span>
 <button data-key="left">◀</button><button id="stop" class="stop">STOP</button><button data-key="right">▶</button>
 <span></span><button data-key="down">▼</button><span></span>
</div>
<p><kbd>↑↓←→</kbd> or <kbd>WASD</kbd> — release keys to stop</p>
<p class="note">Keep this page focused. Losing the connection stops both motors automatically.</p>
<script>
const state={up:false,down:false,left:false,right:false}; let ws, seq=0;
const status=document.getElementById('status');
function show(text,ok){status.textContent=text;status.className='status '+(ok?'ok':'bad')}
function connect(){
 ws=new WebSocket(`ws://${location.host}/ws`);
 ws.onopen=()=>show('CONNECTED — READY',true);
 ws.onclose=()=>{clearState();show('DISCONNECTED — MOTORS STOPPED',false);setTimeout(connect,700)};
 ws.onerror=()=>ws.close();
}
function clearState(){for(const k in state)state[k]=false;document.querySelectorAll('button').forEach(b=>b.classList.remove('active'))}
function send(){if(!ws||ws.readyState!==1)return;
 const throttle=(state.up?1:0)-(state.down?1:0);
 const steering=(state.right?1:0)-(state.left?1:0);
 ws.send(JSON.stringify({sequence:seq++,throttle,steering,client_ms:Date.now()}));
}
const keyMap={ArrowUp:'up',w:'up',W:'up',ArrowDown:'down',s:'down',S:'down',ArrowLeft:'left',a:'left',A:'left',ArrowRight:'right',d:'right',D:'right'};
addEventListener('keydown',e=>{if(e.code==='Space'){e.preventDefault();clearState();send();return}const k=keyMap[e.key];if(k){e.preventDefault();state[k]=true}});
addEventListener('keyup',e=>{const k=keyMap[e.key];if(k){e.preventDefault();state[k]=false}});
addEventListener('blur',()=>{clearState();send()});
document.querySelectorAll('[data-key]').forEach(b=>{const k=b.dataset.key;
 const on=e=>{e.preventDefault();state[k]=true;b.classList.add('active')};
 const off=e=>{e.preventDefault();state[k]=false;b.classList.remove('active');send()};
 b.addEventListener('pointerdown',on);b.addEventListener('pointerup',off);b.addEventListener('pointercancel',off);b.addEventListener('pointerleave',off)});
document.getElementById('stop').addEventListener('pointerdown',e=>{e.preventDefault();clearState();send()});
setInterval(send,50); connect();
</script></body></html>"""


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def normalize_adc(raw: int, center: int) -> float:
    offset = raw - center
    if abs(offset) <= ADC_DEAD_ZONE:
        return 0.0
    if offset > 0:
        return clamp((offset - ADC_DEAD_ZONE) /
                     (ADC_MAX - center - ADC_DEAD_ZONE), 0.0, 1.0)
    return -clamp((-offset - ADC_DEAD_ZONE) /
                  (center - ADC_MIN - ADC_DEAD_ZONE), 0.0, 1.0)


class Vehicle:
    def __init__(self, armed: bool, max_power: float) -> None:
        self.armed = armed
        self.max_power = clamp(max_power, 1.0, 35.0)
        if armed:
            from fusion_hat.motor import Motor
            from fusion_hat.servo import Servo
            self.steering = Servo(0)
            self.left = Motor("M0", is_reversed=False)
            self.right = Motor("M1", is_reversed=True)
        self.stop()

    def apply(self, throttle: float, steering: float) -> None:
        if not self.armed:
            return
        self.steering.angle(
            STEERING_CENTER_OFFSET + steering * MAX_STEERING_ANGLE
        )
        power = throttle * self.max_power
        self.left.power(power)
        self.right.power(power)

    def stop(self) -> None:
        if self.armed:
            self.left.stop()
            self.right.stop()
            self.steering.angle(STEERING_CENTER_OFFSET)


async def read_frame(reader: asyncio.StreamReader) -> str | None:
    header = await reader.readexactly(2)
    opcode = header[0] & 0x0F
    masked = bool(header[1] & 0x80)
    length = header[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    if length > 4096:
        raise ValueError("frame too large")
    mask = await reader.readexactly(4) if masked else b""
    payload = await reader.readexactly(length)
    if masked:
        payload = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
    if opcode == 8:
        return None
    if opcode != 1:
        return ""
    return payload.decode("utf-8")


class ControlServer:
    def __init__(self, vehicle: Vehicle) -> None:
        self.vehicle = vehicle
        self.active_writer: asyncio.StreamWriter | None = None
        self.last_command = 0.0
        self.last_sequence = -1
        self.active_source: str | None = None

    async def watchdog(self) -> None:
        while True:
            await asyncio.sleep(0.05)
            if self.last_command and time.monotonic() - self.last_command > WATCHDOG_SECONDS:
                self.vehicle.stop()
                self.last_command = 0.0
                self.active_source = None

    def apply_command(self, source: str, sequence: int,
                      throttle: float, steering: float) -> None:
        # The physical ESP32 controller has priority while it is alive.
        if source == "browser" and self.active_source == "esp32":
            return
        if source != self.active_source:
            self.last_sequence = -1
        if sequence <= self.last_sequence:
            return
        self.active_source = source
        self.last_sequence = sequence
        self.last_command = time.monotonic()
        self.vehicle.apply(clamp(throttle, -1, 1), clamp(steering, -1, 1))

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2.0)
            text = request.decode("latin-1")
            headers = {}
            for line in text.split("\r\n")[1:]:
                if ":" in line:
                    key, value = line.split(":", 1)
                    headers[key.lower().strip()] = value.strip()

            if headers.get("upgrade", "").lower() != "websocket":
                body = CONTROL_PAGE.encode()
                writer.write(
                    b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
                    + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                    + body
                )
                await writer.drain()
                return

            key = headers.get("sec-websocket-key")
            if not key:
                return
            accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest())
            writer.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
            await writer.drain()

            if self.active_writer and self.active_writer is not writer:
                self.active_writer.close()
            self.active_writer = writer
            self.last_sequence = -1
            self.vehicle.stop()

            while True:
                message = await read_frame(reader)
                if message is None:
                    break
                if not message:
                    continue
                data = json.loads(message)
                sequence = data.get("sequence")
                throttle = data.get("throttle")
                steering = data.get("steering")
                if type(sequence) is not int:
                    continue
                if type(throttle) not in (int, float) or type(steering) not in (int, float):
                    continue
                self.apply_command("browser", sequence,
                                   float(throttle), float(steering))
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError,
                UnicodeDecodeError, json.JSONDecodeError, ValueError, ConnectionError):
            pass
        finally:
            if self.active_writer is writer:
                self.active_writer = None
                self.last_command = 0.0
                self.vehicle.stop()
            writer.close()
            await writer.wait_closed()

    async def handle_esp32(self, reader: asyncio.StreamReader,
                           writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        print(f"ESP32 TCP connected: {peer}")
        self.vehicle.stop()
        try:
            while True:
                line = await asyncio.wait_for(reader.readline(), WATCHDOG_SECONDS)
                if not line or len(line) > 1024:
                    break
                data = json.loads(line)
                sequence = data.get("sequence")
                x_value = data.get("x")
                y_value = data.get("y")
                if type(sequence) is not int:
                    continue
                if type(x_value) is not int or not ADC_MIN <= x_value <= ADC_MAX:
                    continue
                if type(y_value) is not int or not ADC_MIN <= y_value <= ADC_MAX:
                    continue
                self.apply_command(
                    "esp32", sequence,
                    normalize_adc(y_value, Y_CENTER),
                    normalize_adc(x_value, X_CENTER),
                )
        except (asyncio.TimeoutError, asyncio.IncompleteReadError,
                json.JSONDecodeError, ValueError, ConnectionError):
            pass
        finally:
            if self.active_source == "esp32":
                self.active_source = None
                self.last_command = 0.0
                self.vehicle.stop()
            writer.close()
            await writer.wait_closed()
            print(f"ESP32 TCP disconnected: {peer}")


async def main_async(args: argparse.Namespace) -> None:
    vehicle = Vehicle(args.arm, args.max_power)
    controller = ControlServer(vehicle)
    server = await asyncio.start_server(controller.handle, HOST, args.port)
    esp32_server = await asyncio.start_server(
        controller.handle_esp32, HOST, args.esp32_port
    )
    asyncio.create_task(controller.watchdog())
    print(f"PiCar control page: http://192.168.50.1:{args.port}")
    try:
        async with server, esp32_server:
            await asyncio.gather(server.serve_forever(),
                                 esp32_server.serve_forever())
    finally:
        vehicle.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", action="store_true")
    parser.add_argument("--max-power", type=float, default=20.0)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--esp32-port", type=int, default=ESP32_TCP_PORT)
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
