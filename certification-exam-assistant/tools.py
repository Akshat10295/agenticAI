"""Six reusable certification assistant tools and LangChain tool wrappers.

Every tool validates inputs, uses parameterized SQLite queries via database.py,
and clearly separates demonstration records from live provider operations.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field

import database as db
from config import DEMO_NOTICE

# ---------------------------------------------------------------------------
# Input normalization helpers
# ---------------------------------------------------------------------------

def _normalize_date(raw_date: str) -> str | None:
    """Parse common date formats and return ISO YYYY-MM-DD, or None if invalid."""
    text = (raw_date or "").strip()
    if not text:
        return None
    formats = (
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d %B %Y",
        "%d %b %Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%b %d %Y",
    )
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _normalize_mode(raw_mode: str | None) -> str | None:
    """Normalize examination mode to 'Online' or 'Test Centre'."""
    if raw_mode is None or not raw_mode.strip():
        return None
    cleaned = raw_mode.strip().lower()
    if cleaned in {"online", "remote", "proctored online", "home"}:
        return "Online"
    if cleaned in {"test centre", "test center", "centre", "center", "offline", "in-person"}:
        return "Test Centre"
    return None


def _normalize_time(raw_time: str) -> str | None:
    """Normalize common time strings (e.g. '10 AM', '14:00', '2:00 pm') to 'HH:MM AM/PM'."""
    text = (raw_time or "").strip().upper()
    if not text:
        return None
    # Handle 24-hour '14:00'
    match_24 = re.fullmatch(r"(\d{1,2}):(\d{2})", text)
    if match_24:
        hour, minute = int(match_24.group(1)), int(match_24.group(2))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return datetime.strptime(f"{hour:02d}:{minute:02d}", "%H:%M").strftime("%I:%M %p")
        return None
    # Handle '10 AM' or '10:00 AM' or '2PM'
    match_12 = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)", text)
    if match_12:
        hour = int(match_12.group(1))
        minute = int(match_12.group(2) or 0)
        period = match_12.group(3)
        if 1 <= hour <= 12 and 0 <= minute <= 59:
            return f"{hour:02d}:{minute:02d} {period}"
    return None


# ---------------------------------------------------------------------------
# Tool 1: Certification Exam Code Lookup
# ---------------------------------------------------------------------------

def lookup_certification_code(
    certification_name: str,
    db_path: Path | str | None = None,
) -> dict:
    """Look up a certification's provider, exam code, and level from its name."""
    db.init_db(db_path)
    query = (certification_name or "").strip()
    if not query:
        return {
            "ok": False,
            "error": "Please provide a certification name or keyword to look up.",
        }

    cert = db.find_certification(query, db_path=db_path)
    if cert is None:
        available = [
            f"{c['name']} ({c['exam_code']})"
            for c in db.list_all_certifications(db_path=db_path)
        ]
        return {
            "ok": False,
            "error": f"No matching certification found for '{query}' in the demonstration database.",
            "available_certifications": available,
        }

    return {
        "ok": True,
        "exam_name": cert["name"],
        "provider": cert["provider"],
        "exam_code": cert["exam_code"],
        "certification_level": cert["level"],
        "data_type": "DEMONSTRATION_DATA",
    }


# ---------------------------------------------------------------------------
# Tool 2: Exam Details and Fee Lookup
# ---------------------------------------------------------------------------

def get_exam_details_and_fee(
    certification_or_code: str,
    db_path: Path | str | None = None,
) -> dict:
    """Retrieve exam details, format, passing reference, and demonstration fee."""
    db.init_db(db_path)
    query = (certification_or_code or "").strip()
    if not query:
        return {
            "ok": False,
            "error": "Please provide a certification name or exam code (for example, SAA-C03).",
        }

    cert = db.find_certification(query, db_path=db_path)
    if cert is None:
        return {
            "ok": False,
            "error": f"Exam '{query}' was not found in the demonstration database.",
        }

    return {
        "ok": True,
        "exam_name": cert["name"],
        "exam_code": cert["exam_code"],
        "provider": cert["provider"],
        "certification_level": cert["level"],
        "demonstration_fee": cert["demo_fee"],
        "currency": cert["currency"],
        "fee_label": "Demonstration Sample Fee (NOT a guaranteed current official price)",
        "duration": cert["duration"],
        "question_format": cert["question_format"],
        "passing_criteria": cert["passing_criteria"],
        "notice": DEMO_NOTICE,
    }


