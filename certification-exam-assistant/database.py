"""SQLite database initialization and helper functions.

Provides clean, parameterized SQL queries for certifications, vouchers,
simulated schedule slots, and simulated bookings. Designed so the storage layer
can be migrated to MySQL or PostgreSQL with minimal changes.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from certification_data import CERTIFICATIONS, SAMPLE_VOUCHERS, build_sample_slots
from config import DB_PATH


def _resolve_db_path(db_path: Path | str | None = None) -> Path:
    return Path(db_path) if db_path is not None else DB_PATH


@contextmanager
def get_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with Row factory and automatic commit/close."""
    path = _resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    """Create database tables (if missing) and seed demonstration records."""
    with get_connection(db_path) as conn:
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS certifications (
                exam_code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                provider TEXT NOT NULL,
                level TEXT NOT NULL,
                demo_fee REAL NOT NULL,
                currency TEXT NOT NULL,
                duration TEXT NOT NULL,
                question_format TEXT NOT NULL,
                passing_criteria TEXT NOT NULL,
                aliases TEXT NOT NULL
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS vouchers (
                voucher_code TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                discount_percent INTEGER NOT NULL,
                eligible_exam_codes TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                is_redeemed INTEGER NOT NULL DEFAULT 0,
                redeemed_by_booking_id TEXT
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS exam_slots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_code TEXT NOT NULL,
                slot_date TEXT NOT NULL,
                slot_time TEXT NOT NULL,
                mode TEXT NOT NULL,
                seats_available INTEGER NOT NULL,
                UNIQUE(exam_code, slot_date, slot_time, mode)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                booking_id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                exam_code TEXT NOT NULL,
                exam_name TEXT NOT NULL,
                slot_date TEXT NOT NULL,
                slot_time TEXT NOT NULL,
                mode TEXT NOT NULL,
                voucher_code TEXT,
                discount_percent INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                is_simulated INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        # Seed certifications
        for cert in CERTIFICATIONS:
            cur.execute(
                """
                INSERT OR IGNORE INTO certifications (
                    exam_code, name, provider, level, demo_fee, currency,
                    duration, question_format, passing_criteria, aliases
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cert["exam_code"],
                    cert["name"],
                    cert["provider"],
                    cert["level"],
                    cert["demo_fee"],
                    cert["currency"],
                    cert["duration"],
                    cert["question_format"],
                    cert["passing_criteria"],
                    cert["aliases"],
                ),
            )

        # Seed vouchers
        for voucher in SAMPLE_VOUCHERS:
            cur.execute(
                """
                INSERT OR IGNORE INTO vouchers (
                    voucher_code, description, discount_percent,
                    eligible_exam_codes, expiry_date, is_redeemed
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    voucher["voucher_code"],
                    voucher["description"],
                    voucher["discount_percent"],
                    json.dumps(voucher["eligible_exam_codes"]),
                    voucher["expiry_date"],
                    voucher["is_redeemed"],
                ),
            )

        # Seed simulated slots
        for slot in build_sample_slots():
            cur.execute(
                """
                INSERT OR IGNORE INTO exam_slots (
                    exam_code, slot_date, slot_time, mode, seats_available
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    slot["exam_code"],
                    slot["slot_date"],
                    slot["slot_time"],
                    slot["mode"],
                    slot["seats_available"],
                ),
            )


def find_certification(query: str, db_path: Path | str | None = None) -> dict | None:
    """Look up a certification by exam code, full name, or alias."""
    cleaned = query.strip().lower()
    if not cleaned:
        return None

    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM certifications").fetchall()

    # 1. Exact exam code match
    for row in rows:
        if row["exam_code"].lower() == cleaned:
            return dict(row)

    # 2. Exact name or exact alias match
    for row in rows:
        aliases = [a.strip().lower() for a in row["aliases"].split(",") if a.strip()]
        if row["name"].lower() == cleaned or cleaned in aliases:
            return dict(row)

    # 3. Partial substring match across name, aliases, and exam code
    for row in rows:
        haystack = f"{row['exam_code']} {row['name']} {row['aliases']}".lower()
        if cleaned in haystack:
            return dict(row)

    # 4. Token overlap match for natural-language phrasing (e.g. "AWS Solutions Architect")
    query_tokens = {tok for tok in cleaned.replace("-", " ").split() if len(tok) > 1}
    if not query_tokens:
        return None

    best_row = None
    best_score = 0
    for row in rows:
        haystack = f"{row['exam_code']} {row['name']} {row['aliases']}".lower().replace("-", " ")
        score = sum(1 for tok in query_tokens if tok in haystack)
        if score > best_score:
            best_score = score
            best_row = row

    if best_row is not None and best_score >= max(2, len(query_tokens) // 2 + 1):
        return dict(best_row)
    return None


def list_all_certifications(db_path: Path | str | None = None) -> list[dict]:
    """Return all certifications ordered by provider and exam code."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM certifications ORDER BY provider, exam_code"
        ).fetchall()
    return [dict(r) for r in rows]


def get_voucher(voucher_code: str, db_path: Path | str | None = None) -> dict | None:
    """Fetch a voucher record by code (case-insensitive)."""
    code = voucher_code.strip().upper()
    if not code:
        return None
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM vouchers WHERE UPPER(voucher_code) = ?", (code,)
        ).fetchone()
    if row is None:
        return None
    data = dict(row)
    data["eligible_exam_codes"] = json.loads(data["eligible_exam_codes"])
    return data


def list_available_vouchers(db_path: Path | str | None = None) -> list[dict]:
    """Return all demonstration vouchers currently stored in SQLite."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM vouchers ORDER BY voucher_code").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["eligible_exam_codes"] = json.loads(item["eligible_exam_codes"])
        result.append(item)
    return result


def get_slots(
    exam_code: str,
    slot_date: str,
    mode: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict]:
    """Return simulated slots for an exam code, date, and optional mode."""
    code = exam_code.strip().upper()
    with get_connection(db_path) as conn:
        if mode:
            rows = conn.execute(
                """
                SELECT * FROM exam_slots
                WHERE exam_code = ? AND slot_date = ? AND LOWER(mode) = LOWER(?)
                ORDER BY slot_time
                """,
                (code, slot_date.strip(), mode.strip()),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM exam_slots
                WHERE exam_code = ? AND slot_date = ?
                ORDER BY mode, slot_time
                """,
                (code, slot_date.strip()),
            ).fetchall()
    return [dict(r) for r in rows]


