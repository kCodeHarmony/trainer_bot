"""Слой данных: SQLite для хранения тренировок, упражнений, подходов."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

DB_PATH = "data.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS workouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    received_at TEXT NOT NULL,
    raw_text   TEXT NOT NULL,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workout_id  INTEGER NOT NULL,
    position    INTEGER NOT NULL,
    name        TEXT NOT NULL,
    description TEXT NOT NULL,
    plan_hint   TEXT,
    done        INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (workout_id) REFERENCES workouts(id)
);
CREATE TABLE IF NOT EXISTS sets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id    INTEGER NOT NULL,
    position       INTEGER NOT NULL,
    weight         REAL NOT NULL,
    reps           INTEGER NOT NULL,
    is_bodyweight  INTEGER NOT NULL DEFAULT 0,
    note           TEXT,
    logged_at      TEXT NOT NULL,
    FOREIGN KEY (exercise_id) REFERENCES exercises(id)
);
CREATE INDEX IF NOT EXISTS idx_ex_workout ON exercises(workout_id);
CREATE INDEX IF NOT EXISTS idx_set_exercise ON sets(exercise_id);
"""


def init():
    with conn() as c:
        c.executescript(SCHEMA)


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def save_workout(raw_text: str) -> int:
    with conn() as c:
        cur = c.execute(
            "INSERT INTO workouts (received_at, raw_text) VALUES (?, ?)",
            (datetime.now().isoformat(), raw_text),
        )
        return cur.lastrowid


def save_exercise(workout_id, position, name, description, plan_hint):
    with conn() as c:
        c.execute(
            "INSERT INTO exercises (workout_id, position, name, description, plan_hint)"
            " VALUES (?, ?, ?, ?, ?)",
            (workout_id, position, name, description, plan_hint),
        )


def get_active_workout():
    with conn() as c:
        row = c.execute(
            "SELECT * FROM workouts WHERE finished_at IS NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def get_workout(workout_id):
    with conn() as c:
        row = c.execute("SELECT * FROM workouts WHERE id = ?", (workout_id,)).fetchone()
        return dict(row) if row else None


def get_exercises(workout_id):
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM exercises WHERE workout_id = ? ORDER BY position",
            (workout_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_exercise(exercise_id):
    with conn() as c:
        row = c.execute("SELECT * FROM exercises WHERE id = ?", (exercise_id,)).fetchone()
        return dict(row) if row else None


def get_sets(exercise_id):
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM sets WHERE exercise_id = ? ORDER BY position",
            (exercise_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def add_set(exercise_id, weight, reps, is_bodyweight, note):
    sets = get_sets(exercise_id)
    position = len(sets) + 1
    with conn() as c:
        c.execute(
            "INSERT INTO sets (exercise_id, position, weight, reps, is_bodyweight, note, logged_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (exercise_id, position, weight, reps, int(is_bodyweight), note, datetime.now().isoformat()),
        )
    return position


def remove_last_set(exercise_id) -> bool:
    with conn() as c:
        cur = c.execute(
            "DELETE FROM sets WHERE id = ("
            "  SELECT id FROM sets WHERE exercise_id = ? ORDER BY position DESC LIMIT 1"
            ")",
            (exercise_id,),
        )
        return cur.rowcount > 0


def mark_exercise_done(exercise_id, done=True):
    with conn() as c:
        c.execute("UPDATE exercises SET done = ? WHERE id = ?", (int(done), exercise_id))


def finish_workout(workout_id):
    with conn() as c:
        c.execute(
            "UPDATE workouts SET finished_at = ? WHERE id = ?",
            (datetime.now().isoformat(), workout_id),
        )
