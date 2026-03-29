from jufa_crawler.client import JufaCrawlerClient


def test_extract_text_from_detail_html_success():
    html = """
    <html><body>
      <div class="detail_version_box">
        <div class="find_box law-detail-item">
          第一条 为了促进新能源汽车产业发展，制定本条例。
          第二条 本条例适用于本省新能源汽车推广使用活动。
          第三条 有关部门应当完善充电基础设施规划建设管理。
          第四条 鼓励技术创新和产业链协同发展。
        </div>
      </div>
    </body></html>
    """
    text, permission = JufaCrawlerClient.extract_text_from_detail_html(html)
    assert "促进新能源汽车产业发展" in text
    assert permission is False


def test_extract_text_from_detail_html_permission_hint():
    html = """
    <html><body>
      <div id="caseText">
        总体概览
        登录后可查看
      </div>
    </body></html>
    """
    text, permission = JufaCrawlerClient.extract_text_from_detail_html(html)
    assert text == ""
    assert permission is True