# ---------------------------------------------------------------------------
# Tool 3: Examination Voucher Assistance
# ---------------------------------------------------------------------------

def assist_with_voucher(
    voucher_code: str | None = None,
    exam_code: str | None = None,
    today_date: date | None = None,
    db_path: Path | str | None = None,
) -> dict:
    """Check sample voucher availability, validity, expiry, eligibility, and redemption steps."""
    db.init_db(db_path)
    ref_today = today_date or date.today()
    redemption_instructions = [
        "1. Verify your voucher code is valid, unexpired, and eligible for your target exam code.",
        "2. Confirm whether the voucher has already been redeemed.",
        "3. During booking, provide the voucher code before final confirmation to apply the demo discount.",
        "4. For real exams, always redeem authorized vouchers directly on the official provider checkout portal.",
    ]

    code = (voucher_code or "").strip().upper()
    if not code:
        # Return available sample demonstration vouchers
        vouchers = db.list_available_vouchers(db_path=db_path)
        active_demo = [
            {
                "voucher_code": v["voucher_code"],
                "description": v["description"],
                "discount_percent": v["discount_percent"],
                "eligible_exam_codes": v["eligible_exam_codes"],
                "expiry_date": v["expiry_date"],
            }
            for v in vouchers
            if not v["is_redeemed"] and date.fromisoformat(v["expiry_date"]) >= ref_today
        ]
        return {
            "ok": True,
            "action": "LIST_DEMO_VOUCHERS",
            "message": (
                "Here are the active demonstration voucher codes stored for testing. "
                "Provide a voucher code to validate it against a specific exam."
            ),
            "sample_vouchers": active_demo,
            "redemption_instructions": redemption_instructions,
            "notice": "Demonstration vouchers only. Never treat sample codes as real-world provider discounts.",
        }

    voucher = db.get_voucher(code, db_path=db_path)
    if voucher is None:
        return {
            "ok": False,
            "is_valid": False,
            "voucher_code": code,
            "status": "NOT_FOUND",
            "error": (
                f"Voucher '{code}' was not found in the authorized demonstration voucher records. "
                "Unverified vouchers cannot be treated as valid."
            ),
            "redemption_instructions": redemption_instructions,
        }

    # Check redemption status
    if voucher["is_redeemed"]:
        return {
            "ok": False,
            "is_valid": False,
            "voucher_code": voucher["voucher_code"],
            "status": "ALREADY_REDEEMED",
            "error": f"Voucher '{voucher['voucher_code']}' has already been redeemed.",
            "redeemed_by_booking_id": voucher.get("redeemed_by_booking_id"),
            "redemption_instructions": redemption_instructions,
        }

    # Check expiry date
    expiry = date.fromisoformat(voucher["expiry_date"])
    if expiry < ref_today:
        return {
            "ok": False,
            "is_valid": False,
            "voucher_code": voucher["voucher_code"],
            "status": "EXPIRED",
            "expiry_date": voucher["expiry_date"],
            "error": f"Voucher '{voucher['voucher_code']}' expired on {voucher['expiry_date']}.",
            "redemption_instructions": redemption_instructions,
        }

    # Check exam-code eligibility if an exam code (or certification name) was supplied
    target_exam_code = None
    if exam_code and exam_code.strip():
        cert = db.find_certification(exam_code.strip(), db_path=db_path)
        target_exam_code = cert["exam_code"] if cert else exam_code.strip().upper()
        if target_exam_code not in voucher["eligible_exam_codes"]:
            return {
                "ok": False,
                "is_valid": False,
                "voucher_code": voucher["voucher_code"],
                "status": "INELIGIBLE_FOR_EXAM",
                "target_exam_code": target_exam_code,
                "eligible_exam_codes": voucher["eligible_exam_codes"],
                "error": (
                    f"Voucher '{voucher['voucher_code']}' is not eligible for exam '{target_exam_code}'. "
                    f"Eligible exams: {', '.join(voucher['eligible_exam_codes'])}."
                ),
                "redemption_instructions": redemption_instructions,
            }

    return {
        "ok": True,
        "is_valid": True,
        "status": "VALID_DEMO_VOUCHER",
        "voucher_code": voucher["voucher_code"],
        "description": voucher["description"],
        "discount_percent": voucher["discount_percent"],
        "eligible_exam_codes": voucher["eligible_exam_codes"],
        "expiry_date": voucher["expiry_date"],
        "checked_exam_code": target_exam_code,
        "redemption_instructions": redemption_instructions,
        "notice": "Validated against demonstration voucher records only.",
    }


