from jufa_crawler.client import JufaCrawlerClient


def test_build_search_payload_contains_required_fields():
    client = JufaCrawlerClient()
    payload = client.build_search_payload(
        keyword="新能源汽车",
        page=3,
        search_num=50,
        is_need_group=0,
        check_uuid="abc123",
        extra={"group_xljb_id": "2"},
    )

    assert payload["type"] == "\u68c0\u7d22\u8303\u56f4:1"
    assert payload["page"] == "3"
    assert payload["searchNum"] == "50"
    assert payload["isNeedGroup"] == "0"
    assert payload["TypeKey"] == "d:新能源汽车"
    assert payload["signType"] == "2"
    assert payload["search_action_type"] == "1"
    assert payload["check_uuid"] == "abc123"
    assert payload["group_xljb_id"] == "2"
