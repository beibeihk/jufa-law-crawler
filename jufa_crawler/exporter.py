"""Excel export implementation."""

from __future__ import annotations

import os

from openpyxl import Workbook

from .constants import RECORD_COLUMNS
from .models import CrawlOutcome
from .utils import now_compact, sanitize_filename


def export_outcome_to_excel(outcome: CrawlOutcome, output_dir: str) -> str:
    os.makedirs(output_dir, exist_ok=True)
    safe_keyword = sanitize_filename(outcome.summary.keyword)
    filename = f"{safe_keyword}_{now_compact()}.xlsx"
    output_path = os.path.abspath(os.path.join(output_dir, filename))

    workbook = Workbook()
    records_sheet = workbook.active
    records_sheet.title = "records"
    records_sheet.append(RECORD_COLUMNS)

    for record in outcome.records:
        row = record.to_row()
        records_sheet.append([row.get(column, "") for column in RECORD_COLUMNS])

    summary_sheet = workbook.create_sheet("summary")
    summary_entries = [
        ("keyword", outcome.summary.keyword),
        ("total_hits", outcome.summary.total_hits),
        ("collected_metadata", outcome.summary.collected_metadata),
        ("success_count", outcome.summary.success_count),
        ("no_permission_count", outcome.summary.no_permission_count),
        ("no_quota_count", outcome.summary.no_quota_count),
        ("parse_fail_count", outcome.summary.parse_fail_count),
        ("network_fail_count", outcome.summary.network_fail_count),
        ("remaining_quota", outcome.summary.remaining_quota),
        ("quota_jump_type", outcome.summary.quota_jump_type),
        ("completed", outcome.summary.completed),
        ("incomplete_reason", outcome.summary.incomplete_reason),
    ]
    for key, value in summary_entries:
        summary_sheet.append([key, value])

    if outcome.summary.failure_breakdown:
        summary_sheet.append([])
        summary_sheet.append(["failure_status", "count"])
        for key, value in sorted(outcome.summary.failure_breakdown.items()):
            summary_sheet.append([key, value])

    _apply_column_width(records_sheet, 20)
    _apply_column_width(summary_sheet, 30)

    workbook.save(output_path)
    outcome.output_path = output_path
    return output_path


def _apply_column_width(sheet, width: int) -> None:
    max_cols = max(sheet.max_column, 1)
    for index in range(1, max_cols + 1):
        column = _column_name(index)
        sheet.column_dimensions[column].width = width


def _column_name(index: int) -> str:
    result = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        result = chr(65 + remainder) + result
    return result