# ---------------------------------------------------------------------------
# Tool 4: Exam Schedule Availability
# ---------------------------------------------------------------------------

def check_exam_schedule_availability(
    exam_code: str,
    preferred_date: str,
    examination_mode: str | None = None,
    db_path: Path | str | None = None,
) -> dict:
    """Return simulated available exam slots for a given exam code, date, and mode."""
    db.init_db(db_path)
    cert = db.find_certification(exam_code or "", db_path=db_path)
    if cert is None:
        return {
            "ok": False,
            "error": f"Invalid or unknown exam code '{exam_code}'. Look up a valid exam code first.",
        }

    iso_date = _normalize_date(preferred_date)
    if iso_date is None:
        return {
            "ok": False,
            "error": (
                f"Could not parse preferred date '{preferred_date}'. "
                "Please use YYYY-MM-DD (for example, 2026-12-22) or '22 December 2026'."
            ),
        }

    normalized_mode = None
    if examination_mode and examination_mode.strip():
        normalized_mode = _normalize_mode(examination_mode)
        if normalized_mode is None:
            return {
                "ok": False,
                "error": (
                    f"Invalid examination mode '{examination_mode}'. "
                    "Please choose 'Online' or 'Test Centre'."
                ),
            }

    slots = db.get_slots(
        exam_code=cert["exam_code"],
        slot_date=iso_date,
        mode=normalized_mode,
        db_path=db_path,
    )

    available_slots = [
        {
            "slot_time": s["slot_time"],
            "mode": s["mode"],
            "seats_available": s["seats_available"],
        }
        for s in slots
        if s["seats_available"] > 0
    ]
    full_slots = [
        {"slot_time": s["slot_time"], "mode": s["mode"], "seats_available": 0}
        for s in slots
        if s["seats_available"] <= 0
    ]

    if not available_slots:
        return {
            "ok": False,
            "exam_code": cert["exam_code"],
            "exam_name": cert["name"],
            "preferred_date": iso_date,
            "mode": normalized_mode or "All",
            "available_slots": [],
            "full_slots": full_slots,
            "error": (
                f"No simulated slots are available for {cert['exam_code']} on {iso_date}"
                + (f" ({normalized_mode})" if normalized_mode else "")
                + ". Try another date such as 2026-12-22, 2026-12-23, or 2026-12-24."
            ),
            "notice": "Simulated demonstration schedule only — not live provider availability.",
        }

    return {
        "ok": True,
        "exam_code": cert["exam_code"],
        "exam_name": cert["name"],
        "preferred_date": iso_date,
        "mode": normalized_mode or "All",
        "available_slots": available_slots,
        "unavailable_full_slots": full_slots,
        "notice": "Simulated demonstration schedule only — not live provider availability.",
    }


# ---------------------------------------------------------------------------
# Tool 5: Book Certification Examination (Human-in-the-Loop Confirmation)
# ---------------------------------------------------------------------------

