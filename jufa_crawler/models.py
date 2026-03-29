"""Data models for crawler task and output."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class CrawlConfig:
    account: str
    password: str
    keyword: str
    output_dir: str
    max_pages: Optional[int] = None
    request_interval_ms: int = 500
    enable_browser_fallback: bool = True


@dataclass
class LawRecord:
    keyword: str
    law_id: str
    law_uuid: str
    title: str
    public_date: str = ""
    xljb: str = ""
    sxx: str = ""
    unit: str = ""
    area: str = ""
    source_url: str = ""
    full_text: str = ""
    crawl_status: str = ""
    error_message: str = ""
    crawled_at: str = ""

    def to_row(self) -> Dict[str, str]:
        return {
            "keyword": self.keyword,
            "law_id": self.law_id,
            "law_uuid": self.law_uuid,
            "title": self.title,
            "public_date": self.public_date,
            "xljb": self.xljb,
            "sxx": self.sxx,
            "unit": self.unit,
            "area": self.area,
            "source_url": self.source_url,
            "full_text": self.full_text,
            "crawl_status": self.crawl_status,
            "error_message": self.error_message,
            "crawled_at": self.crawled_at,
        }


@dataclass
class CrawlSummary:
    keyword: str
    total_hits: int = 0
    collected_metadata: int = 0
    success_count: int = 0
    no_permission_count: int = 0
    no_quota_count: int = 0
    parse_fail_count: int = 0
    network_fail_count: int = 0
    remaining_quota: Optional[int] = None
    quota_jump_type: Optional[int] = None
    completed: bool = True
    incomplete_reason: str = ""
    failure_breakdown: Dict[str, int] = field(default_factory=dict)


@dataclass
class CrawlOutcome:
    records: List[LawRecord]
    summary: CrawlSummary
    output_path: str = ""
