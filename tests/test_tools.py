"""Tests for the CSV reader, query, and PDF report tools."""

import json

from challenge.tools.csv_reader import CSVReaderTool, read_csv_source
from challenge.tools.pdf_report import PDFReportTool
from challenge.tools.query import QueryTool


class TestCSVReader:
    def test_list_sources(self):
        """CSVReaderTool returns error with available sources for unknown source."""
        tool = CSVReaderTool()
        result = tool.forward(source="nonexistent")
        assert "ERROR" in result
        assert "accounts" in result

    def test_read_accounts(self):
        """Can read the accounts CSV."""
        rows, _total = read_csv_source("accounts")
        assert len(rows) > 0
        assert "account_id" in rows[0]

    def test_read_accounts_tool(self):
        """CSVReaderTool returns formatted output for accounts."""
        tool = CSVReaderTool()
        result = tool.forward(source="accounts")
        assert "MERID-001" in result
        assert "rows from 'accounts'" in result

    def test_filter_by_account_id(self):
        """Can filter rows by account_id."""
        rows, total = read_csv_source("accounts", account_id="MERID-001")
        assert len(rows) == 1
        assert total == 1
        assert rows[0]["account_id"] == "MERID-001"

    def test_read_billing(self):
        """Can read billing data."""
        rows, _total = read_csv_source("billing", limit=5)
        assert len(rows) <= 5
        assert len(rows) > 0

    def test_limit(self):
        """Limit parameter caps the number of rows."""
        rows, _total = read_csv_source("billing", limit=3)
        assert len(rows) <= 3

    def test_all_sources_readable(self):
        """All registered data sources can be read."""
        from challenge.tools.csv_reader import DATA_SOURCES

        for source_name in DATA_SOURCES:
            rows, _total = read_csv_source(source_name, limit=1)
            assert len(rows) >= 1, f"Source '{source_name}' returned no rows"

    def test_truncation_signal(self):
        """Tool output signals truncation with the true match count when
        a source/account has more matching rows than `limit`."""
        rows, total = read_csv_source("billing", account_id="MERID-001", limit=10)
        assert total > len(rows)  # sanity: MERID-001 has far more than 10 billing rows

        tool = CSVReaderTool()
        result = tool.forward(source="billing", account_id="MERID-001", limit=10)
        assert f"10 of {total} matching rows" in result
        assert "increase 'limit'" in result

    def test_no_truncation_signal_when_complete(self):
        """Tool output does not claim truncation when the result set is complete."""
        tool = CSVReaderTool()
        result = tool.forward(source="accounts", account_id="MERID-001")
        assert "rows from 'accounts'" in result
        assert "increase 'limit'" not in result


class TestQueryTool:
    def test_group_by_event_type(self):
        """SUM/GROUP BY over billing for MERID-001 matches the known invoiced total."""
        tool = QueryTool()
        result = tool.forward(
            sql=(
                "SELECT SUM(TRY_CAST(amount AS DOUBLE)) AS total FROM billing "
                "WHERE account_id = 'MERID-001' AND event_type = 'invoice_issued'"
            )
        )
        assert "ERROR" not in result
        # 29 invoice_issued rows for MERID-001, raw sum (incl. the reissued
        # duplicate) validated against data/billing.csv via pandas.
        assert "528705.69" in result

    def test_reconciles_orphaned_account_id_by_invoice_id(self):
        """Query can surface BIL-5204 (blank account_id) by joining on invoice_id,
        proving the reconciliation instruction in the prompt is actually actionable."""
        tool = QueryTool()
        result = tool.forward(
            sql=(
                "SELECT event_id, amount FROM billing "
                "WHERE invoice_id = 'INV-2025-MH-024' AND event_type = 'payment_received'"
            )
        )
        assert "ERROR" not in result
        assert "BIL-5204" in result
        assert "18583.58" in result

    def test_rejects_non_select(self):
        """QueryTool refuses anything that isn't a read-only SELECT/WITH query."""
        tool = QueryTool()
        result = tool.forward(sql="DROP TABLE billing")
        assert "ERROR" in result

    def test_rejects_multiple_statements(self):
        """QueryTool refuses a second statement smuggled in via semicolon."""
        tool = QueryTool()
        result = tool.forward(sql="SELECT 1; DROP TABLE billing")
        assert "ERROR" in result

    def test_unknown_column_returns_error(self):
        """A query referencing a nonexistent column fails cleanly, not with a crash."""
        tool = QueryTool()
        result = tool.forward(sql="SELECT nonexistent_column FROM billing LIMIT 1")
        assert "ERROR" in result