def book_certification_exam(
    student_id: str,
    exam_code: str,
    preferred_date: str,
    preferred_time: str,
    examination_mode: str = "Online",
    voucher_code: str | None = None,
    confirmed: bool = False,
    db_path: Path | str | None = None,
) -> dict:
    """Validate all booking prerequisites and create a simulated booking after confirmation."""
    db.init_db(db_path)

    # 1. Validate student ID
    sid = (student_id or "").strip()
    if not sid or len(sid) < 3:
        return {
            "ok": False,
            "error": "A valid Student ID (at least 3 characters, e.g., STU-101) is required.",
        }

    # 2. Identify certification
    cert = db.find_certification(exam_code or "", db_path=db_path)
    if cert is None:
        return {
            "ok": False,
            "error": f"Unknown exam code '{exam_code}'. Please verify the exam code first.",
        }

    # 3. Validate date, time, and mode
    iso_date = _normalize_date(preferred_date)
    if iso_date is None:
        return {
            "ok": False,
            "error": f"Invalid preferred date '{preferred_date}'. Use YYYY-MM-DD (e.g., 2026-12-22).",
        }

    norm_time = _normalize_time(preferred_time)
    if norm_time is None:
        return {
            "ok": False,
            "error": f"Invalid preferred time '{preferred_time}'. Example: '10:00 AM' or '02:00 PM'.",
        }

    norm_mode = _normalize_mode(examination_mode)
    if norm_mode is None:
        return {
            "ok": False,
            "error": f"Invalid examination mode '{examination_mode}'. Choose 'Online' or 'Test Centre'.",
        }

    # 4. Prevent duplicate active booking for the same student and exam
    existing = db.find_duplicate_booking(sid, cert["exam_code"], iso_date, db_path=db_path)
    if existing is not None:
        return {
            "ok": False,
            "error": (
                f"Duplicate booking prevented: Student '{sid}' already has an active simulated "
                f"booking ({existing['booking_id']}) for {cert['exam_code']} on {existing['slot_date']} "
                f"at {existing['slot_time']}. Use Reschedule/Cancel if you want to modify it."
            ),
            "existing_booking_id": existing["booking_id"],
        }

    # 5. Validate voucher if provided
    discount_percent = 0
    applied_voucher: str | None = None
    if voucher_code and voucher_code.strip():
        voucher_check = assist_with_voucher(
            voucher_code=voucher_code.strip(),
            exam_code=cert["exam_code"],
            db_path=db_path,
        )
        if not voucher_check.get("ok"):
            return {
                "ok": False,
                "error": f"Voucher check failed: {voucher_check.get('error')}",
                "voucher_details": voucher_check,
            }
        discount_percent = int(voucher_check["discount_percent"])
        applied_voucher = voucher_check["voucher_code"]

    # 6. Recheck slot availability
    slot = db.find_specific_slot(
        exam_code=cert["exam_code"],
        slot_date=iso_date,
        slot_time=norm_time,
        mode=norm_mode,
        db_path=db_path,
    )
    if slot is None or slot["seats_available"] <= 0:
        avail = check_exam_schedule_availability(
            cert["exam_code"], iso_date, norm_mode, db_path=db_path
        )
        return {
            "ok": False,
            "error": (
                f"The selected simulated slot ({iso_date} at {norm_time}, {norm_mode}) "
                f"for {cert['exam_code']} is not available."
            ),
            "available_alternatives": avail.get("available_slots", []),
        }

    # Calculate demonstration fee summary
    demo_fee = float(cert["demo_fee"])
    discounted_demo_fee = round(demo_fee * (1 - discount_percent / 100.0), 2)

    booking_summary = {
        "student_id": sid,
        "exam_name": cert["name"],
        "exam_code": cert["exam_code"],
        "provider": cert["provider"],
        "slot_date": iso_date,
        "slot_time": norm_time,
        "examination_mode": norm_mode,
        "voucher_code": applied_voucher or "None",
        "discount_percent": discount_percent,
        "demonstration_base_fee": f"{demo_fee:.2f} {cert['currency']} (Demo Only)",
        "demonstration_estimated_fee": f"{discounted_demo_fee:.2f} {cert['currency']} (Demo Only)",
        "booking_type": "SIMULATED_DEMONSTRATION_BOOKING",
    }

    # 7. Require explicit student confirmation before persisting
    if not confirmed:
        return {
            "ok": True,
            "status": "CONFIRMATION_REQUIRED",
            "message": (
                "Booking summary prepared. Please ask the student to explicitly confirm "
                "before submitting this simulated booking request."
            ),
            "booking_summary": booking_summary,
            "notice": "This is a simulated academic booking workflow, not a real provider booking.",
        }

    # 8. Create simulated booking and generate demo booking ID
    record = db.create_booking_record(
        student_id=sid,
        exam_code=cert["exam_code"],
        exam_name=cert["name"],
        slot_date=iso_date,
        slot_time=norm_time,
        mode=norm_mode,
        voucher_code=applied_voucher,
        discount_percent=discount_percent,
        db_path=db_path,
    )

    return {
        "ok": True,
        "status": "SIMULATED_BOOKING_CREATED",
        "demo_booking_id": record["booking_id"],
        "message": (
            f"Simulated demonstration booking request created successfully. "
            f"Demo Booking ID: {record['booking_id']}."
        ),
        "booking_summary": booking_summary,
        "disclaimer": (
            "IMPORTANT: This is a simulated demonstration booking stored locally in SQLite. "
            "No real exam reservation has been made with the certification provider."
        ),
    }


