"""ZENTRA dashboard backend: MQTT ingest, SQLite history, REST, WebSocket."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import math
import os
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("ZENTRA_DB", ROOT / "data" / "zentra.db"))
WEB_DIR = ROOT / "web"
WEB2_DIR = ROOT / "web2"
MQTT_HOST = os.getenv("ZENTRA_MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("ZENTRA_MQTT_PORT", "1883"))
RETENTION_DAYS = int(os.getenv("ZENTRA_RETENTION_DAYS", "30"))
RAW_RETENTION_DAYS = int(os.getenv("ZENTRA_RAW_RETENTION_DAYS", "30"))

DB_PATH.parent.mkdir(parents=True, exist_ok=True)
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.row_factory = sqlite3.Row
db.execute("PRAGMA journal_mode=WAL")
db.execute("PRAGMA synchronous=NORMAL")
db.execute("PRAGMA busy_timeout=5000")
db_lock = threading.Lock()
mqtt_connected = False


def now_ms() -> int:
    return int(time.time() * 1000)


def iso_local(ms: int | None) -> str:
    if not ms:
        return ""
    return datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="seconds")


def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def init_db() -> None:
    with db_lock:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS machines (
                id TEXT PRIMARY KEY,
                name TEXT,
                online INTEGER NOT NULL DEFAULT 0,
                last_seen INTEGER,
                fw TEXT,
                calib TEXT,
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS deleted_machines (
                id TEXT PRIMARY KEY,
                deleted_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id TEXT NOT NULL,
                boot_id TEXT,
                seq INTEGER,
                ts INTEGER NOT NULL,
                received_at INTEGER NOT NULL,
                status TEXT NOT NULL,
                score REAL,
                thr_alert REAL,
                thr_danger REAL,
                rms_x REAL,
                rms_y REAL,
                rms_z REAL,
                temp_c REAL,
                rssi INTEGER,
                uptime_s INTEGER,
                dropped INTEGER,
                calib TEXT,
                fw TEXT,
                UNIQUE (machine_id, boot_id, seq)
            );
            CREATE INDEX IF NOT EXISTS idx_telemetry_machine_ts
                ON telemetry (machine_id, ts);

            CREATE TABLE IF NOT EXISTS aggregates_1m (
                machine_id TEXT NOT NULL,
                bucket_ts INTEGER NOT NULL,
                n INTEGER NOT NULL DEFAULT 0,
                score_sum REAL NOT NULL DEFAULT 0,
                score_max REAL NOT NULL DEFAULT 0,
                rms_x_sum REAL NOT NULL DEFAULT 0,
                rms_y_sum REAL NOT NULL DEFAULT 0,
                rms_z_sum REAL NOT NULL DEFAULT 0,
                temp_sum REAL NOT NULL DEFAULT 0,
                temp_max REAL NOT NULL DEFAULT 0,
                temp_n INTEGER NOT NULL DEFAULT 0,
                alert_count INTEGER NOT NULL DEFAULT 0,
                danger_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (machine_id, bucket_ts)
            );

            CREATE TABLE IF NOT EXISTS latest_waveforms (
                machine_id TEXT PRIMARY KEY,
                ts INTEGER NOT NULL,
                status TEXT,
                fs INTEGER,
                n INTEGER,
                scale_g REAL,
                data TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS waveforms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id TEXT NOT NULL,
                ts INTEGER NOT NULL,
                status TEXT,
                fs INTEGER,
                n INTEGER,
                scale_g REAL,
                data TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_waveforms_machine_ts
                ON waveforms (machine_id, ts);

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id TEXT,
                ts INTEGER NOT NULL,
                type TEXT NOT NULL,
                detail TEXT
            );

            CREATE TABLE IF NOT EXISTS service_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id TEXT NOT NULL,
                title TEXT NOT NULL,
                detail TEXT,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open',
                assignee TEXT,
                created_at INTEGER NOT NULL,
                closed_at INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_tickets_machine
                ON service_tickets (machine_id, created_at);
            """
        )
        # Existing databases predate the fleet registry columns.
        machine_cols = {row[1] for row in db.execute("PRAGMA table_info(machines)")}
        for name, ddl in (
            ("axis_type", "TEXT"),
            ("machine_type", "TEXT"),
            ("ip_addr", "TEXT"),
        ):
            if name not in machine_cols:
                db.execute(f"ALTER TABLE machines ADD COLUMN {name} {ddl}")
        db.commit()


