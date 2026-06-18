from flask import Flask, render_template
from flask_socketio import SocketIO, emit
import sqlite3
import os

app = Flask(__name__)
app.config["SECRET_KEY"] = "travel_timeline_2024_secret"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

DB_PATH = os.path.join(os.path.dirname(__file__), "travel.db")


# ──────────────────────────────────────────
# DATABASE
# ──────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def setup_db():
    with get_db() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS trips (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                start_date TEXT    NOT NULL,
                end_date   TEXT    NOT NULL,
                created_at TEXT    DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS events (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id      INTEGER NOT NULL,
                event_date   TEXT    NOT NULL,
                event_time   TEXT    NOT NULL,
                name         TEXT    NOT NULL,
                description  TEXT    DEFAULT '',
                created_at   TEXT    DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (trip_id) REFERENCES trips(id)
            );
        """)


def get_current_trip():
    with get_db() as c:
        row = c.execute(
            "SELECT * FROM trips ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def get_events(trip_id):
    with get_db() as c:
        rows = c.execute(
            "SELECT * FROM events WHERE trip_id = ? ORDER BY event_date, event_time",
            (trip_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def broadcast_state():
    trip = get_current_trip()
    events = get_events(trip["id"]) if trip else []
    socketio.emit("state_update", {"trip": trip, "events": events})


# ──────────────────────────────────────────
# ROUTES
# ──────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


# ──────────────────────────────────────────
# SOCKET EVENTS
# ──────────────────────────────────────────

@socketio.on("connect")
def on_connect():
    trip = get_current_trip()
    events = get_events(trip["id"]) if trip else []
    emit("state_update", {"trip": trip, "events": events})


@socketio.on("create_trip")
def on_create_trip(data):
    with get_db() as c:
        c.execute(
            "INSERT INTO trips (start_date, end_date) VALUES (?, ?)",
            (data["start_date"], data["end_date"]),
        )
    broadcast_state()


@socketio.on("create_event")
def on_create_event(data):
    trip = get_current_trip()
    if not trip:
        return
    with get_db() as c:
        c.execute(
            """INSERT INTO events (trip_id, event_date, event_time, name, description)
               VALUES (?, ?, ?, ?, ?)""",
            (
                trip["id"],
                data["date"],
                data["time"],
                data["name"],
                data.get("description", ""),
            ),
        )
    broadcast_state()


@socketio.on("delete_trip")
def on_delete_trip():
    trip = get_current_trip()
    if trip:
        with get_db() as c:
            c.execute("DELETE FROM events WHERE trip_id = ?", (trip["id"],))
            c.execute("DELETE FROM trips WHERE id = ?", (trip["id"],))
    broadcast_state()


# ──────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────

if __name__ == "__main__":
    setup_db()
    print("\n  ✈️  Travel Timeline rodando em http://localhost:5000\n")
    socketio.run(app, debug=True, host="0.0.0.0", port=5000)
