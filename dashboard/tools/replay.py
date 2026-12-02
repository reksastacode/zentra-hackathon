#!/usr/bin/env python3
"""Publish synthetic ZENTRA telemetry so the dashboard can run without hardware."""

from __future__ import annotations

import argparse
import base64
import json
import math
import random
import struct
import threading
import time
import uuid

import paho.mqtt.client as mqtt

FS = 1000
N = 512
SCALE_G = 0.0039  # ADXL345 +/-16 g
THR_ALERT = 65.2692
THR_DANGER = 76.8032

FLEET = [
    {
        "id": "lathe-01",
        "name": "CNC Lathe EVO-1",
        "scenario": "mixed",
        "offset": 0,
        "machine_type": "CNC Turning",
        "axis_type": "3-Axis",
        "ip": "192.168.101.4",
    },
    {
        "id": "mill-01",
        "name": "CNC Milling DMU 50",
        "scenario": "normal",
        "offset": 0,
        "machine_type": "CNC Milling",
        "axis_type": "5-Axis",
        "ip": "192.168.101.5",
    },
    {
        "id": "drill-01",
        "name": "Drill Press Joglo VF-500i",
        "scenario": "mixed",
        "offset": 22,
        "machine_type": "CNC Milling",
        "axis_type": "3-Axis",
        "ip": "192.168.101.6",
    },
]


def clamp16(value: float) -> int:
    return max(-32768, min(32767, int(value)))


def build_wave(t: float, status: str) -> tuple[str, list[float]]:
    amp = {"NORMAL": 0.35, "ALERT": 0.85, "DANGER": 1.7}.get(status, 0.35)
    samples: list[int] = []
    sums = [0.0, 0.0, 0.0]
    for i in range(N):
        x = t + i / FS
        vx = amp * math.sin(2 * math.pi * 12.0 * x) + 0.12 * random.gauss(0, 1)
        vy = 0.55 * amp * math.sin(2 * math.pi * 24.0 * x + 0.7) + 0.12 * random.gauss(0, 1)
        vz = 0.30 * amp * math.sin(2 * math.pi * 36.0 * x + 1.1) + 0.12 * random.gauss(0, 1)
        sums[0] += vx * vx
        sums[1] += vy * vy
        sums[2] += vz * vz
        samples.extend((clamp16(vx / SCALE_G), clamp16(vy / SCALE_G), clamp16(vz / SCALE_G)))
    raw = struct.pack("<" + "h" * len(samples), *samples)
    return base64.b64encode(raw).decode(), [math.sqrt(v / N) for v in sums]


def status_for(elapsed: float, scenario: str, offset: float = 0.0) -> str:
    if scenario != "mixed":
        return scenario.upper()
    phase = (elapsed + offset) % 35
    if phase < 20:
        return "NORMAL"
    if phase < 30:
        return "ALERT"
    return "DANGER"


def run_machine(args: argparse.Namespace, cfg: dict) -> None:
    machine_id = cfg["id"]
    scenario = cfg["scenario"]
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"zentra-replay-{machine_id}-{uuid.uuid4().hex[:6]}",
    )
    status_topic = f"zentra/{machine_id}/status"
    client.will_set(status_topic, json.dumps({"online": False}), qos=1, retain=True)
    client.connect(args.host, args.port, 60)
    client.loop_start()
    client.publish(
        status_topic,
        json.dumps({"online": True, "fw": "replay-0.1"}),
        qos=1,
        retain=True,
    )

    boot_id = uuid.uuid4().hex[:6]
    seq = 0
    started = time.time()
    print(f"[replay] {machine_id} -> {args.host}:{args.port} ({scenario})")
    try:
        while True:
            elapsed = time.time() - started
            if args.duration and elapsed >= args.duration:
                break
            status = status_for(elapsed, scenario, cfg.get("offset", 0))
            now = time.time()
            wave_b64, rms = build_wave(now, status)
            score = {
                "NORMAL": 38 + 7 * math.sin(elapsed / 17) + random.uniform(-2, 2),
                "ALERT": 70 + random.uniform(-2, 2),
                "DANGER": 86 + random.uniform(-3, 3),
            }[status]
            temp = 31.5 + 1.8 * math.sin(elapsed / 90) + random.uniform(-0.15, 0.15)
            if status == "ALERT":
                temp += 1.5
            elif status == "DANGER":
                temp += 4.0

            telemetry = {
                "schema": 1,
                "machine_id": machine_id,
                "name": cfg.get("name") or machine_id,
                "machine_type": cfg.get("machine_type"),
                "axis_type": cfg.get("axis_type"),
                "ip_addr": cfg.get("ip"),
                "boot_id": boot_id,
                "seq": seq,
                "ts_device": int(time.time() * 1000),
                "status": status,
                "score": round(score, 2),
                "thr_alert": THR_ALERT,
                "thr_danger": THR_DANGER,
                "rms_g": {"x": round(rms[0], 4), "y": round(rms[1], 4), "z": round(rms[2], 4)},
                "temp_c": round(temp, 2),
                "rssi": -55 + random.randint(-4, 4),
                "uptime_s": int(elapsed),
                "dropped": 0,
                "calib": "provisional",
                "fw": "replay-0.1",
            }
            waveform = {
                "schema": 1,
                "machine_id": machine_id,
                "ts_device": telemetry["ts_device"],
                "status": status,
                "fs": FS,
                "n": N,
                "scale_g": SCALE_G,
                "encoding": "int16le_b64",
                "data": wave_b64,
            }
            client.publish(f"zentra/{machine_id}/telemetry", json.dumps(telemetry), qos=0)
            client.publish(f"zentra/{machine_id}/waveform", json.dumps(waveform), qos=0)
            if seq % 10 == 0:
                print(
                    f"[replay] {machine_id} t={elapsed:5.0f}s "
                    f"status={status:6s} score={score:5.1f} temp={temp:4.1f}"
                )
            seq += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass
    finally:
        client.publish(status_topic, json.dumps({"online": False}), qos=1, retain=True)
        time.sleep(0.1)
        client.loop_stop()
        client.disconnect()
        print(f"[replay] {machine_id} stopped")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--machine-id", default="lathe-01")
    parser.add_argument("--scenario", choices=["mixed", "normal", "alert", "danger"], default="mixed")
    parser.add_argument("--duration", type=float, default=0, help="seconds; 0 means forever")
    parser.add_argument("--interval", type=float, default=1.0, help="seconds between samples")
    parser.add_argument("--fleet", action="store_true", help="replay three machines for the fleet overview")
    args = parser.parse_args()

    if args.fleet:
        targets = FLEET
    else:
        targets = [
            {
                "id": args.machine_id,
                "name": args.machine_id,
                "scenario": args.scenario,
                "offset": 0,
            }
        ]

    threads = [
        threading.Thread(target=run_machine, args=(args, cfg), daemon=True)
        for cfg in targets
    ]
    for thread in threads:
        thread.start()
    try:
        while any(thread.is_alive() for thread in threads):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
