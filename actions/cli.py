"""CLI 入口：解析子指令並接線至核心功能。"""
import argparse
import json
import os
import re
import sys
import tempfile
from contextlib import ExitStack
from datetime import date
from typing import List, Optional

from actions.cache import ResultCache
from actions.config import AppConfig, load_env_file
from actions.diff import diff_results
from actions.extract import run_extract
from actions.io_utils import print_json, read_lines
from actions.llm import ConfigError, build_client
from actions.logging_utils import configure_logging
from actions.report import ReportInputError, build_report, parse_result_lines
from actions.server import create_server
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
    input_path = os.path.realpath(args.input)
    output_path = os.path.realpath(args.out)
    log_path = os.path.realpath(args.log) if args.log is not None else None
    if output_path == input_path or (log_path is not None and log_path in (input_path, output_path)):
        _print_error("--out/--log must not be the input file")
        return 2
    load_env_file()
    try:
        lines = read_lines(args.input)
    except OSError as exc:
        _print_error("cannot read {}: {}".format(args.input, exc))
        return 1
    try:
        config = AppConfig.from_env(os.environ)
        configure_logging(config.log_level)
        client = build_client(os.environ)
    except ConfigError as exc:
        _print_error(str(exc))
        return 4

    validation = validate_lines(lines)
    with ExitStack() as stack:
        usage_log = None
        if args.log is not None:
            try:
                usage_log = stack.enter_context(open(args.log, "w", encoding="utf-8"))
            except OSError as exc:
                _print_error("cannot write {}: {}".format(args.log, exc))
                return 1

        def on_call(event):
            # run_extract 的鎖同時保護計數與這個回呼的寫入、flush。
            if usage_log is not None:
                usage_log.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
                usage_log.flush()

        cache = None if args.no_cache else ResultCache(
            config.cache_dir, ttl_seconds=config.cache_ttl_seconds
        )
        rows, llm_calls = run_extract(validation.valid_records, client, workers=args.workers,
                                     cache=cache, on_call=on_call)
    temporary_path = None
    try:
        output_path = os.path.abspath(args.out)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", delete=False,
            dir=os.path.dirname(output_path), prefix=".actions-extract-", suffix=".tmp",
        ) as output:
            temporary_path = output.name
            for row in rows:
                output.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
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
                "skipped_invalid": len(validation.summary["invalid"]), "llm_calls": llm_calls})
    return 3 if failed else 0


def _print_error(message: str) -> None:
    print("error: " + message.replace("\r", " ").replace("\n", " "), file=sys.stderr)


def _run_report(args: argparse.Namespace) -> int:
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", args.today) is None:
            raise ValueError("invalid date format")
        today = date.fromisoformat(args.today)
    except ValueError:
        _print_error("--today must be YYYY-MM-DD: {}".format(args.today))
        return 2
    try:
        lines = read_lines(args.input)
    except OSError as exc:
        _print_error("cannot read {}: {}".format(args.input, exc))
        return 1
    try:
        rows = parse_result_lines(lines)
    except ReportInputError as exc:
        _print_error("line {}: {}".format(exc.line_no, exc.reason))
        return 2
    print_json(build_report(rows, today))
    return 0


def _run_diff(args: argparse.Namespace) -> int:
    inputs = []
    for path in (args.old, args.new):
        try:
            lines = read_lines(path)
        except OSError as exc:
            _print_error("cannot read {}: {}".format(path, exc))
            return 1
        try:
            inputs.append(parse_result_lines(lines, require_diff_fields=True))
        except ReportInputError as exc:
            _print_error("{} line {}: {}".format(path, exc.line_no, exc.reason))
            return 2
    result = diff_results(inputs[0], inputs[1])
    print_json(result)
    return 5 if result["added"] or result["removed"] else 0