def normalize_status(value: Any) -> str:
    status = str(value or "UNKNOWN").upper()
    return status if status in ("NORMAL", "ALERT", "DANGER") else "UNKNOWN"


def payload_ts(payload: dict[str, Any]) -> int:
    ts = payload.get("ts_device")
    if isinstance(ts, (int, float)):
        ts = int(ts)
        if ts < 10**12:  # seconds from a device without NTP
            ts *= 1000
        if abs(ts - now_ms()) < 5 * 60_000:
            return ts
    return now_ms()


def upsert_machine(machine_id: str, payload: dict[str, Any], online: int = 1) -> None:
    if db.execute("SELECT 1 FROM deleted_machines WHERE id = ?", (machine_id,)).fetchone():
        return
    db.execute(
        """
        INSERT INTO machines (
            id, name, online, last_seen, fw, calib, created_at,
            axis_type, machine_type, ip_addr
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name = COALESCE(excluded.name, machines.name),
            online = excluded.online,
            last_seen = excluded.last_seen,
            fw = COALESCE(excluded.fw, machines.fw),
            calib = COALESCE(excluded.calib, machines.calib),
            axis_type = COALESCE(excluded.axis_type, machines.axis_type),
            machine_type = COALESCE(excluded.machine_type, machines.machine_type),
            ip_addr = COALESCE(excluded.ip_addr, machines.ip_addr)
        """,
        (
            machine_id,
            payload.get("name"),
            online,
            now_ms(),
            payload.get("fw"),
            payload.get("calib"),
            now_ms(),
            payload.get("axis_type"),
            payload.get("machine_type"),
            payload.get("ip_addr"),
        ),
    )


def machine_deleted(machine_id: str) -> bool:
    with db_lock:
        return db.execute(
            "SELECT 1 FROM deleted_machines WHERE id = ?", (machine_id,)
        ).fetchone() is not None


def health_index(score: Any, thr_alert: Any, thr_danger: Any, temp_c: Any) -> float | None:
    if score is None:
        return None
    alert = float(thr_alert or 65.2692)
    danger = float(thr_danger or 76.8032)
    s = float(score)
    if s <= 0:
        health = 100.0
    elif s < alert:
        health = 100 - 30 * (s / max(alert, 1e-6))
    elif s < danger:
        health = 70 - 40 * ((s - alert) / max(danger - alert, 1e-6))
    else:
        health = 30 * max(0.0, 1 - (s - danger) / max(danger, 1e-6))
    if temp_c is not None:
        if float(temp_c) > 60:
            health = min(health, 40)
        elif float(temp_c) > 45:
            health = min(health, 70)
    return round(max(0.0, min(100.0, health)), 1)


DIAGNOSIS = {
    "NORMAL": (
        "Tidak ada indikasi anomali getaran. Spindle beroperasi dalam batas normal.",
        "Lanjutkan operasi. Inspeksi rutin tiap 500 jam.",
    ),
    "ALERT": (
        "Deviasi getaran terdeteksi di atas baseline. Cek keseimbangan chuck dan pelumasan bearing.",
        "Jadwalkan inspeksi dalam 7 hari.",
    ),
    "DANGER": (
        "Anomali getaran tinggi. Indikasi awal degradasi bearing atau unbalance berat.",
        "Hentikan mesin, inspeksi bearing segera. SLA < 4 jam.",
    ),
}