# ---------------------------------------------------------------------------
# Tool 6: Reschedule or Cancel Examination
# ---------------------------------------------------------------------------

def manage_exam_booking(
    booking_id: str,
    action: Literal["reschedule", "cancel"],
    new_date: str | None = None,
    new_time: str | None = None,
    new_mode: str | None = None,
    confirmed: bool = False,
    db_path: Path | str | None = None,
) -> dict:
    """Process a simulated reschedule or cancellation request after explicit confirmation."""
    db.init_db(db_path)

    bid = (booking_id or "").strip().upper()
    if not bid:
        return {"ok": False, "error": "Please provide an existing Demo Booking ID."}

    existing = db.get_booking(bid, db_path=db_path)
    if existing is None:
        return {
            "ok": False,
            "error": f"No simulated booking found with ID '{bid}'.",
        }

    if existing["status"] == "CANCELLED_SIMULATED":
        return {
            "ok": False,
            "error": f"Simulated booking '{bid}' is already cancelled and cannot be modified.",
        }

    norm_action = (action or "").strip().lower()
    if norm_action not in {"reschedule", "cancel"}:
        return {
            "ok": False,
            "error": f"Unsupported action '{action}'. Choose 'reschedule' or 'cancel'.",
        }

    if norm_action == "cancel":
        summary = {
            "demo_booking_id": existing["booking_id"],
            "student_id": existing["student_id"],
            "exam_code": existing["exam_code"],
            "exam_name": existing["exam_name"],
            "current_slot": f"{existing['slot_date']} at {existing['slot_time']} ({existing['mode']})",
            "requested_action": "CANCEL_SIMULATED_BOOKING",
        }
        if not confirmed:
            return {
                "ok": True,
                "status": "CONFIRMATION_REQUIRED",
                "message": "Please ask the student to explicitly confirm cancellation of this simulated booking.",
                "summary": summary,
            }
        updated = db.cancel_booking_record(bid, db_path=db_path)
        return {
            "ok": True,
            "status": "SIMULATED_BOOKING_CANCELLED",
            "demo_booking_id": updated["booking_id"],
            "message": f"Simulated booking '{updated['booking_id']}' has been marked as cancelled.",
            "disclaimer": "Simulated cancellation only — not a real provider-confirmed change.",
        }

    # Reschedule path
    if not new_date or not new_time:
        return {
            "ok": False,
            "error": "Both 'new_date' and 'new_time' are required to reschedule a booking.",
        }

    iso_new_date = _normalize_date(new_date)
    if iso_new_date is None:
        return {
            "ok": False,
            "error": f"Invalid new date '{new_date}'. Use YYYY-MM-DD (e.g., 2026-12-23).",
        }

    norm_new_time = _normalize_time(new_time)
    if norm_new_time is None:
        return {
            "ok": False,
            "error": f"Invalid new time '{new_time}'. Example: '02:00 PM'.",
        }

    target_mode = existing["mode"]
    if new_mode and new_mode.strip():
        parsed_mode = _normalize_mode(new_mode)
        if parsed_mode is None:
            return {
                "ok": False,
                "error": f"Invalid mode '{new_mode}'. Choose 'Online' or 'Test Centre'.",
            }
        target_mode = parsed_mode

    if (
        iso_new_date == existing["slot_date"]
        and norm_new_time.lower() == existing["slot_time"].lower()
        and target_mode.lower() == existing["mode"].lower()
    ):
        return {
            "ok": False,
            "error": "The requested new slot is identical to the current booking slot.",
        }

    slot = db.find_specific_slot(
        exam_code=existing["exam_code"],
        slot_date=iso_new_date,
        slot_time=norm_new_time,
        mode=target_mode,
        db_path=db_path,
    )
    if slot is None or slot["seats_available"] <= 0:
        avail = check_exam_schedule_availability(
            existing["exam_code"], iso_new_date, target_mode, db_path=db_path
        )
        return {
            "ok": False,
            "error": (
                f"Target simulated slot ({iso_new_date} at {norm_new_time}, {target_mode}) "
                f"is unavailable for {existing['exam_code']}."
            ),
            "available_alternatives": avail.get("available_slots", []),
        }

    summary = {
        "demo_booking_id": existing["booking_id"],
        "student_id": existing["student_id"],
        "exam_code": existing["exam_code"],
        "previous_slot": f"{existing['slot_date']} at {existing['slot_time']} ({existing['mode']})",
        "new_slot": f"{iso_new_date} at {norm_new_time} ({target_mode})",
        "requested_action": "RESCHEDULE_SIMULATED_BOOKING",
    }
    if not confirmed:
        return {
            "ok": True,
            "status": "CONFIRMATION_REQUIRED",
            "message": "Please ask the student to explicitly confirm rescheduling this simulated booking.",
            "summary": summary,
        }

    updated = db.reschedule_booking_record(
        booking_id=bid,
        new_date=iso_new_date,
        new_time=norm_new_time,
        new_mode=target_mode,
        db_path=db_path,
    )
    return {
        "ok": True,
        "status": "SIMULATED_BOOKING_RESCHEDULED",
        "demo_booking_id": updated["booking_id"],
        "new_slot": f"{updated['slot_date']} at {updated['slot_time']} ({updated['mode']})",
        "message": (
            f"Simulated booking '{updated['booking_id']}' rescheduled to "
            f"{updated['slot_date']} at {updated['slot_time']} ({updated['mode']})."
        ),
        "disclaimer": "Simulated reschedule request only — not a real provider-confirmed change.",
    }