class TestPDFReport:
    def test_create_simple_report(self, tmp_path):
        """PDFReportTool creates a PDF file."""
        tool = PDFReportTool()

        # Override output dir for test
        import challenge.tools.pdf_report as pdf_module

        original_dir = pdf_module.OUTPUT_DIR
        pdf_module.OUTPUT_DIR = tmp_path

        try:
            sections = [
                {"type": "heading", "text": "Test Report"},
                {"type": "paragraph", "text": "This is a test paragraph."},
                {
                    "type": "table",
                    "headers": ["Name", "Value"],
                    "rows": [["Alpha", "100"], ["Beta", "200"]],
                },
            ]
            result = tool.forward(
                title="Test Report",
                filename="test_report.pdf",
                content_sections_json=json.dumps(sections),
            )
            assert "Report saved" in result
            assert (tmp_path / "test_report.pdf").exists()
            assert (tmp_path / "test_report.pdf").stat().st_size > 0
        finally:
            pdf_module.OUTPUT_DIR = original_dir

    def test_invalid_json(self):
        """PDFReportTool handles invalid JSON gracefully."""
        tool = PDFReportTool()
        result = tool.forward(
            title="Test",
            filename="test.pdf",
            content_sections_json="not valid json",
        )
        assert "ERROR" in result

    def test_non_array_json(self):
        """PDFReportTool rejects non-array JSON."""
        tool = PDFReportTool()
        result = tool.forward(
            title="Test",
            filename="test.pdf",
            content_sections_json='{"type": "heading"}',
        )
        assert "ERROR" in result

    def test_table_with_long_cell_wraps_without_error(self, tmp_path):
        """A table with a long cell string doesn't raise and produces valid PDF bytes."""
        tool = PDFReportTool()

        import challenge.tools.pdf_report as pdf_module

        original_dir = pdf_module.OUTPUT_DIR
        pdf_module.OUTPUT_DIR = tmp_path

        try:
            long_note = (
                "Reissued 2025-09-03 at 18,853.58 (+270.00 error); customer paid "
                "18,583.58 and it was accepted. This is a deliberately long note "
                "meant to exceed a narrow column width & test wrapping, <not> escaping."
            )
            sections = [
                {"type": "heading", "text": "Ledger"},
                {
                    "type": "table",
                    "headers": ["Date", "Amount", "Status", "Notes"],
                    "rows": [["2025-10-01", "18583.58", "Paid (late)", long_note]],
                },
            ]
            result = tool.forward(
                title="Ledger Report",
                filename="ledger_report.pdf",
                content_sections_json=json.dumps(sections),
            )
            assert "Report saved" in result
            out_file = tmp_path / "ledger_report.pdf"
            assert out_file.exists()
            assert out_file.stat().st_size > 0
        finally:
            pdf_module.OUTPUT_DIR = original_dir

    def test_list_section_renders(self, tmp_path):
        """A 'list' section with bold leads renders without error."""
        tool = PDFReportTool()

        import challenge.tools.pdf_report as pdf_module

        original_dir = pdf_module.OUTPUT_DIR
        pdf_module.OUTPUT_DIR = tmp_path

        try:
            sections = [
                {"type": "heading", "text": "Notable Findings"},
                {
                    "type": "list",
                    "items": [
                        {"bold": "Duplicate payment:", "text": "Detected and refunded."},
                        {"bold": "Dispute resolved:", "text": "Same-day correction."},
                        "Plain item with no bold lead & an ampersand.",
                    ],
                },
            ]
            result = tool.forward(
                title="Findings Report",
                filename="findings_report.pdf",
                content_sections_json=json.dumps(sections),
            )
            assert "Report saved" in result
            out_file = tmp_path / "findings_report.pdf"
            assert out_file.exists()
            assert out_file.stat().st_size > 0
        finally:
            pdf_module.OUTPUT_DIR = original_dir

    def test_report_with_chart(self, tmp_path):
        """PDFReportTool can render charts."""
        tool = PDFReportTool()

        import challenge.tools.pdf_report as pdf_module

        original_dir = pdf_module.OUTPUT_DIR
        pdf_module.OUTPUT_DIR = tmp_path

        try:
            sections = [
                {"type": "heading", "text": "Chart Report"},
                {
                    "type": "chart",
                    "chart_type": "bar",
                    "title": "Test Chart",
                    "labels": ["Q1", "Q2", "Q3"],
                    "datasets": [{"label": "Revenue", "data": [100, 150, 200]}],
                },
            ]
            result = tool.forward(
                title="Chart Report",
                filename="chart_report.pdf",
                content_sections_json=json.dumps(sections),
            )
            assert "Report saved" in result
            assert (tmp_path / "chart_report.pdf").exists()
        finally:
            pdf_module.OUTPUT_DIR = original_dir
