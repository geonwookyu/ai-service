"""python -m ml.train 실행 후 python -m unittest discover -s tests"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import sys

from fastapi import HTTPException
from app import db, report
from app.main import api_approval, api_saved_report
from app.schemas import ApprovalRequest

with patch.object(sys, "path", [*sys.path, str(Path(__file__).resolve().parents[1] / "ui")]):
    from purchase_report import matches, render_pdf, summary


class ReportTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(db, "DB_PATH", Path(temp.name) / "test.db"))
        self.generate = self.enterContext(patch.object(report.llm, "generate", return_value=None))
        db.init_db()

    def test_review_and_export(self):
        for decision in ("approved", "rejected"):
            created = report.make_report("2025-07-12", stock_kg=3000)
            pid = created["plan_id"]
            self.assertTrue(matches(created, "2025-07-12", {"stock_kg": 3000}))
            self.assertFalse(matches(created, "2025-07-11", {"stock_kg": 3000}))
            self.assertFalse(matches(created, "2025-07-12", {"stock_kg": 1000}))
            api_approval(pid, ApprovalRequest(decision=decision))
            with self.assertRaises(HTTPException) as error:
                api_approval(pid, ApprovalRequest(decision="approved"))
            self.assertEqual(error.exception.status_code, 409)
            saved = api_saved_report(pid)
            self.assertEqual(saved["status"], decision)
            self.assertEqual(saved["plan"], created["plan"])
            self.assertTrue(saved["decided_at"])
            view = summary(saved, {"approved": "승인", "rejected": "반려"})
            self.assertEqual(view["tables"][0][2][0][1], f'{saved["forecast"]["current_price"]:,.1f}')
            self.assertTrue(render_pdf(view).startswith(b"%PDF"))

    def test_source_window_and_duplicates(self):
        def item(day, slug):
            return dict(title=slug, source=f"https://example.org/{slug}", date=day, snippet="배추")
        hits = [item("2025-11-18", "future"), item("2025-08-19", "old"),
                item("2025-08-20", "first"), item("2025-08-20", "first"),
                item("2025-11-17", "last"), item("", "missing")]
        with patch.object(report, "search", return_value=hits):
            found = report.report_sources("배추", "2025-11-17")
        self.assertEqual([s["title"] for s in found], ["first", "last"])

    def test_invalid_numbers(self):
        self.generate.return_value = "배추 99999999999원"
        result = report.make_report("2025-07-12")
        self.assertFalse(result["number_check_passed"])
        self.assertEqual(result["report_source"], "numbers_only")
        self.assertEqual(self.generate.call_count, 1 + report.MAX_RETRY)
