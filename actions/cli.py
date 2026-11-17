"""CLI 入口：解析子指令並接線至核心功能。"""
import argparse
import json
import os
import sys
import tempfile
from typing import List, Optional

from dotenv import load_dotenv

from actions.extract import extract_record
from actions.io_utils import print_json, read_lines
from actions.llm import ConfigError, build_client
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


def _run_extract(args: argparse.Namespace) -> int:
    load_dotenv(os.path.join(os.getcwd(), ".env"), override=False)
    try:
        lines = read_lines(args.input)
    except OSError as exc:
        _print_error("cannot read {}: {}".format(args.input, exc))
        return 1
    try:
        client = build_client(os.environ)
    except ConfigError as exc:
        _print_error("{}; set LLM_API_KEY and LLM_MODEL, or use ACTIONS_LLM=mock".format(exc))
        return 4

    validation = validate_lines(lines)
    rows = [extract_record(record, client) for record in validation.valid_records]
    temporary_path = None
    try:
        output_path = os.path.abspath(args.out)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", delete=False,
            dir=os.path.dirname(output_path), prefix=".actions-extract-", suffix=".tmp",
        ) as output:
            temporary_path = output.name
            for row in rows:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.replace(temporary_path, output_path)
    except (OSError, UnicodeError) as exc:
        _print_error("cannot write {}: {}".format(args.out, exc))
        return 1
    finally:
        if temporary_path is not None and os.path.exists(temporary_path):
            try:
                os.unlink(temporary_path)
            except OSError:
                pass

    failed = sum(row["status"] == "failed" for row in rows)
    print_json({"processed": len(rows), "ok": len(rows) - failed, "failed": failed,
                "skipped_invalid": len(validation.summary["invalid"])})
    return 3 if failed else 0


def _print_error(message: str) -> None:
    print("error: " + message.replace("\r", " ").replace("\n", " "), file=sys.stderr)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="CMD")
    commands = parser.add_subparsers(dest="command", required=True)

    validate_parser = commands.add_parser("validate", help="驗證 JSONL 會議紀錄")
    validate_parser.add_argument("input", help="輸入 JSONL 檔案")
    validate_parser.set_defaults(handler=_run_validate)

    extract_parser = commands.add_parser("extract", help="使用 LLM 抽取有效會議的待辦事項")
    extract_parser.add_argument("input", help="輸入 JSONL 檔案")
    extract_parser.add_argument("--out", required=True, help="輸出 JSONL 檔案")
    extract_parser.set_defaults(handler=_run_extract)

    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except Exception as exc:
        _print_error(str(exc) or type(exc).__name__)
        return 1
