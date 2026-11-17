"""CLI 入口：解析子指令並接線至核心功能。"""
import argparse
import sys
from typing import List, Optional

from actions.io_utils import print_json, read_lines
from actions.validate import validate_lines


def _run_validate(args: argparse.Namespace) -> int:
    try:
        lines = read_lines(args.input)
    except OSError as exc:
        message = "error: cannot read {}: {}".format(args.input, exc)
        print(message.replace("\r", " ").replace("\n", " "), file=sys.stderr)
        return 1

    result = validate_lines(lines)
    print_json(result.summary)
    return 2 if result.summary["invalid"] else 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="CMD")
    commands = parser.add_subparsers(dest="command", required=True)

    validate_parser = commands.add_parser("validate", help="驗證 JSONL 會議紀錄")
    validate_parser.add_argument("input", help="輸入 JSONL 檔案")
    validate_parser.set_defaults(handler=_run_validate)

    # 後續 extract、report、serve 可在此註冊各自的 parser 與 handler。
    args = parser.parse_args(argv)
    return args.handler(args)
