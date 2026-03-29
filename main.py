"""Desktop entrypoint."""

from jufa_crawler.tk_gui import launch


def main() -> int:
    launch()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