def derive(row: dict[str, Any]) -> dict[str, Any]:
    if "last_seen" in row:
        fresh = now_ms() - int(row.get("last_seen") or 0) < 15_000
        row["online"] = 1 if row.get("online") and fresh else 0
    x, y, z = (row.get("rms_x"), row.get("rms_y"), row.get("rms_z"))
    if None not in (x, y, z):
        row["v_rms_g"] = round(math.sqrt(x * x + y * y + z * z), 4)
        row["n1_rms_g"] = round(math.sqrt(x * x + y * y), 4)
    else:
        row["v_rms_g"] = None
        row["n1_rms_g"] = None
    online = bool(row.get("online"))
    status = normalize_status(row.get("status")) if online else "UNKNOWN"
    row["status"] = status
    vib_values = [v for v in (x, y, z) if v is not None]
    row["vibration_ok"] = bool(vib_values) and (
        status != "UNKNOWN" or any(abs(float(v)) > 1e-9 for v in vib_values)
    )
    row["health_index"] = health_index(
        row.get("score"), row.get("thr_alert"), row.get("thr_danger"), row.get("temp_c")
    ) if status != "UNKNOWN" else None
    has_temp = row.get("temp_c") is not None
    if not online:
        diag = "Node tidak mengirim data. Nilai terakhir mungkin sudah tidak berlaku."
        action = "Periksa daya dan koneksi Wi-Fi node."
    elif status == "UNKNOWN" and has_temp and not row["vibration_ok"]:
        diag = (
            "Suhu masih terkirim, tetapi getaran tidak terbaca. "
            "Sensor ADXL345 kemungkinan tidak terpasang atau gagal init."
        )
        action = "Periksa kabel dan koneksi SPI ADXL345. Suhu tetap dipantau."
    elif status == "UNKNOWN":
        diag = "Telemetri masuk, tetapi status getaran belum dapat ditentukan."
        action = "Biarkan mesin berjalan untuk pengumpulan baseline, lalu cek kalibrasi."
    else:
        diag, action = DIAGNOSIS[status]
    row["diag"] = diag
    row["action"] = action
    return row