def find_specific_slot(
    exam_code: str,
    slot_date: str,
    slot_time: str,
    mode: str,
    db_path: Path | str | None = None,
) -> dict | None:
    """Find a single matching simulated exam slot."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM exam_slots
            WHERE exam_code = ? AND slot_date = ? AND LOWER(slot_time) = LOWER(?)
              AND LOWER(mode) = LOWER(?)
            """,
            (exam_code.strip().upper(), slot_date.strip(), slot_time.strip(), mode.strip()),
        ).fetchone()
    return dict(row) if row else None


def find_duplicate_booking(
    student_id: str,
    exam_code: str,
    slot_date: str,
    db_path: Path | str | None = None,
) -> dict | None:
    """Check whether a student already has an active simulated booking for an exam."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT * FROM bookings
            WHERE UPPER(student_id) = UPPER(?)
              AND UPPER(exam_code) = UPPER(?)
              AND status IN ('CONFIRMED_SIMULATED', 'RESCHEDULED_SIMULATED')
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (student_id.strip(), exam_code.strip()),
        ).fetchone()
    return dict(row) if row else None


def create_booking_record(
    student_id: str,
    exam_code: str,
    exam_name: str,
    slot_date: str,
    slot_time: str,
    mode: str,
    voucher_code: str | None = None,
    discount_percent: int = 0,
    db_path: Path | str | None = None,
) -> dict:
    """Persist a simulated booking, decrement slot seats, and mark voucher redeemed."""
    now = datetime.now(timezone.utc).isoformat()
    booking_id = f"DEMO-BK-{uuid.uuid4().hex[:6].upper()}"

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO bookings (
                booking_id, student_id, exam_code, exam_name,
                slot_date, slot_time, mode, voucher_code,
                discount_percent, status, is_simulated, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'CONFIRMED_SIMULATED', 1, ?, ?)
            """,
            (
                booking_id,
                student_id.strip(),
                exam_code.strip().upper(),
                exam_name,
                slot_date.strip(),
                slot_time.strip(),
                mode.strip(),
                voucher_code.strip().upper() if voucher_code else None,
                discount_percent,
                now,
                now,
            ),
        )

        # Decrement available seats for the simulated slot
        conn.execute(
            """
            UPDATE exam_slots
            SET seats_available = MAX(0, seats_available - 1)
            WHERE exam_code = ? AND slot_date = ? AND LOWER(slot_time) = LOWER(?)
              AND LOWER(mode) = LOWER(?)
            """,
            (exam_code.strip().upper(), slot_date.strip(), slot_time.strip(), mode.strip()),
        )

        # Mark voucher as redeemed if used
        if voucher_code:
            conn.execute(
                """
                UPDATE vouchers
                SET is_redeemed = 1, redeemed_by_booking_id = ?
                WHERE UPPER(voucher_code) = UPPER(?)
                """,
                (booking_id, voucher_code.strip()),
            )

        row = conn.execute(
            "SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)
        ).fetchone()
    return dict(row)