def _run_serve(args: argparse.Namespace) -> int:
    load_env_file()
    try:
        config = AppConfig.from_env(os.environ)
        configure_logging(config.log_level)
        client = build_client(os.environ)
    except ConfigError as exc:
        _print_error(str(exc))
        return 4

    api_token = args.api_token if args.api_token is not None else config.api_token
    max_concurrency = (
        args.max_concurrency if args.max_concurrency is not None else config.max_concurrency
    )
    rate_limit = args.rate_limit if args.rate_limit is not None else config.rate_limit_per_minute
    if max_concurrency < 1:
        _print_error("--max-concurrency must be at least 1")
        return 2
    if rate_limit < 1:
        _print_error("--rate-limit must be at least 1")
        return 2

    cache = None if args.no_cache else ResultCache(
        config.cache_dir, ttl_seconds=config.cache_ttl_seconds
    )

    with ExitStack() as stack:
        usage_log = None
        if args.log is not None:
            try:
                usage_log = stack.enter_context(open(args.log, "a", encoding="utf-8"))
            except OSError as exc:
                _print_error("cannot write {}: {}".format(args.log, exc))
                return 1

        def on_call(event):
            if usage_log is not None:
                usage_log.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
                usage_log.flush()

        try:
            server = create_server(
                args.host,
                args.port,
                client,
                api_token=api_token,
                rate_limit_per_minute=rate_limit,
                max_concurrency=max_concurrency,
                allowed_origins=config.allowed_origins,
                cache=cache,
                on_call=on_call if usage_log is not None else None,
            )
        except OSError as exc:
            _print_error("cannot bind {}:{}: {}".format(args.host, args.port, exc))
            return 1
        try:
            print(
                "serving on http://{}:{}".format(args.host, server.server_address[1]),
                file=sys.stderr,
            )
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m actions")
    commands = parser.add_subparsers(dest="command", required=True)

    validate_parser = commands.add_parser("validate", help="驗證 JSONL 會議紀錄")
    validate_parser.add_argument("input", help="輸入 JSONL 檔案")
    validate_parser.set_defaults(handler=_run_validate)

    extract_parser = commands.add_parser("extract", help="使用 LLM 抽取有效會議的待辦事項")
    extract_parser.add_argument("input", help="輸入 JSONL 檔案")
    extract_parser.add_argument("--out", required=True, help="輸出 JSONL 檔案")
    extract_parser.add_argument("--workers", type=int, default=1, help="並行數（1–8）")
    extract_parser.add_argument("--no-cache", action="store_true", help="停用結果快取")
    extract_parser.add_argument("--log", help="LLM 呼叫紀錄 JSONL 檔案")
    extract_parser.set_defaults(handler=_run_extract)

    report_parser = commands.add_parser("report", help="依負責人統計待辦事項")
    report_parser.add_argument("input", help="擷取結果 JSONL 檔案")
    report_parser.add_argument("--today", required=True, help="統計基準日期 YYYY-MM-DD")
    report_parser.set_defaults(handler=_run_report)

    diff_parser = commands.add_parser("diff", help="比對兩個擷取結果 JSONL 檔案")
    diff_parser.add_argument("old", help="舊結果 JSONL 檔案")
    diff_parser.add_argument("new", help="新結果 JSONL 檔案")
    diff_parser.set_defaults(handler=_run_diff)

    serve_parser = commands.add_parser("serve", help="啟動 HTTP API")
    serve_parser.add_argument("--host", default="127.0.0.1", help="監聽位址（預設 127.0.0.1）")
    serve_parser.add_argument("--port", required=True, type=int, help="監聽連接埠（0–65535）")
    serve_parser.add_argument("--no-cache", action="store_true", help="停用結果快取")
    serve_parser.add_argument("--log", help="LLM 呼叫紀錄 JSONL 檔案")
    serve_parser.add_argument("--api-token", help="可選 Bearer API Token（覆蓋 ACTIONS_API_TOKEN）")
    serve_parser.add_argument("--max-concurrency", type=int, help="最大同時處理抽取數（預設 8）")
    serve_parser.add_argument("--rate-limit", type=int, help="每來源每分鐘最大請求數（預設 60）")
    serve_parser.set_defaults(handler=_run_serve)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()

    args = parser.parse_args(argv)
    if args.command == "extract" and not 1 <= args.workers <= 8:
        _print_error("--workers must be between 1 and 8")
        return 2
    if args.command == "serve" and not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    try:
        return args.handler(args)
    except Exception as exc:
        _print_error(str(exc) or type(exc).__name__)
        return 1
