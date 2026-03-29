"""CLI entrypoint for non-GUI validation and automation."""

from __future__ import annotations

import argparse
import os
import sys

from jufa_crawler.client import JufaCrawlerClient
from jufa_crawler.exporter import export_outcome_to_excel
from jufa_crawler.models import CrawlConfig


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run jufa crawler from command line.")
    parser.add_argument("--account", required=True, help="Login account")
    parser.add_argument("--password", required=True, help="Login password")
    parser.add_argument("--keyword", required=True, help="Search keyword")
    parser.add_argument("--output-dir", required=True, help="Output folder for excel")
    parser.add_argument("--max-pages", type=int, default=0, help="0 means unlimited")
    parser.add_argument(
        "--request-interval-ms",
        type=int,
        default=500,
        help="Request interval in milliseconds",
    )
    parser.add_argument(
        "--disable-browser-fallback",
        action="store_true",
        help="Disable playwright fallback",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    os.makedirs(args.output_dir, exist_ok=True)

    config = CrawlConfig(
        account=args.account,
        password=args.password,
        keyword=args.keyword,
        output_dir=args.output_dir,
        max_pages=args.max_pages if args.max_pages > 0 else None,
        request_interval_ms=args.request_interval_ms,
        enable_browser_fallback=not args.disable_browser_fallback,
    )

    def log_line(line: str) -> None:
        print(line)

    def progress(current: int, total: int) -> None:
        if total <= 0:
            return
        percent = int((current / total) * 100)
        print(f"PROGRESS {current}/{total} ({percent}%)")

    client = JufaCrawlerClient(log_callback=log_line, progress_callback=progress)
    outcome = client.run(config)
    output_path = export_outcome_to_excel(outcome, args.output_dir)

    print("OUTPUT", output_path)
    print("SUMMARY", outcome.summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