def get_booking(booking_id: str, db_path: Path | str | None = None) -> dict | None:
    """Retrieve a simulated booking record by booking_id."""
    bid = booking_id.strip().upper()
    if not bid:
        return None
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM bookings WHERE UPPER(booking_id) = ?", (bid,)
        ).fetchone()
    return dict(row) if row else None


def reschedule_booking_record(
    booking_id: str,
    new_date: str,
    new_time: str,
    new_mode: str | None = None,
    db_path: Path | str | None = None,
) -> dict | None:
    """Update a simulated booking's date/time/mode and adjust slot seat counts."""
    existing = get_booking(booking_id, db_path=db_path)
    if existing is None:
        return None

    target_mode = (new_mode or existing["mode"]).strip()
    now = datetime.now(timezone.utc).isoformat()

    with get_connection(db_path) as conn:
        # Release old seat
        conn.execute(
            """
            UPDATE exam_slots
            SET seats_available = seats_available + 1
            WHERE exam_code = ? AND slot_date = ? AND LOWER(slot_time) = LOWER(?)
              AND LOWER(mode) = LOWER(?)
            """,
            (
                existing["exam_code"],
                existing["slot_date"],
                existing["slot_time"],
                existing["mode"],
            ),
        )
        # Reserve new seat
        conn.execute(
            """
            UPDATE exam_slots
            SET seats_available = MAX(0, seats_available - 1)
            WHERE exam_code = ? AND slot_date = ? AND LOWER(slot_time) = LOWER(?)
              AND LOWER(mode) = LOWER(?)
            """,
            (existing["exam_code"], new_date.strip(), new_time.strip(), target_mode),
        )
        conn.execute(
            """
            UPDATE bookings
            SET slot_date = ?, slot_time = ?, mode = ?,
                status = 'RESCHEDULED_SIMULATED', updated_at = ?
            WHERE UPPER(booking_id) = UPPER(?)
            """,
            (new_date.strip(), new_time.strip(), target_mode, now, booking_id.strip()),
        )
        row = conn.execute(
            "SELECT * FROM bookings WHERE UPPER(booking_id) = UPPER(?)",
            (booking_id.strip(),),
        ).fetchone()
    return dict(row) if row else None


def cancel_booking_record(
    booking_id: str, db_path: Path | str | None = None
) -> dict | None:
    """Mark a simulated booking as cancelled and release the simulated slot seat."""
    existing = get_booking(booking_id, db_path=db_path)
    if existing is None:
        return None

    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE exam_slots
            SET seats_available = seats_available + 1
            WHERE exam_code = ? AND slot_date = ? AND LOWER(slot_time) = LOWER(?)
              AND LOWER(mode) = LOWER(?)
            """,
            (
                existing["exam_code"],
                existing["slot_date"],
                existing["slot_time"],
                existing["mode"],
            ),
        )
        conn.execute(
            """
            UPDATE bookings
            SET status = 'CANCELLED_SIMULATED', updated_at = ?
            WHERE UPPER(booking_id) = UPPER(?)
            """,
            (now, booking_id.strip()),
        )
        row = conn.execute(
            "SELECT * FROM bookings WHERE UPPER(booking_id) = UPPER(?)",
            (booking_id.strip(),),
        ).fetchone()
    return dict(row) if row else None
