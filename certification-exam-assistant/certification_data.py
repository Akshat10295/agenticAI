"""Demonstration seed data for certifications, vouchers, and exam schedules.

All fees, voucher codes, and schedule slots in this module are sample
demonstration records for academic and prototype purposes—not live provider data.
"""

from datetime import date, timedelta

CERTIFICATIONS: list[dict] = [
    {
        "exam_code": "SAA-C03",
        "name": "AWS Certified Solutions Architect - Associate",
        "provider": "AWS",
        "level": "Associate",
        "demo_fee": 150.0,
        "currency": "USD",
        "duration": "130 minutes",
        "question_format": "65 multiple-choice and multiple-response questions",
        "passing_criteria": "720 / 1000 scaled score (demonstration reference; verify with AWS)",
        "aliases": "aws solutions architect associate,solutions architect associate,aws saa,saa-c03,saa c03",
    },
    {
        "exam_code": "CLF-C02",
        "name": "AWS Certified Cloud Practitioner",
        "provider": "AWS",
        "level": "Foundational",
        "demo_fee": 100.0,
        "currency": "USD",
        "duration": "90 minutes",
        "question_format": "65 multiple-choice and multiple-response questions",
        "passing_criteria": "700 / 1000 scaled score (demonstration reference; verify with AWS)",
        "aliases": "aws cloud practitioner,cloud practitioner,aws clf,clf-c02,clf c02",
    },
    {
        "exam_code": "AZ-104",
        "name": "Microsoft Certified: Azure Administrator Associate",
        "provider": "Microsoft Azure",
        "level": "Associate",
        "demo_fee": 165.0,
        "currency": "USD",
        "duration": "120 minutes",
        "question_format": "40-60 questions (multiple-choice, case studies, drag-and-drop)",
        "passing_criteria": "700 / 1000 scaled score (demonstration reference; verify with Microsoft)",
        "aliases": "azure administrator associate,azure administrator,azure admin,az-104,az 104",
    },
    {
        "exam_code": "AZ-900",
        "name": "Microsoft Certified: Azure Fundamentals",
        "provider": "Microsoft Azure",
        "level": "Foundational",
        "demo_fee": 99.0,
        "currency": "USD",
        "duration": "60 minutes",
        "question_format": "40-60 multiple-choice and interactive questions",
        "passing_criteria": "700 / 1000 scaled score (demonstration reference; verify with Microsoft)",
        "aliases": "azure fundamentals,microsoft azure fundamentals,az-900,az 900",
    },
    {
        "exam_code": "ACE",
        "name": "Google Cloud Associate Cloud Engineer",
        "provider": "Google Cloud",
        "level": "Associate",
        "demo_fee": 125.0,
        "currency": "USD",
        "duration": "120 minutes",
        "question_format": "50-60 multiple-choice and multiple-select questions",
        "passing_criteria": "Pass/Fail (Google Cloud does not publish a fixed numeric score)",
        "aliases": "google cloud associate cloud engineer,associate cloud engineer,gcp ace,google ace",
    },
    {
        "exam_code": "SY0-701",
        "name": "CompTIA Security+",
        "provider": "CompTIA",
        "level": "Intermediate",
        "demo_fee": 404.0,
        "currency": "USD",
        "duration": "90 minutes",
        "question_format": "Up to 90 multiple-choice and performance-based questions",
        "passing_criteria": "750 / 900 scaled score (demonstration reference; verify with CompTIA)",
        "aliases": "comptia security+,security+,security plus,sy0-701,sy0 701",
    },
]

SAMPLE_VOUCHERS: list[dict] = [
    {
        "voucher_code": "AWS50-DEMO",
        "description": "50% Demonstration Academic Discount for AWS Associate/Foundational Exams",
        "discount_percent": 50,
        "eligible_exam_codes": ["SAA-C03", "CLF-C02"],
        "expiry_date": "2027-12-31",
        "is_redeemed": 0,
    },
    {
        "voucher_code": "CLOUD100-DEMO",
        "description": "100% Demonstration Scholarship Voucher (All Listed Sample Certifications)",
        "discount_percent": 100,
        "eligible_exam_codes": ["SAA-C03", "CLF-C02", "AZ-104", "AZ-900", "ACE", "SY0-701"],
        "expiry_date": "2027-06-30",
        "is_redeemed": 0,
    },
    {
        "voucher_code": "AZURE25-DEMO",
        "description": "25% Demonstration Discount for Microsoft Azure Exams",
        "discount_percent": 25,
        "eligible_exam_codes": ["AZ-104", "AZ-900"],
        "expiry_date": "2027-09-30",
        "is_redeemed": 0,
    },
    {
        "voucher_code": "EXPIRED-DEMO",
        "description": "Sample Expired Voucher (for validation testing)",
        "discount_percent": 50,
        "eligible_exam_codes": ["SAA-C03"],
        "expiry_date": "2025-01-01",
        "is_redeemed": 0,
    },
    {
        "voucher_code": "USED-DEMO",
        "description": "Sample Already-Redeemed Voucher (for validation testing)",
        "discount_percent": 50,
        "eligible_exam_codes": ["SAA-C03", "AZ-104"],
        "expiry_date": "2027-12-31",
        "is_redeemed": 1,
    },
]


def build_sample_slots(reference_date: date | None = None) -> list[dict]:
    """Generate deterministic simulated exam schedule slots.

    Includes fixed demonstration dates (e.g., 2026-12-22) plus a 7-day
    rolling window starting from `reference_date` (defaults to today).
    Includes both available and full (0 seats) slots for realistic testing.
    """
    start = reference_date or date.today()
    target_dates: set[str] = {
        "2026-12-22",
        "2026-12-23",
        "2026-12-24",
        "2026-12-28",
    }
    for offset in range(1, 8):
        target_dates.add((start + timedelta(days=offset)).isoformat())

    slot_templates = [
        ("09:00 AM", "Online", 0),       # Intentionally full for unavailable-slot testing
        ("10:00 AM", "Online", 5),
        ("02:00 PM", "Online", 4),
        ("10:00 AM", "Test Centre", 3),
        ("03:30 PM", "Test Centre", 2),
    ]

    slots: list[dict] = []
    for exam in CERTIFICATIONS:
        exam_code = exam["exam_code"]
        for slot_date in sorted(target_dates):
            for slot_time, mode, seats in slot_templates:
                slots.append(
                    {
                        "exam_code": exam_code,
                        "slot_date": slot_date,
                        "slot_time": slot_time,
                        "mode": mode,
                        "seats_available": seats,
                    }
                )
    return slots