# ---------------------------------------------------------------------------
# LangChain Tool Wrappers
# ---------------------------------------------------------------------------

class _CertLookupInput(BaseModel):
    certification_name: str = Field(
        description="Name or keyword of the certification (e.g., 'AWS Solutions Architect Associate')."
    )


class _ExamDetailsInput(BaseModel):
    certification_or_code: str = Field(
        description="Certification name or exam code (e.g., 'SAA-C03' or 'Azure Administrator Associate')."
    )


class _VoucherInput(BaseModel):
    voucher_code: Optional[str] = Field(
        default=None,
        description="Voucher code to validate (leave empty to list available sample demonstration vouchers).",
    )
    exam_code: Optional[str] = Field(
        default=None,
        description="Optional exam code to check voucher eligibility against (e.g., 'SAA-C03').",
    )


class _ScheduleInput(BaseModel):
    exam_code: str = Field(description="Exam code (e.g., 'SAA-C03', 'CLF-C02', 'AZ-104').")
    preferred_date: str = Field(description="Preferred date (YYYY-MM-DD or e.g. '22 December 2026').")
    examination_mode: Optional[str] = Field(
        default=None,
        description="Optional examination mode: 'Online' or 'Test Centre'.",
    )


class _BookExamInput(BaseModel):
    student_id: str = Field(description="Student identifier (e.g., 'STU-101').")
    exam_code: str = Field(description="Exam code (e.g., 'SAA-C03').")
    preferred_date: str = Field(description="Preferred exam date (e.g., '2026-12-22').")
    preferred_time: str = Field(description="Preferred slot time (e.g., '10:00 AM').")
    examination_mode: str = Field(default="Online", description="'Online' or 'Test Centre'.")
    voucher_code: Optional[str] = Field(default=None, description="Optional voucher code.")
    confirmed: bool = Field(
        default=False,
        description="Set true ONLY after the student has explicitly confirmed the booking summary.",
    )


