"""Shared constants for crawler logic."""

BASE_URL = "https://law.jufaanli.com"

LOGIN_PATH = "/Home/User/login"
VERIFY_LOGIN_PATH = "/Home/User/verifyLoginStatus"
CHECK_QUOTA_PATH = "/Home/search/checkclicktimes"
SEARCH_PATH = "/Home/searchLaw/searchLawJson"
DETAIL_SEARCH_PATH = "/Home/SearchLaw/lawDetailSearch"
LAW_ITEM_INFO_PATH = "/Home/searchLaw/getLawItemInfo"

SEARCH_TYPE = "\u68c0\u7d22\u8303\u56f4:1"
FOCUS_NAME_PREFIX = "\u6cd5\u89c4\u641c\u7d22\uff1a\u6807\u9898\uff1a"
TYPE_KEY_PREFIX = "d:"

DEFAULT_SORT_TYPE = "publish_date_sort"
DEFAULT_SIGN_TYPE = "2"
DEFAULT_SEARCH_ACTION_TYPE = "1"
DEFAULT_PAGE_SIZE = 20
DEFAULT_REQUEST_INTERVAL_MS = 500

STATUS_OK = "OK"
STATUS_NO_PERMISSION = "NO_PERMISSION"
STATUS_NO_QUOTA = "NO_QUOTA"
STATUS_PARSE_FAIL = "PARSE_FAIL"
STATUS_NETWORK_FAIL = "NETWORK_FAIL"

RECORD_COLUMNS = [
    "keyword",
    "law_id",
    "law_uuid",
    "title",
    "public_date",
    "xljb",
    "sxx",
    "unit",
    "area",
    "source_url",
    "full_text",
    "crawl_status",
    "error_message",
    "crawled_at",
]
