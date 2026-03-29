import json
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests

from jufa_crawler.client import JufaCrawlerClient
from jufa_crawler.models import CrawlConfig


class FakeResponse:
    def __init__(self, status_code: int, text: str = "", json_data: Optional[Dict[str, Any]] = None):
        self.status_code = status_code
        self._text = text
        self._json_data = json_data

    @property
    def text(self) -> str:
        if self._text:
            return self._text
        if self._json_data is not None:
            return json.dumps(self._json_data, ensure_ascii=False)
        return ""

    def json(self) -> Dict[str, Any]:
        if self._json_data is not None:
            return self._json_data
        return json.loads(self._text)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status={self.status_code}")


class FakeSession:
    def __init__(self) -> None:
        self.headers = {}
        self.cookies = requests.cookies.RequestsCookieJar()
        self.cookies.set("tf", "fake-tf")

    def get(self, url: str, timeout: int = 30):  # noqa: ARG002
        if "law_index" in url:
            return FakeResponse(200, "<html>index</html>")
        if "/lawdetail/1/" in url:
            return FakeResponse(
                200,
                """
                <html><body>
                  <div class="detail_version_box">
                    <div class="find_box law-detail-item">
                      第一条 为促进产业发展，制定本条例。第二条 支持新能源汽车应用推广。
                      第三条 建立健全充电基础设施体系。第四条 强化技术创新与产业协同。
                    </div>
                  </div>
                </body></html>
                """,
            )
        if "/lawdetail/2/" in url:
            return FakeResponse(200, "<html><body><div id='caseText'>登录后可查看</div></body></html>")
        raise AssertionError(f"unexpected GET {url}")

    def post(self, url: str, data=None, headers=None, timeout: int = 30):  # noqa: ARG002
        if url.endswith("/Home/User/login"):
            return FakeResponse(200, json_data={"msg": 0})
        if url.endswith("/Home/User/verifyLoginStatus"):
            return FakeResponse(200, text='{"user_id":"1"}')
        if url.endswith("/Home/search/checkclicktimes"):
            return FakeResponse(
                200,
                json_data={
                    "code": "0",
                    "data": {"num": 3, "jump_type": 0, "check_uuid": "q-1"},
                },
            )
        if url.endswith("/Home/searchLaw/searchLawJson"):
            page = str(data.get("page"))
            is_need_group = str(data.get("isNeedGroup"))
            if is_need_group == "0" and page == "1":
                return FakeResponse(
                    200,
                    json_data={
                        "code": 0,
                        "info": {
                            "count": 2,
                            "searchList": {
                                "page": 1,
                                "count": 2,
                                "list": [
                                    {
                                        "id": "1",
                                        "uuid": "u-1",
                                        "title": "政策A",
                                        "public_date": "2026-03-01",
                                        "xljb": "法律",
                                    },
                                    {
                                        "id": "2",
                                        "uuid": "u-2",
                                        "title": "政策B",
                                        "public_date": "2026-03-02",
                                        "xljb": "法规",
                                    },
                                ],
                            },
                        },
                    },
                )
            if is_need_group == "0" and page == "2":
                return FakeResponse(
                    200,
                    json_data={
                        "code": 0,
                        "info": {"count": 2, "searchList": {"page": 2, "count": 2, "list": []}},
                    },
                )
            return FakeResponse(200, json_data={"code": 0, "info": {"count": 0, "searchList": {"list": []}}})
        if url.endswith("/Home/SearchLaw/lawDetailSearch"):
            return FakeResponse(
                200,
                json_data={"code": 0, "data": {"list": [{"itslaw_id": "it-1"}]}},
            )
        if url.endswith("/Home/searchLaw/getLawItemInfo"):
            return FakeResponse(
                200,
                json_data={"code": 200, "data": {"content": "", "title": None}},
            )
        raise AssertionError(f"unexpected POST {url}")


def test_client_run_with_mocked_http_flow():
    logs = []

    client = JufaCrawlerClient(
        log_callback=logs.append,
        session_factory=FakeSession,
    )
    config = CrawlConfig(
        account="test",
        password="test",
        keyword="新能源汽车",
        output_dir=".",
        max_pages=2,
        request_interval_ms=0,
        enable_browser_fallback=False,
    )

    outcome = client.run(config)
    assert len(outcome.records) == 2

    status_by_id = {r.law_id: r.crawl_status for r in outcome.records}
    assert status_by_id["1"] == "OK"
    assert status_by_id["2"] == "NO_PERMISSION"

    assert outcome.summary.success_count == 1
    assert outcome.summary.no_permission_count == 1
    assert outcome.summary.total_hits == 2
    assert any("|login|" in line for line in logs)