class _ManageBookingInput(BaseModel):
    booking_id: str = Field(description="Existing Demo Booking ID (e.g., 'DEMO-BK-1A2B3C').")
    action: Literal["reschedule", "cancel"] = Field(description="'reschedule' or 'cancel'.")
    new_date: Optional[str] = Field(default=None, description="New date if rescheduling.")
    new_time: Optional[str] = Field(default=None, description="New time if rescheduling.")
    new_mode: Optional[str] = Field(default=None, description="Optional new mode ('Online' or 'Test Centre').")
    confirmed: bool = Field(
        default=False,
        description="Set true ONLY after the student explicitly confirms the reschedule or cancellation.",
    )


def get_langchain_tools() -> list:
    """Build and return the list of six LangChain StructuredTool instances."""
    from langchain_core.tools import StructuredTool

    return [
        StructuredTool.from_function(
            func=lambda certification_name: json.dumps(
                lookup_certification_code(certification_name), indent=2
            ),
            name="lookup_certification_code",
            description=(
                "Tool 1: Look up a certification's official provider, exam code, and level "
                "from a certification name or keyword."
            ),
            args_schema=_CertLookupInput,
        ),
        StructuredTool.from_function(
            func=lambda certification_or_code: json.dumps(
                get_exam_details_and_fee(certification_or_code), indent=2
            ),
            name="get_exam_details_and_fee",
            description=(
                "Tool 2: Retrieve exam name, exam code, duration, question format, passing criteria, "
                "and demonstration sample fee for a certification."
            ),
            args_schema=_ExamDetailsInput,
        ),
        StructuredTool.from_function(
            func=lambda voucher_code=None, exam_code=None: json.dumps(
                assist_with_voucher(voucher_code=voucher_code, exam_code=exam_code), indent=2
            ),
            name="assist_with_voucher",
            description=(
                "Tool 3: Check available demonstration vouchers or validate a voucher code "
                "(checks existence, expiry date, exam-code eligibility, redemption status, and gives instructions)."
            ),
            args_schema=_VoucherInput,
        ),
        StructuredTool.from_function(
            func=lambda exam_code, preferred_date, examination_mode=None: json.dumps(
                check_exam_schedule_availability(exam_code, preferred_date, examination_mode),
                indent=2,
            ),
            name="check_exam_schedule_availability",
            description=(
                "Tool 4: Check simulated exam schedule slots for an exam code, preferred date, "
                "and examination mode ('Online' or 'Test Centre')."
            ),
            args_schema=_ScheduleInput,
        ),
        StructuredTool.from_function(
            func=lambda student_id, exam_code, preferred_date, preferred_time, examination_mode="Online", voucher_code=None, confirmed=False: json.dumps(
                book_certification_exam(
                    student_id=student_id,
                    exam_code=exam_code,
                    preferred_date=preferred_date,
                    preferred_time=preferred_time,
                    examination_mode=examination_mode,
                    voucher_code=voucher_code,
                    confirmed=confirmed,
                ),
                indent=2,
            ),
            name="book_certification_exam",
            description=(
                "Tool 5: Prepare a booking summary (with confirmed=False) or submit a simulated "
                "booking (ONLY with confirmed=True after explicit student confirmation)."
            ),
            args_schema=_BookExamInput,
        ),
        StructuredTool.from_function(
            func=lambda booking_id, action, new_date=None, new_time=None, new_mode=None, confirmed=False: json.dumps(
                manage_exam_booking(
                    booking_id=booking_id,
                    action=action,
                    new_date=new_date,
                    new_time=new_time,
                    new_mode=new_mode,
                    confirmed=confirmed,
                ),
                indent=2,
            ),
            name="manage_exam_booking",
            description=(
                "Tool 6: Reschedule or cancel an existing simulated booking by booking ID. "
                "Always call with confirmed=False first to get confirmation, then confirmed=True after approval."
            ),
            args_schema=_ManageBookingInput,
        ),
    ]
