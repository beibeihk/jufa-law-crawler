from pathlib import Path

from openpyxl import load_workbook

from jufa_crawler.exporter import export_outcome_to_excel
from jufa_crawler.models import CrawlOutcome, CrawlSummary, LawRecord


def test_export_outcome_to_excel_creates_expected_sheets(tmp_path: Path):
    records = [
        LawRecord(
            keyword="新能源汽车",
            law_id="1",
            law_uuid="uuid-1",
            title="政策A",
            full_text="正文A",
            crawl_status="OK",
            crawled_at="2026-03-29 10:00:00",
        ),
        LawRecord(
            keyword="新能源汽车",
            law_id="2",
            law_uuid="uuid-2",
            title="政策B",
            full_text="",
            crawl_status="NO_PERMISSION",
            error_message="detail requires privilege",
            crawled_at="2026-03-29 10:00:01",
        ),
    ]
    summary = CrawlSummary(
        keyword="新能源汽车",
        total_hits=2,
        collected_metadata=2,
        success_count=1,
        no_permission_count=1,
        completed=False,
        incomplete_reason="PARTIAL",
        failure_breakdown={"NO_PERMISSION": 1},
    )
    outcome = CrawlOutcome(records=records, summary=summary)
    output_path = export_outcome_to_excel(outcome, str(tmp_path))

    assert Path(output_path).exists()
    workbook = load_workbook(output_path)
    assert "records" in workbook.sheetnames
    assert "summary" in workbook.sheetnames

    records_sheet = workbook["records"]
    assert records_sheet.max_row == 3
    assert records_sheet["A2"].value == "新能源汽车"
    assert records_sheet["D2"].value == "政策A"

    summary_sheet = workbook["summary"]
    values = [summary_sheet.cell(row=i, column=1).value for i in range(1, 20)]
    assert "total_hits" in values
