# Jufa Law Crawler（聚法法规爬取软件）

用于 Windows 桌面环境的法规抓取工具：输入账号、密码、关键词后，自动检索聚法法规并导出 Excel。

## 主要能力
- 桌面 GUI（Tkinter）启动后填写：
  - 账号
  - 密码
  - 关键词（按标题检索 `d:关键词`）
  - 输出目录
- 自动执行：
  - 登录校验
  - 检索分页
  - 详情抓取（含全文提取）
  - Excel 导出
- 当账号配额用尽或详情无权限时：
  - 不中断整批任务
  - 按已抓取部分导出
  - 在 `summary` 中标记原因

## 项目结构
- `main.py`：桌面入口
- `run_cli.py`：CLI 入口（便于自动化和调试）
- `jufa_crawler/client.py`：核心抓取逻辑
- `jufa_crawler/tk_gui.py`：桌面界面
- `jufa_crawler/exporter.py`：Excel 导出
- `tests/`：单元测试与 mock 集成测试

## 依赖安装
```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## 运行方式
### 1) 桌面运行
```powershell
python main.py
```

### 2) 命令行运行
```powershell
python run_cli.py --account 你的账号 --password 你的密码 --keyword 新能源汽车 --output-dir .\output
```

## 打包 EXE
```powershell
build_exe.bat
```

输出路径：
- `dist\JufaLawCrawler\JufaLawCrawler.exe`

## Excel 输出约定
### records 工作表字段
`keyword, law_id, law_uuid, title, public_date, xljb, sxx, unit, area, source_url, full_text, crawl_status, error_message, crawled_at`

### summary 工作表内容
- 命中总数
- 元数据抓取数
- 成功/失败统计
- 配额信息
- 是否完整完成
- 失败分布

## 状态枚举
- `OK`
- `NO_PERMISSION`
- `NO_QUOTA`
- `PARSE_FAIL`
- `NETWORK_FAIL`
