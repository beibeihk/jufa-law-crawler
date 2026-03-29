"""Core crawler implementation for Jufa law search."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from .constants import (
    BASE_URL,
    CHECK_QUOTA_PATH,
    DEFAULT_PAGE_SIZE,
    DEFAULT_REQUEST_INTERVAL_MS,
    DEFAULT_SEARCH_ACTION_TYPE,
    DEFAULT_SIGN_TYPE,
    DEFAULT_SORT_TYPE,
    DETAIL_SEARCH_PATH,
    FOCUS_NAME_PREFIX,
    LAW_ITEM_INFO_PATH,
    LOGIN_PATH,
    SEARCH_PATH,
    SEARCH_TYPE,
    STATUS_NETWORK_FAIL,
    STATUS_NO_PERMISSION,
    STATUS_NO_QUOTA,
    STATUS_OK,
    STATUS_PARSE_FAIL,
    TYPE_KEY_PREFIX,
    VERIFY_LOGIN_PATH,
)
from .models import CrawlConfig, CrawlOutcome, CrawlSummary, LawRecord
from .utils import collapse_text, md5_hex, now_text, sleep_ms


LogCallback = Callable[[str], None]
ProgressCallback = Callable[[int, int], None]


@dataclass
class _QuotaInfo:
    remaining: Optional[int]
    jump_type: Optional[int]
    check_uuid: str


class CrawlerError(Exception):
    """Fatal crawler error."""


class JufaCrawlerClient:
    """HTTP-first crawler with optional browser fallback for detail extraction."""

    def __init__(
        self,
        log_callback: Optional[LogCallback] = None,
        progress_callback: Optional[ProgressCallback] = None,
        stop_event: Optional[threading.Event] = None,
        session_factory: Callable[[], requests.Session] = requests.Session,
    ) -> None:
        self.log_callback = log_callback
        self.progress_callback = progress_callback
        self.stop_event = stop_event or threading.Event()
        self.session_factory = session_factory

    def run(self, config: CrawlConfig) -> CrawlOutcome:
        summary = CrawlSummary(keyword=config.keyword)
        records_map: Dict[str, LawRecord] = {}
        session = self.session_factory()
        session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/127.0.0.0 Safari/537.36"
                )
            }
        )

        self._emit_log("INFO", "init", f"keyword={config.keyword}")
        law_index_url = self._build_law_index_url(config.keyword)
        self._safe_get(session, law_index_url, "warmup")
        self._emit_log("INFO", "warmup", law_index_url)

        self._login(session, config.account, config.password, law_index_url)
        self._verify_login(session, law_index_url)
        quota_info = self._check_quota(session, law_index_url)

        summary.remaining_quota = quota_info.remaining
        summary.quota_jump_type = quota_info.jump_type
        self._emit_log(
            "INFO",
            "quota",
            f"remaining={quota_info.remaining}, jump_type={quota_info.jump_type}",
        )

        if self._stop_requested():
            summary.completed = False
            summary.incomplete_reason = "STOPPED_BY_USER"
            return CrawlOutcome(records=[], summary=summary)

        flat_total, flat_records = self._collect_flat_metadata(
            session=session,
            keyword=config.keyword,
            check_uuid=quota_info.check_uuid,
            request_interval_ms=config.request_interval_ms,
            max_pages=config.max_pages,
        )
        summary.total_hits = max(summary.total_hits, flat_total)

        for record in flat_records:
            records_map[record.law_id] = record

        if flat_total > 0 and not flat_records:
            self._emit_log(
                "WARN",
                "search_flat",
                "count>0 but list empty, switch to grouped strategy",
            )
            grouped_records, grouped_total = self._collect_grouped_metadata(
                session=session,
                keyword=config.keyword,
                check_uuid=quota_info.check_uuid,
                request_interval_ms=config.request_interval_ms,
                max_pages=config.max_pages,
            )
            summary.total_hits = max(summary.total_hits, grouped_total)
            for record in grouped_records:
                records_map[record.law_id] = record

        records = list(records_map.values())
        summary.collected_metadata = len(records)
        self._emit_log("INFO", "metadata", f"records={len(records)}")

        if not records and quota_info.remaining is not None and quota_info.remaining <= 0:
            summary.completed = False
            summary.incomplete_reason = STATUS_NO_QUOTA
            summary.no_quota_count = 1
            self._emit_log(
                "WARN",
                "quota",
                "no metadata collected because quota is exhausted",
            )
            return CrawlOutcome(records=records, summary=summary)

        total = len(records)
        self._emit_progress(0, total)
        for idx, record in enumerate(records, start=1):
            if self._stop_requested():
                summary.completed = False
                summary.incomplete_reason = "STOPPED_BY_USER"
                self._emit_log("WARN", "stop", "crawl interrupted by user")
                break

            full_text, status, error = self._fetch_full_text(
                session=session,
                law_record=record,
                request_interval_ms=config.request_interval_ms,
                enable_browser_fallback=config.enable_browser_fallback,
            )
            record.full_text = full_text
            record.crawl_status = status
            record.error_message = error
            record.crawled_at = now_text()

            if status == STATUS_OK:
                summary.success_count += 1
            elif status == STATUS_NO_PERMISSION:
                summary.no_permission_count += 1
            elif status == STATUS_NO_QUOTA:
                summary.no_quota_count += 1
            elif status == STATUS_NETWORK_FAIL:
                summary.network_fail_count += 1
            else:
                summary.parse_fail_count += 1

            if status != STATUS_OK:
                summary.failure_breakdown[status] = (
                    summary.failure_breakdown.get(status, 0) + 1
                )
            self._emit_progress(idx, total)
            self._emit_log("INFO", "detail", f"status={status}", law_id=record.law_id)

        return CrawlOutcome(records=records, summary=summary)

    def build_search_payload(
        self,
        keyword: str,
        page: int,
        search_num: int,
        is_need_group: int,
        check_uuid: str,
        extra: Optional[Dict[str, str]] = None,
    ) -> Dict[str, str]:
        payload = {
            "type": SEARCH_TYPE,
            "page": str(page),
            "searchTime": str(int(time.time() * 1000)),
            "searchNum": str(search_num),
            "nowReason": "0",
            "sortType": DEFAULT_SORT_TYPE,
            "keyword": keyword,
            "TypeKey": f"{TYPE_KEY_PREFIX}{keyword}",
            "isNeedGroup": str(is_need_group),
            "isFirstStep": "0",
            "focus_name": f"{FOCUS_NAME_PREFIX}{keyword}",
            "signType": DEFAULT_SIGN_TYPE,
            "search_action_type": DEFAULT_SEARCH_ACTION_TYPE,
        }
        if check_uuid:
            payload["check_uuid"] = check_uuid
        if extra:
            payload.update({k: str(v) for k, v in extra.items() if v is not None})
        return payload

    @staticmethod
    def extract_text_from_detail_html(html: str) -> Tuple[str, bool]:
        """Extract detail full text from detail html.

        Returns:
            (full_text, permission_hint)
        """
        soup = BeautifulSoup(html, "html.parser")
        body_text = collapse_text(soup.get_text("\n", strip=True))
        permission_hint = any(
            token in body_text
            for token in (
                "\u767b\u5f55\u540e\u53ef\u67e5\u770b",
                "\u8bf7\u767b\u5f55\u540e\u7ee7\u7eed\u4f7f\u7528",
                "\u6682\u65e0\u6743\u9650",
                "\u6743\u9650\u4e0d\u8db3",
            )
        )

        selectors = [
            ".detail_version_box .find_box",
            ".clear_version_box .find_box",
            ".law-detail-item",
            "#caseText .find_box",
            "#caseText .law-detail-item",
        ]

        candidates: List[str] = []
        for selector in selectors:
            for node in soup.select(selector):
                text = collapse_text(node.get_text("\n", strip=True))
                if not text:
                    continue
                if JufaCrawlerClient._looks_like_noise(text):
                    continue
                candidates.append(text)

        if not candidates:
            for node in soup.find_all(["div", "article", "section"]):
                text = collapse_text(node.get_text("\n", strip=True))
                if len(text) < 120:
                    continue
                if JufaCrawlerClient._looks_like_noise(text):
                    continue
                candidates.append(text)

        if not candidates:
            return "", permission_hint

        candidates.sort(key=len, reverse=True)
        best = candidates[0]
        if len(best) < 40:
            return "", permission_hint
        return best, permission_hint

    @staticmethod
    def _looks_like_noise(text: str) -> bool:
        noise_tokens = (
            "\u6cd5\u5f8b\u4eba\uff0c\u5c31\u7528\u805a\u6cd5",
            "\u603b\u4f53\u6982\u89c8",
            "\u672c\u7bc7\u5f15\u7528",
            "\u767b\u5f55\u540e\u53ef\u67e5\u770b",
            "\u5f00\u901a\u4f1a\u5458",
            "\u9690\u79c1\u653f\u7b56",
            "\u7528\u6237\u534f\u8bae",
        )
        if any(token in text for token in noise_tokens) and len(text) < 500:
            return True
        return False

    def _collect_flat_metadata(
        self,
        session: requests.Session,
        keyword: str,
        check_uuid: str,
        request_interval_ms: int,
        max_pages: Optional[int],
    ) -> Tuple[int, List[LawRecord]]:
        records: List[LawRecord] = []
        total_hits = 0
        page = 1
        pages_used = 0

        while True:
            if self._stop_requested():
                break
            if max_pages and pages_used >= max_pages:
                break

            payload = self.build_search_payload(
                keyword=keyword,
                page=page,
                search_num=DEFAULT_PAGE_SIZE,
                is_need_group=0,
                check_uuid=check_uuid,
            )
            data = self._post_json(session, SEARCH_PATH, payload, "search_flat")
            info = data.get("info", {})
            search_list = info.get("searchList", {})
            items = search_list.get("list") or []
            count = self._to_int(info.get("count"))
            if count == 0:
                count = self._to_int(search_list.get("count"))
            if page == 1:
                total_hits = count

            if not items:
                break
            records.extend(self._records_from_search_items(keyword, items))
            pages_used += 1
            self._emit_log("INFO", "search_flat", f"page={page}, items={len(items)}")

            if len(items) < DEFAULT_PAGE_SIZE:
                break
            page += 1
            sleep_ms(request_interval_ms)

        return total_hits, records

    def _collect_grouped_metadata(
        self,
        session: requests.Session,
        keyword: str,
        check_uuid: str,
        request_interval_ms: int,
        max_pages: Optional[int],
    ) -> Tuple[List[LawRecord], int]:
        records: List[LawRecord] = []
        pages_used = 0

        agg_payload = self.build_search_payload(
            keyword=keyword,
            page=1,
            search_num=0,
            is_need_group=1,
            check_uuid=check_uuid,
            extra={"agg_type": "lawxljb"},
        )
        agg_data = self._post_json(session, SEARCH_PATH, agg_payload, "search_agg")
        groups = agg_data.get("info", {}).get("cond", {}).get("child") or []
        grouped_total = 0
        for group in groups:
            grouped_total += self._to_int(group.get("num"))

        self._emit_log("INFO", "search_group", f"groups={len(groups)}")
        for group in groups:
            if self._stop_requested():
                break
            group_id = str(group.get("id", ""))
            if not group_id:
                continue

            page = 1
            while True:
                if self._stop_requested():
                    break
                if max_pages and pages_used >= max_pages:
                    break

                payload = self.build_search_payload(
                    keyword=keyword,
                    page=page,
                    search_num=DEFAULT_PAGE_SIZE,
                    is_need_group=1,
                    check_uuid=check_uuid,
                    extra={"group_xljb_id": group_id},
                )
                data = self._post_json(
                    session,
                    SEARCH_PATH,
                    payload,
                    f"search_group_{group_id}",
                )
                info = data.get("info", {})
                search_list = info.get("searchList", {})
                items = search_list.get("list") or []
                if not items:
                    break

                records.extend(self._records_from_search_items(keyword, items))
                pages_used += 1
                self._emit_log(
                    "INFO",
                    "search_group",
                    f"group={group_id}, page={page}, items={len(items)}",
                )

                if len(items) < DEFAULT_PAGE_SIZE:
                    break
                page += 1
                sleep_ms(request_interval_ms)
            if max_pages and pages_used >= max_pages:
                break

        return records, grouped_total

    def _records_from_search_items(
        self,
        keyword: str,
        items: Iterable[Dict[str, object]],
    ) -> List[LawRecord]:
        out: List[LawRecord] = []
        for item in items:
            law_id = str(item.get("id") or item.get("law_id") or "").strip()
            law_uuid = str(item.get("uuid") or item.get("law_uuid") or "").strip()
            title = str(item.get("title") or item.get("title_name") or "").strip()
            if not law_id and not law_uuid:
                continue
            source_key = law_id or law_uuid
            source_url = f"{BASE_URL}/lawdetail/{source_key}/"
            record = LawRecord(
                keyword=keyword,
                law_id=law_id or law_uuid,
                law_uuid=law_uuid,
                title=title,
                public_date=str(item.get("public_date") or item.get("publish_date") or ""),
                xljb=str(item.get("xljb") or ""),
                sxx=str(item.get("sxx") or item.get("timeliness") or ""),
                unit=str(item.get("unit") or item.get("release_unit") or ""),
                area=str(item.get("area") or item.get("region") or ""),
                source_url=source_url,
            )
            out.append(record)
        return out

    def _fetch_full_text(
        self,
        session: requests.Session,
        law_record: LawRecord,
        request_interval_ms: int,
        enable_browser_fallback: bool,
    ) -> Tuple[str, str, str]:
        if self._stop_requested():
            return "", STATUS_PARSE_FAIL, "stopped"

        try:
            detail_html = self._safe_get_text(
                session,
                law_record.source_url,
                f"detail_html_{law_record.law_id}",
                timeout=30,
            )
        except CrawlerError as exc:
            return "", STATUS_NETWORK_FAIL, str(exc)

        text, permission_hint = self.extract_text_from_detail_html(detail_html)
        if text:
            return text, STATUS_OK, ""

        api_text, api_permission_hint = self._fetch_text_via_item_api(
            session=session,
            law_uuid=law_record.law_uuid,
            request_interval_ms=request_interval_ms,
        )
        if api_text:
            return api_text, STATUS_OK, ""

        permission_hint = permission_hint or api_permission_hint

        if enable_browser_fallback and not permission_hint and not self._stop_requested():
            browser_text = self._fetch_text_with_playwright(
                session=session,
                detail_url=law_record.source_url,
            )
            if browser_text:
                return browser_text, STATUS_OK, ""

        if permission_hint:
            return "", STATUS_NO_PERMISSION, "detail requires privilege"
        return "", STATUS_PARSE_FAIL, "unable to parse full text"

    def _fetch_text_via_item_api(
        self,
        session: requests.Session,
        law_uuid: str,
        request_interval_ms: int,
    ) -> Tuple[str, bool]:
        if not law_uuid:
            return "", False

        payload = {"law_uuid": law_uuid, "keyword": ""}
        data = self._post_json(session, DETAIL_SEARCH_PATH, payload, "detail_search")
        if self._to_int(data.get("code")) != 0:
            return "", False
        items = data.get("data", {}).get("list") or []
        if not items:
            return "", False

        lines: List[str] = []
        empty_count = 0
        max_items = min(len(items), 120)
        for idx in range(max_items):
            if self._stop_requested():
                break
            itslaw_id = str(items[idx].get("itslaw_id", "")).strip()
            if not itslaw_id:
                continue
            resp = self._post_json(
                session,
                LAW_ITEM_INFO_PATH,
                {"law_uuid": law_uuid, "itslaw_id": itslaw_id},
                "detail_item",
            )
            if self._to_int(resp.get("code")) != 200:
                continue
            item_data = resp.get("data") or {}
            content = collapse_text(str(item_data.get("content") or ""))
            title = collapse_text(str(item_data.get("title") or ""))
            if content:
                if title:
                    lines.append(f"{title}\n{content}")
                else:
                    lines.append(content)
                empty_count = 0
            else:
                empty_count += 1
                if not lines and empty_count >= 10:
                    # Usually means detail exists but account cannot read text.
                    return "", True
            sleep_ms(request_interval_ms)

        merged = "\n\n".join(lines).strip()
        if merged:
            return merged, False
        return "", bool(items)

    def _fetch_text_with_playwright(
        self,
        session: requests.Session,
        detail_url: str,
    ) -> str:
        try:
            from playwright.sync_api import sync_playwright
        except Exception:
            return ""

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context()
                cookies = []
                for cookie in session.cookies:
                    cookies.append(
                        {
                            "name": cookie.name,
                            "value": cookie.value,
                            "domain": cookie.domain or "law.jufaanli.com",
                            "path": cookie.path or "/",
                        }
                    )
                if cookies:
                    context.add_cookies(cookies)
                page = context.new_page()
                page.goto(detail_url, wait_until="networkidle", timeout=60000)
                html = page.content()
                browser.close()
                text, _ = self.extract_text_from_detail_html(html)
                return text
        except Exception as exc:
            self._emit_log("WARN", "browser_fallback", str(exc))
            return ""

    def _login(
        self,
        session: requests.Session,
        account: str,
        password: str,
        referer: str,
    ) -> None:
        payload = {
            "user": account,
            "password": md5_hex(password),
            "is_remember": "1",
            "client_type": "pc_web",
        }
        headers = {"Referer": referer, "X-Requested-With": "XMLHttpRequest"}
        tf_value = session.cookies.get("tf")
        if tf_value:
            headers["tf"] = tf_value

        data = self._post_json(session, LOGIN_PATH, payload, "login", headers=headers)
        if self._to_int(data.get("msg")) != 0:
            raise CrawlerError(f"login failed: {data}")
        self._emit_log("INFO", "login", "login success")

    def _verify_login(self, session: requests.Session, referer: str) -> None:
        payload = {"refer_url": "", "clientType": "pc_web"}
        headers = {"Referer": referer, "X-Requested-With": "XMLHttpRequest"}
        response = self._safe_post(
            session,
            f"{BASE_URL}{VERIFY_LOGIN_PATH}",
            data=payload,
            headers=headers,
            step="verify_login",
        )
        text = response.text.strip()
        if text == "-1":
            raise CrawlerError("verify login failed: unauthenticated")
        self._emit_log("INFO", "verify_login", "verified")

    def _check_quota(self, session: requests.Session, referer: str) -> _QuotaInfo:
        headers = {"Referer": referer, "X-Requested-With": "XMLHttpRequest"}
        data = self._post_json(
            session,
            CHECK_QUOTA_PATH,
            {"type": "search_law"},
            "check_quota",
            headers=headers,
        )
        data_obj = data.get("data") or {}
        return _QuotaInfo(
            remaining=self._to_int(data_obj.get("num")),
            jump_type=self._to_int(data_obj.get("jump_type")),
            check_uuid=str(data_obj.get("check_uuid") or ""),
        )

    def _build_law_index_url(self, keyword: str) -> str:
        encoded = quote(f"{TYPE_KEY_PREFIX}{keyword}", safe="")
        return f"{BASE_URL}/law_index?TypeKey={encoded}"

    def _post_json(
        self,
        session: requests.Session,
        path: str,
        data: Dict[str, str],
        step: str,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, object]:
        response = self._safe_post(
            session,
            f"{BASE_URL}{path}",
            data=data,
            headers=headers,
            step=step,
        )
        try:
            parsed = response.json()
            return parsed if isinstance(parsed, dict) else {}
        except Exception as exc:
            raise CrawlerError(f"{step} invalid json: {exc}") from exc

    def _safe_post(
        self,
        session: requests.Session,
        url: str,
        data: Dict[str, str],
        headers: Optional[Dict[str, str]],
        step: str,
    ) -> requests.Response:
        if self._stop_requested():
            raise CrawlerError("stopped")
        try:
            response = session.post(
                url,
                data=data,
                headers=headers,
                timeout=30,
            )
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            raise CrawlerError(f"{step} request failed: {exc}") from exc

    def _safe_get(self, session: requests.Session, url: str, step: str) -> requests.Response:
        if self._stop_requested():
            raise CrawlerError("stopped")
        try:
            response = session.get(url, timeout=30)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            raise CrawlerError(f"{step} request failed: {exc}") from exc

    def _safe_get_text(
        self,
        session: requests.Session,
        url: str,
        step: str,
        timeout: int = 30,
    ) -> str:
        if self._stop_requested():
            raise CrawlerError("stopped")
        try:
            response = session.get(url, timeout=timeout)
            response.raise_for_status()
            return response.text
        except requests.RequestException as exc:
            raise CrawlerError(f"{step} request failed: {exc}") from exc

    def _emit_log(self, level: str, step: str, message: str, law_id: str = "-") -> None:
        if not self.log_callback:
            return
        line = f"{now_text()}|{level}|{step}|{message}|{law_id or '-'}"
        self.log_callback(line)

    def _emit_progress(self, current: int, total: int) -> None:
        if self.progress_callback:
            self.progress_callback(current, total)

    def _stop_requested(self) -> bool:
        return bool(self.stop_event and self.stop_event.is_set())

    @staticmethod
    def _to_int(value: object) -> int:
        try:
            return int(value)
        except Exception:
            return 0
