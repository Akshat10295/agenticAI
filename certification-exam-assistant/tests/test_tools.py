"""Unit tests for all six tools in tools.py using an isolated temporary SQLite database."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

import database as db
import tools


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    """Create and initialize a fresh SQLite DB for each test."""
    db_file = tmp_path / "test_cert_assistant.db"
    db.init_db(db_file)
    return db_file


# ---------------------------------------------------------------------------
# Tool 1: Certification Exam Code Lookup
# ---------------------------------------------------------------------------

def test_lookup_valid_certification_names(temp_db: Path) -> None:
    res1 = tools.lookup_certification_code("AWS Solutions Architect Associate", db_path=temp_db)
    assert res1["ok"] is True
    assert res1["exam_code"] == "SAA-C03"
    assert res1["provider"] == "AWS"
    assert res1["certification_level"] == "Associate"

    res2 = tools.lookup_certification_code("AWS Cloud Practitioner", db_path=temp_db)
    assert res2["ok"] is True
    assert res2["exam_code"] == "CLF-C02"

    res3 = tools.lookup_certification_code("Azure Administrator Associate", db_path=temp_db)
    assert res3["ok"] is True
    assert res3["exam_code"] == "AZ-104"
    assert res3["provider"] == "Microsoft Azure"


def test_lookup_invalid_and_empty_certification_name(temp_db: Path) -> None:
    res_invalid = tools.lookup_certification_code("Quantum Rocket Engineering", db_path=temp_db)
    assert res_invalid["ok"] is False
    assert "available_certifications" in res_invalid

    res_empty = tools.lookup_certification_code("   ", db_path=temp_db)
    assert res_empty["ok"] is False


# ---------------------------------------------------------------------------
# Tool 2: Exam Details and Fee Lookup
# ---------------------------------------------------------------------------

def test_exam_details_valid_and_invalid_codes(temp_db: Path) -> None:
    res = tools.get_exam_details_and_fee("SAA-C03", db_path=temp_db)
    assert res["ok"] is True
    assert res["exam_code"] == "SAA-C03"
    assert res["duration"] == "130 minutes"
    assert res["currency"] == "USD"
    assert "demonstration" in res["fee_label"].lower()

    res_invalid = tools.get_exam_details_and_fee("INVALID-999", db_path=temp_db)
    assert res_invalid["ok"] is False

    res_empty = tools.get_exam_details_and_fee("", db_path=temp_db)
    assert res_empty["ok"] is False


# ---------------------------------------------------------------------------
# Tool 3: Examination Voucher Assistance
# ---------------------------------------------------------------------------

def test_voucher_list_and_valid_voucher(temp_db: Path) -> None:
    listing = tools.assist_with_voucher(today_date=date(2026, 12, 18), db_path=temp_db)
    assert listing["ok"] is True
    assert listing["action"] == "LIST_DEMO_VOUCHERS"
    assert len(listing["sample_vouchers"]) >= 3

    valid = tools.assist_with_voucher(
        voucher_code="AWS50-DEMO",
        exam_code="SAA-C03",
        today_date=date(2026, 12, 18),
        db_path=temp_db,
    )
    assert valid["ok"] is True
    assert valid["is_valid"] is True
    assert valid["discount_percent"] == 50


def test_voucher_expired_redeemed_ineligible_and_unknown(temp_db: Path) -> None:
    expired = tools.assist_with_voucher(
        voucher_code="EXPIRED-DEMO",
        exam_code="SAA-C03",
        today_date=date(2026, 12, 18),
        db_path=temp_db,
    )
    assert expired["ok"] is False
    assert expired["status"] == "EXPIRED"

    redeemed = tools.assist_with_voucher(
        voucher_code="USED-DEMO",
        exam_code="SAA-C03",
        today_date=date(2026, 12, 18),
        db_path=temp_db,
    )
    assert redeemed["ok"] is False
    assert redeemed["status"] == "ALREADY_REDEEMED"

    ineligible = tools.assist_with_voucher(
        voucher_code="AWS50-DEMO",
        exam_code="AZ-104",
        today_date=date(2026, 12, 18),
        db_path=temp_db,
    )
    assert ineligible["ok"] is False
    assert ineligible["status"] == "INELIGIBLE_FOR_EXAM"

    unknown = tools.assist_with_voucher(
        voucher_code="FAKE-999",
        exam_code="SAA-C03",
        today_date=date(2026, 12, 18),
        db_path=temp_db,
    )
    assert unknown["ok"] is False
    assert unknown["status"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# Tool 4: Exam Schedule Availability
# ---------------------------------------------------------------------------

def test_schedule_available_and_unavailable_slots(temp_db: Path) -> None:
    avail = tools.check_exam_schedule_availability(
        exam_code="SAA-C03",
        preferred_date="22 December 2026",
        examination_mode="Online",
        db_path=temp_db,
    )
    assert avail["ok"] is True
    assert avail["preferred_date"] == "2026-12-22"
    times = [s["slot_time"] for s in avail["available_slots"]]
    assert "10:00 AM" in times
    # 09:00 AM is intentionally seeded with 0 seats
    assert "09:00 AM" not in times

    unavail_date = tools.check_exam_schedule_availability(
        exam_code="SAA-C03",
        preferred_date="2030-01-15",
        examination_mode="Online",
        db_path=temp_db,
    )
    assert unavail_date["ok"] is False

    bad_mode = tools.check_exam_schedule_availability(
        exam_code="SAA-C03",
        preferred_date="2026-12-22",
        examination_mode="Carrier Pigeon",
        db_path=temp_db,
    )
    assert bad_mode["ok"] is False


# ---------------------------------------------------------------------------
# Tool 5: Book Certification Examination & Confirmation Workflow
# ---------------------------------------------------------------------------

def test_booking_confirmation_and_creation(temp_db: Path) -> None:
    # Step 1: Without confirmation -> summary only, no booking persisted
    preview = tools.book_certification_exam(
        student_id="STU-2026",
        exam_code="SAA-C03",
        preferred_date="2026-12-22",
        preferred_time="10 AM",
        examination_mode="Online",
        voucher_code="AWS50-DEMO",
        confirmed=False,
        db_path=temp_db,
    )
    assert preview["ok"] is True
    assert preview["status"] == "CONFIRMATION_REQUIRED"
    assert preview["booking_summary"]["discount_percent"] == 50

    # Step 2: Confirmed -> creates simulated booking & redeems voucher
    created = tools.book_certification_exam(
        student_id="STU-2026",
        exam_code="SAA-C03",
        preferred_date="2026-12-22",
        preferred_time="10 AM",
        examination_mode="Online",
        voucher_code="AWS50-DEMO",
        confirmed=True,
        db_path=temp_db,
    )
    assert created["ok"] is True
    assert created["status"] == "SIMULATED_BOOKING_CREATED"
    assert created["demo_booking_id"].startswith("DEMO-BK-")

    # Step 3: Duplicate booking for same student + exam is blocked
    duplicate = tools.book_certification_exam(
        student_id="STU-2026",
        exam_code="SAA-C03",
        preferred_date="2026-12-23",
        preferred_time="02:00 PM",
        examination_mode="Online",
        confirmed=True,
        db_path=temp_db,
    )
    assert duplicate["ok"] is False
    assert "duplicate" in duplicate["error"].lower()


def test_booking_invalid_inputs_and_full_slot(temp_db: Path) -> None:
    # Full slot (09:00 AM Online has 0 seats)
    full_slot = tools.book_certification_exam(
        student_id="STU-500",
        exam_code="SAA-C03",
        preferred_date="2026-12-22",
        preferred_time="09:00 AM",
        examination_mode="Online",
        confirmed=True,
        db_path=temp_db,
    )
    assert full_slot["ok"] is False

    # Missing/short student ID
    bad_student = tools.book_certification_exam(
        student_id="",
        exam_code="SAA-C03",
        preferred_date="2026-12-22",
        preferred_time="10:00 AM",
        confirmed=True,
        db_path=temp_db,
    )
    assert bad_student["ok"] is False


# ---------------------------------------------------------------------------
# Tool 6: Reschedule or Cancel Examination
# ---------------------------------------------------------------------------

def test_reschedule_and_cancel_booking(temp_db: Path) -> None:
    created = tools.book_certification_exam(
        student_id="STU-777",
        exam_code="AZ-104",
        preferred_date="2026-12-22",
        preferred_time="10:00 AM",
        examination_mode="Online",
        confirmed=True,
        db_path=temp_db,
    )
    booking_id = created["demo_booking_id"]

    # Reschedule requires confirmation first
    resched_preview = tools.manage_exam_booking(
        booking_id=booking_id,
        action="reschedule",
        new_date="2026-12-23",
        new_time="02:00 PM",
        confirmed=False,
        db_path=temp_db,
    )
    assert resched_preview["ok"] is True
    assert resched_preview["status"] == "CONFIRMATION_REQUIRED"

    # Confirmed reschedule succeeds
    resched_done = tools.manage_exam_booking(
        booking_id=booking_id,
        action="reschedule",
        new_date="2026-12-23",
        new_time="02:00 PM",
        confirmed=True,
        db_path=temp_db,
    )
    assert resched_done["ok"] is True
    assert resched_done["status"] == "SIMULATED_BOOKING_RESCHEDULED"

    # Confirmed cancel succeeds
    cancel_done = tools.manage_exam_booking(
        booking_id=booking_id,
        action="cancel",
        confirmed=True,
        db_path=temp_db,
    )
    assert cancel_done["ok"] is True
    assert cancel_done["status"] == "SIMULATED_BOOKING_CANCELLED"

    # Subsequent modification on cancelled booking fails
    after_cancel = tools.manage_exam_booking(
        booking_id=booking_id,
        action="reschedule",
        new_date="2026-12-24",
        new_time="10:00 AM",
        confirmed=True,
        db_path=temp_db,
    )
    assert after_cancel["ok"] is False

    # Non-existent booking ID fails
    missing = tools.manage_exam_booking(
        booking_id="DEMO-BK-NONE",
        action="cancel",
        confirmed=True,
        db_path=temp_db,
    )
    assert missing["ok"] is False
