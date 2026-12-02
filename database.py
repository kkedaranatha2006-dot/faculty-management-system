import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Optional, Union

from dotenv import load_dotenv
from flask import current_app, g
from werkzeug.security import generate_password_hash


PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    department TEXT,
    email TEXT NOT NULL CHECK (length(trim(email)) > 0),
    password_hash TEXT NOT NULL CHECK (length(trim(password_hash)) > 0),
    role TEXT NOT NULL CHECK (role IN ('HOD', 'FACULTY')),
    owner_hod_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    faculty_id INTEGER UNIQUE REFERENCES faculty(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'disabled')),
    must_change_password INTEGER NOT NULL DEFAULT 0
        CHECK (must_change_password IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (
        (role = 'HOD' AND owner_hod_id IS NULL)
        OR (role = 'FACULTY' AND owner_hod_id IS NOT NULL)
    ),
    CHECK (role = 'FACULTY' OR faculty_id IS NULL)
);

CREATE TABLE IF NOT EXISTS faculty (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    department TEXT NOT NULL CHECK (length(trim(department)) > 0),
    email TEXT NOT NULL CHECK (length(trim(email)) > 0),
    designation TEXT NOT NULL CHECK (length(trim(designation)) > 0),
    owner_hod_id INTEGER NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,
    user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS workload (
    id INTEGER PRIMARY KEY,
    faculty_id INTEGER NOT NULL
        REFERENCES faculty(id) ON DELETE CASCADE,
    subject TEXT NOT NULL CHECK (length(trim(subject)) > 0),
    class_name TEXT NOT NULL CHECK (length(trim(class_name)) > 0),
    semester TEXT NOT NULL CHECK (length(trim(semester)) > 0),
    hours INTEGER NOT NULL
        CHECK (typeof(hours) = 'integer' AND hours BETWEEN 1 AND 40),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS timetable (
    id INTEGER PRIMARY KEY,
    faculty_id INTEGER NOT NULL
        REFERENCES faculty(id) ON DELETE CASCADE,
    subject TEXT NOT NULL CHECK (length(trim(subject)) > 0),
    class_name TEXT NOT NULL CHECK (length(trim(class_name)) > 0),
    semester TEXT NOT NULL CHECK (length(trim(semester)) > 0),
    day TEXT NOT NULL
        CHECK (day IN ('Monday', 'Tuesday', 'Wednesday', 'Thursday',
                       'Friday', 'Saturday')),
    period INTEGER NOT NULL CHECK (typeof(period) = 'integer' AND period > 0),
    start_time TEXT NOT NULL CHECK (length(trim(start_time)) > 0),
    end_time TEXT NOT NULL
        CHECK (length(trim(end_time)) > 0 AND end_time > start_time),
    room TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS duties (
    id INTEGER PRIMARY KEY,
    faculty_id INTEGER NOT NULL
        REFERENCES faculty(id) ON DELETE CASCADE,
    duty TEXT NOT NULL CHECK (length(trim(duty)) > 0),
    details TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_users_email
    ON users(email COLLATE NOCASE);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_hod_email_unique
    ON users(email COLLATE NOCASE) WHERE role = 'HOD';
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_unique
    ON users(username COLLATE NOCASE) WHERE username IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_users_owner_hod_id
    ON users(owner_hod_id);
CREATE INDEX IF NOT EXISTS idx_faculty_owner_hod_id
    ON faculty(owner_hod_id);
CREATE INDEX IF NOT EXISTS idx_workload_faculty_id
    ON workload(faculty_id);
CREATE INDEX IF NOT EXISTS idx_timetable_faculty_id
    ON timetable(faculty_id);
CREATE INDEX IF NOT EXISTS idx_duties_faculty_id
    ON duties(faculty_id);
"""


def get_database_path() -> Path:
    if os.getenv("VERCEL") == "1":
        return Path("/tmp/faculty_workload.db")
    configured_path = Path(
        os.getenv("DATABASE_PATH", "instance/faculty_workload.db")
    )
    if not configured_path.is_absolute():
        configured_path = PROJECT_ROOT / configured_path
    return configured_path.resolve()


def connect_db(database_path: Union[str, Path]) -> sqlite3.Connection:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(path), timeout=5.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    foreign_keys_enabled = connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()[0]
    if foreign_keys_enabled != 1:
        connection.close()
        raise RuntimeError("SQLite foreign key enforcement could not be enabled.")
    return connection


def get_db() -> sqlite3.Connection:
    if "database" not in g:
        g.database = connect_db(current_app.config["DATABASE_PATH"])
    return g.database


def close_db(_exception: Optional[BaseException] = None) -> None:
    connection = g.pop("database", None)
    if connection is not None:
        connection.close()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)


def init_db(database_path: Optional[Union[str, Path]] = None) -> Path:
    path = Path(database_path) if database_path is not None else get_database_path()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path = path.resolve()

    with closing(connect_db(path)) as connection:
        connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
        user_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(users)")
        }
        if "department" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN department TEXT")

        existing_hod = connection.execute(
            "SELECT id FROM users WHERE role = 'HOD' LIMIT 1"
        ).fetchone()
        if existing_hod is None:
            hod_cursor = connection.execute(
                "INSERT INTO users (name, department, email, password_hash, role) "
                "VALUES (?, ?, ?, ?, 'HOD')",
                (
                    "Dr. M. Suresh Kumar",
                    "Computer Science & Engineering",
                    "hod@cse.edu",
                    generate_password_hash("Admin@123456"),
                ),
            )
            hod_id = hod_cursor.lastrowid

            fac_cursor = connection.execute(
                "INSERT INTO faculty (name, department, email, designation, owner_hod_id) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    "Prof. Anitha Devi",
                    "Computer Science & Engineering",
                    "anitha@cse.edu",
                    "Associate Professor",
                    hod_id,
                ),
            )
            fac_id = fac_cursor.lastrowid
            user_cursor = connection.execute(
                "INSERT INTO users (username, name, email, password_hash, role, "
                "owner_hod_id, faculty_id, must_change_password) "
                "VALUES (?, ?, ?, ?, 'FACULTY', ?, ?, 0)",
                (
                    "anitha",
                    "Prof. Anitha Devi",
                    "anitha@cse.edu",
                    generate_password_hash("Faculty@123456"),
                    hod_id,
                    fac_id,
                ),
            )
            connection.execute(
                "UPDATE faculty SET user_id = ? WHERE id = ?",
                (user_cursor.lastrowid, fac_id),
            )
            connection.execute(
                "INSERT INTO workload (faculty_id, subject, class_name, semester, hours) "
                "VALUES (?, ?, ?, ?, ?)",
                (fac_id, "BCS503 - Theory of Computation", "5th Sem A", "5", 4),
            )
            connection.execute(
                "INSERT INTO workload (faculty_id, subject, class_name, semester, hours) "
                "VALUES (?, ?, ?, ?, ?)",
                (fac_id, "BCSL504 - Web Technology Lab", "5th Sem A", "5", 4),
            )
            connection.execute(
                "INSERT INTO timetable (faculty_id, subject, class_name, semester, "
                "day, period, start_time, end_time, room) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (fac_id, "BCS503 - Theory of Computation", "5th Sem A", "5",
                 "Monday", 1, "09:00", "10:00", "LH-101"),
            )
            connection.execute(
                "INSERT INTO duties (faculty_id, duty, details) VALUES (?, ?, ?)",
                (fac_id, "NBA Accreditation Coordinator", "Criteria 1-3 documentation & SAR review"),
            )
        connection.commit()

    return path