def ingest_telemetry(machine_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    ts = payload_ts(payload)
    received = now_ms()
    status = normalize_status(payload.get("status"))
    rms = payload.get("rms_g") or {}
    score = payload.get("score")
    temp = payload.get("temp_c")
    thr_alert = payload.get("thr_alert")
    thr_danger = payload.get("thr_danger")

    with db_lock:
        upsert_machine(machine_id, payload)
        cur = db.execute(
            """
            INSERT OR IGNORE INTO telemetry (
                machine_id, boot_id, seq, ts, received_at, status, score,
                thr_alert, thr_danger, rms_x, rms_y, rms_z, temp_c, rssi,
                uptime_s, dropped, calib, fw
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                machine_id,
                payload.get("boot_id"),
                payload.get("seq"),
                ts,
                received,
                status,
                score,
                thr_alert,
                thr_danger,
                rms.get("x"),
                rms.get("y"),
                rms.get("z"),
                temp,
                payload.get("rssi"),
                payload.get("uptime_s"),
                payload.get("dropped"),
                payload.get("calib"),
                payload.get("fw"),
            ),
        )
        if cur.rowcount:
            bucket = ts // 60_000 * 60_000
            db.execute(
                """
                INSERT INTO aggregates_1m (
                    machine_id, bucket_ts, n, score_sum, score_max,
                    rms_x_sum, rms_y_sum, rms_z_sum,
                    temp_sum, temp_max, temp_n, alert_count, danger_count
                ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(machine_id, bucket_ts) DO UPDATE SET
                    n = n + 1,
                    score_sum = score_sum + excluded.score_sum,
                    score_max = MAX(score_max, excluded.score_max),
                    rms_x_sum = rms_x_sum + excluded.rms_x_sum,
                    rms_y_sum = rms_y_sum + excluded.rms_y_sum,
                    rms_z_sum = rms_z_sum + excluded.rms_z_sum,
                    temp_sum = temp_sum + excluded.temp_sum,
                    temp_max = MAX(temp_max, excluded.temp_max),
                    temp_n = temp_n + excluded.temp_n,
                    alert_count = alert_count + excluded.alert_count,
                    danger_count = danger_count + excluded.danger_count
                """,
                (
                    machine_id,
                    bucket,
                    float(score or 0),
                    float(score or 0),
                    float(rms.get("x") or 0),
                    float(rms.get("y") or 0),
                    float(rms.get("z") or 0),
                    float(temp or 0),
                    float(temp or 0),
                    1 if temp is not None else 0,
                    1 if status == "ALERT" else 0,
                    1 if status == "DANGER" else 0,
                ),
            )
        db.commit()

    if not cur.rowcount:
        return None
    return {
        "machine_id": machine_id,
        "ts": ts,
        "received_at": received,
        "status": status,
        "score": score,
        "thr_alert": thr_alert,
        "thr_danger": thr_danger,
        "rms_x": rms.get("x"),
        "rms_y": rms.get("y"),
        "rms_z": rms.get("z"),
        "temp_c": temp,
        "rssi": payload.get("rssi"),
        "uptime_s": payload.get("uptime_s"),
        "dropped": payload.get("dropped"),
        "calib": payload.get("calib"),
        "fw": payload.get("fw"),
    }


def ingest_waveform(machine_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ts = payload_ts(payload)
    status = normalize_status(payload.get("status"))
    data = str(payload.get("data") or "")
    row = {
        "machine_id": machine_id,
        "ts": ts,
        "status": status,
        "fs": payload.get("fs"),
        "n": payload.get("n"),
        "scale_g": payload.get("scale_g"),
        "data": data,
    }
    with db_lock:
        upsert_machine(machine_id, payload)
        db.execute(
            """
            INSERT INTO latest_waveforms (machine_id, ts, status, fs, n, scale_g, data)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(machine_id) DO UPDATE SET
                ts = excluded.ts, status = excluded.status, fs = excluded.fs,
                n = excluded.n, scale_g = excluded.scale_g, data = excluded.data
            """,
            (machine_id, ts, status, payload.get("fs"), payload.get("n"),
             payload.get("scale_g"), data),
        )
        if status in ("ALERT", "DANGER"):
            db.execute(
                """
                INSERT INTO waveforms
                    (machine_id, ts, status, fs, n, scale_g, data, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (machine_id, ts, status, payload.get("fs"), payload.get("n"),
                 payload.get("scale_g"), data, now_ms()),
            )
        db.commit()
    return row


def ingest_status(machine_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    online = 1 if payload.get("online", True) else 0
    with db_lock:
        upsert_machine(machine_id, payload, online=online)
        db.commit()
    return {"machine_id": machine_id, "online": bool(online), "ts": now_ms()}


def ingest_event(machine_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    ts = payload_ts(payload)
    event = {
        "machine_id": machine_id,
        "ts": ts,
        "type": str(payload.get("type") or "event"),
        "detail": payload.get("detail"),
    }
    with db_lock:
        db.execute(
            "INSERT INTO events (machine_id, ts, type, detail) VALUES (?, ?, ?, ?)",
            (machine_id, ts, event["type"], event["detail"]),
        )
        db.commit()
    return event


class Hub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    def broadcast(self, message: dict[str, Any]) -> None:
        if not self.clients or self.loop is None:
            return
        asyncio.run_coroutine_threadsafe(self._broadcast(message), self.loop)

    async def _broadcast(self, message: dict[str, Any]) -> None:
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


hub = Hub()
mqtt_client: mqtt.Client | None = None


def on_connect(client: mqtt.Client, userdata: Any, flags: Any,
               reason_code: Any, properties: Any) -> None:
    global mqtt_connected
    mqtt_connected = reason_code == 0
    if mqtt_connected:
        client.subscribe("zentra/+/telemetry", qos=0)
        client.subscribe("zentra/+/waveform", qos=0)
        client.subscribe("zentra/+/status", qos=1)
        client.subscribe("zentra/+/event", qos=1)
        print(f"[mqtt] connected to {MQTT_HOST}:{MQTT_PORT}")


def on_disconnect(client: mqtt.Client, userdata: Any, flags: Any,
                  reason_code: Any, properties: Any) -> None:
    global mqtt_connected
    mqtt_connected = False
    print(f"[mqtt] disconnected: {reason_code}")


def on_message(client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
    parts = msg.topic.split("/")
    if len(parts) != 3 or parts[0] != "zentra":
        return
    _, machine_id, kind = parts
    if machine_deleted(machine_id):
        return
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"[mqtt] bad payload on {msg.topic}: {exc}")
        return
    if not isinstance(payload, dict):
        return
    payload.setdefault("machine_id", machine_id)
    try:
        if kind == "telemetry":
            row = ingest_telemetry(machine_id, payload)
            if row:
                hub.broadcast({"type": "telemetry", "data": row})
        elif kind == "waveform":
            row = ingest_waveform(machine_id, payload)
            hub.broadcast({"type": "waveform", "data": row})
        elif kind == "status":
            hub.broadcast({"type": "status", "data": ingest_status(machine_id, payload)})
        elif kind == "event":
            hub.broadcast({"type": "event", "data": ingest_event(machine_id, payload)})
    except Exception as exc:
        print(f"[mqtt] ingest failed on {msg.topic}: {exc}")


def start_mqtt() -> None:
    global mqtt_client
    mqtt_client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"zentra-backend-{os.getpid()}",
        clean_session=True,
    )
    mqtt_client.on_connect = on_connect
    mqtt_client.on_disconnect = on_disconnect
    mqtt_client.on_message = on_message
    mqtt_client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
    mqtt_client.loop_start()


async def retention_loop() -> None:
    while True:
        cutoff = now_ms() - RAW_RETENTION_DAYS * 86_400_000
        try:
            with db_lock:
                db.execute("DELETE FROM telemetry WHERE ts < ?", (cutoff,))
                db.execute("DELETE FROM waveforms WHERE ts < ?", (cutoff,))
                db.execute("DELETE FROM events WHERE ts < ?", (cutoff,))
                db.commit()
        except Exception as exc:
            print(f"[retention] {exc}")
        await asyncio.sleep(6 * 3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    hub.loop = asyncio.get_running_loop()
    start_mqtt()
    task = asyncio.create_task(retention_loop())
    yield
    task.cancel()
    if mqtt_client:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()


app = FastAPI(title="ZENTRA Dashboard", lifespan=lifespan)


def query(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    with db_lock:
        return db.execute(sql, params).fetchall()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "mqtt": mqtt_connected, "db": str(DB_PATH), "time": now_ms()}


@app.get("/api/machines")
def machines() -> list[dict[str, Any]]:
    rows = query(
        """
        SELECT m.id, m.name, m.online, m.last_seen, m.fw, m.calib,
               m.axis_type, m.machine_type, m.ip_addr,
               t.status, t.score, t.temp_c, t.ts, t.uptime_s,
               t.rms_x, t.rms_y, t.rms_z, t.thr_alert, t.thr_danger
        FROM machines m
        LEFT JOIN telemetry t ON t.id = (
            SELECT id FROM telemetry
            WHERE machine_id = m.id
            ORDER BY ts DESC, id DESC LIMIT 1
        )
        ORDER BY m.id
        """
    )
    return [derive(dict(r)) for r in rows]


@app.get("/api/events")
def status_events(
    hours: int = Query(24, ge=1, le=24 * 30),
    limit: int = Query(200, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """Status transitions, reconstructed from stored telemetry."""
    since = now_ms() - hours * 3_600_000
    rows = query(
        """
        WITH transitions AS (
            SELECT machine_id, ts, status AS to_status,
                   LAG(status) OVER (
                       PARTITION BY machine_id ORDER BY ts, id
                   ) AS from_status
            FROM telemetry
            WHERE ts >= ?
        )
        SELECT t.machine_id, m.name AS machine_name, t.ts,
               t.from_status, t.to_status
        FROM transitions t
        LEFT JOIN machines m ON m.id = t.machine_id
        WHERE t.from_status IS NOT NULL AND t.from_status != t.to_status
        ORDER BY t.ts DESC
        LIMIT ?
        """,
        (since, limit),
    )
    return [dict(r) for r in rows]


class MachineIn(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    name: str | None = None
    ip_addr: str | None = None
    axis_type: str = "3-Axis"
    machine_type: str = "CNC Turning"


@app.post("/api/machines", status_code=201)
def create_machine(body: MachineIn) -> dict[str, Any]:
    machine_id = body.id.strip()
    with db_lock:
        db.execute("DELETE FROM deleted_machines WHERE id = ?", (machine_id,))
        db.execute(
            """
            INSERT INTO machines (
                id, name, online, last_seen, created_at, axis_type, machine_type, ip_addr
            ) VALUES (?, ?, 0, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = COALESCE(excluded.name, machines.name),
                axis_type = excluded.axis_type,
                machine_type = excluded.machine_type,
                ip_addr = COALESCE(excluded.ip_addr, machines.ip_addr)
            """,
            (
                machine_id,
                body.name or machine_id,
                now_ms(),
                now_ms(),
                body.axis_type,
                body.machine_type,
                body.ip_addr,
            ),
        )
        db.commit()
    return {"id": machine_id}


@app.delete("/api/machines/{machine_id}")
def delete_machine(machine_id: str) -> dict[str, str]:
    with db_lock:
        if not db.execute("SELECT 1 FROM machines WHERE id = ?", (machine_id,)).fetchone():
            raise HTTPException(404, "machine not found")
        db.execute(
            "INSERT OR REPLACE INTO deleted_machines (id, deleted_at) VALUES (?, ?)",
            (machine_id, now_ms()),
        )
        for table in ("telemetry", "aggregates_1m", "latest_waveforms", "waveforms", "events", "service_tickets"):
            db.execute(f"DELETE FROM {table} WHERE machine_id = ?", (machine_id,))
        db.execute("DELETE FROM machines WHERE id = ?", (machine_id,))
        db.commit()
    return {"id": machine_id}


class TicketIn(BaseModel):
    machine_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=3, max_length=200)
    detail: str | None = None
    priority: str = "medium"
    assignee: str | None = None


class TicketPatch(BaseModel):
    status: str | None = None
    assignee: str | None = None


@app.get("/api/tickets")
def tickets() -> list[dict[str, Any]]:
    rows = query(
        """
        SELECT s.*, m.name AS machine_name
        FROM service_tickets s
        LEFT JOIN machines m ON m.id = s.machine_id
        ORDER BY s.created_at DESC LIMIT 200
        """
    )
    return [dict(r) for r in rows]


@app.post("/api/tickets", status_code=201)
def create_ticket(body: TicketIn) -> dict[str, Any]:
    with db_lock:
        cur = db.execute(
            """
            INSERT INTO service_tickets
                (machine_id, title, detail, priority, status, assignee, created_at)
            VALUES (?, ?, ?, ?, 'open', ?, ?)
            """,
            (body.machine_id, body.title, body.detail, body.priority,
             body.assignee, now_ms()),
        )
        db.commit()
        row = db.execute("SELECT * FROM service_tickets WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@app.patch("/api/tickets/{ticket_id}")
def update_ticket(ticket_id: int, body: TicketPatch) -> dict[str, Any]:
    if body.status is not None and body.status not in ("open", "in_progress", "closed"):
        raise HTTPException(422, "status must be open, in_progress or closed")
    fields, values = [], []
    if body.assignee is not None:
        fields.append("assignee = ?")
        values.append(body.assignee)
    if body.status is not None:
        fields.append("status = ?")
        values.append(body.status)
        fields.append("closed_at = ?")
        values.append(now_ms() if body.status == "closed" else None)
    if not fields:
        raise HTTPException(422, "no fields to update")
    values.append(ticket_id)
    with db_lock:
        cur = db.execute(f"UPDATE service_tickets SET {', '.join(fields)} WHERE id = ?", values)
        db.commit()
        if not cur.rowcount:
            raise HTTPException(404, "ticket not found")
        row = db.execute("SELECT * FROM service_tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(row)


@app.get("/api/machines/{machine_id}/latest")
def latest(machine_id: str) -> dict[str, Any]:
    row = query(
        """
        SELECT * FROM telemetry
        WHERE machine_id = ?
        ORDER BY ts DESC, id DESC LIMIT 1
        """,
        (machine_id,),
    )
    if not row:
        raise HTTPException(404, "no telemetry for machine")
    data = dict(row[0])
    data["online"] = 1
    return derive(data)


@app.get("/api/machines/{machine_id}/telemetry")
def telemetry(
    machine_id: str,
    minutes: int = Query(5, ge=1, le=43_200),
    limit: int = Query(600, ge=1, le=20_000),
    from_ts: int | None = None,
    to_ts: int | None = None,
) -> list[dict[str, Any]]:
    end = to_ts or now_ms()
    start = from_ts or end - minutes * 60_000
    rows = query(
        """
        SELECT * FROM (
            SELECT * FROM telemetry
            WHERE machine_id = ? AND ts >= ? AND ts <= ?
            ORDER BY ts DESC, id DESC LIMIT ?
        ) ORDER BY ts ASC
        """,
        (machine_id, start, end, limit),
    )
    return [dict(r) for r in rows]


@app.get("/api/machines/{machine_id}/aggregates")
def aggregates(
    machine_id: str,
    hours: int = Query(24, ge=1, le=24 * 40),
    from_ts: int | None = None,
    to_ts: int | None = None,
) -> list[dict[str, Any]]:
    end = to_ts or now_ms()
    start = from_ts or end - hours * 3_600_000
    rows = query(
        """
        SELECT bucket_ts, n,
               score_sum * 1.0 / n AS score_avg,
               score_max,
               rms_x_sum * 1.0 / n AS rms_x_avg,
               rms_y_sum * 1.0 / n AS rms_y_avg,
               rms_z_sum * 1.0 / n AS rms_z_avg,
               CASE WHEN temp_n > 0 THEN temp_sum * 1.0 / temp_n END AS temp_avg,
               CASE WHEN temp_n > 0 THEN temp_max END AS temp_max,
               alert_count, danger_count
        FROM aggregates_1m
        WHERE machine_id = ? AND bucket_ts >= ? AND bucket_ts <= ?
        ORDER BY bucket_ts ASC
        """,
        (machine_id, start, end),
    )
    return [dict(r) for r in rows]


@app.get("/api/machines/{machine_id}/waveform/latest")
def waveform_latest(machine_id: str) -> dict[str, Any]:
    rows = query("SELECT * FROM latest_waveforms WHERE machine_id = ?", (machine_id,))
    if not rows:
        raise HTTPException(404, "no waveform for machine")
    return dict(rows[0])


def csv_rows(sql: str, params: tuple, header: list[str]):
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(sql, params)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(header)
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)
        for row in cur:
            writer.writerow([row[k] for k in header])
            if buf.tell() > 64 * 1024:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate(0)
        if buf.tell():
            yield buf.getvalue()
    finally:
        conn.close()


@app.get("/api/machines/{machine_id}/export.csv")
def export_csv(
    machine_id: str,
    kind: str = Query("raw", pattern="^(raw|1m)$"),
    from_ts: int | None = None,
    to_ts: int | None = None,
) -> StreamingResponse:
    end = to_ts or now_ms()
    start = from_ts or end - 86_400_000
    if kind == "raw":
        header = [
            "time_iso", "ts", "machine_id", "status", "score", "thr_alert",
            "thr_danger", "rms_x", "rms_y", "rms_z", "temp_c", "rssi",
            "uptime_s", "dropped", "calib", "fw", "boot_id", "seq",
        ]
        sql = """
            SELECT strftime('%Y-%m-%dT%H:%M:%S', ts / 1000, 'unixepoch', 'localtime') AS time_iso,
                   ts, machine_id, status, score, thr_alert, thr_danger,
                   rms_x, rms_y, rms_z, temp_c, rssi, uptime_s, dropped,
                   calib, fw, boot_id, seq
            FROM telemetry
            WHERE machine_id = ? AND ts >= ? AND ts <= ?
            ORDER BY ts ASC
        """
    else:
        header = [
            "time_iso", "bucket_ts", "machine_id", "n", "score_avg", "score_max",
            "rms_x_avg", "rms_y_avg", "rms_z_avg", "temp_avg", "temp_max",
            "alert_count", "danger_count",
        ]
        sql = """
            SELECT strftime('%Y-%m-%dT%H:%M:%S', bucket_ts / 1000, 'unixepoch', 'localtime') AS time_iso,
                   bucket_ts, machine_id, n,
                   score_sum * 1.0 / n AS score_avg, score_max,
                   rms_x_sum * 1.0 / n AS rms_x_avg,
                   rms_y_sum * 1.0 / n AS rms_y_avg,
                   rms_z_sum * 1.0 / n AS rms_z_avg,
                   CASE WHEN temp_n > 0 THEN temp_sum * 1.0 / temp_n END AS temp_avg,
                   CASE WHEN temp_n > 0 THEN temp_max END AS temp_max,
                   alert_count, danger_count
            FROM aggregates_1m
            WHERE machine_id = ? AND bucket_ts >= ? AND bucket_ts <= ?
            ORDER BY bucket_ts ASC
        """

    def generate():
        for chunk in csv_rows(sql, (machine_id, start, end), header):
            yield chunk

    filename = f"zentra-{machine_id}-{kind}-{datetime.now().strftime('%Y%m%d-%H%M')}.csv"
    return StreamingResponse(
        generate(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await hub.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)
    except Exception:
        hub.disconnect(ws)


app.mount("/v2", StaticFiles(directory=str(WEB2_DIR), html=True), name="web2")
app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
