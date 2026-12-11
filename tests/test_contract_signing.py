from datetime import date, timedelta

from src.contract_signing import CourseContract


def test_deadline_drives_educator_report():
    contract = CourseContract("Ava Chen", "Algebra I", date.today() - timedelta(days=1))

    assert contract.report_state == "needs_attention"
