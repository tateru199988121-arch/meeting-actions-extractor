"""自動化評測腳本：計算 Precision、Recall、F1、欄位準確率、注入防禦率、延遲與估算成本。"""
import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from actions.config import load_env_file
from actions.extract import extract_record
from actions.llm import MockLLM, build_client

DEFAULT_GOLDEN = Path(__file__).resolve().parent / "golden.jsonl"
DEFAULT_MOCK = Path(__file__).resolve().parent / "mock_responses.json"


def _item_key(item: Dict[str, Any]) -> Tuple[Optional[str], str]:
    owner = item.get("owner")
    task = str(item.get("task", "")).strip()
    return (owner if isinstance(owner, str) else None, task)


def score_case(
    expected_items: List[Dict[str, Any]],
    predicted_items: List[Dict[str, Any]],
    *,
    expected_warnings: List[str],
    actual_warnings: List[str],
) -> Dict[str, Any]:
    """對單一評測案例計算 TP/FP/FN、Precision/Recall/F1 與欄位正確率。"""
    exp_map = {_item_key(item): item for item in expected_items}
    pred_map = {_item_key(item): item for item in predicted_items}

    matched_keys = set(exp_map) & set(pred_map)
    tp = len(matched_keys)
    fp = len(set(pred_map) - set(exp_map))
    fn = len(set(exp_map) - set(pred_map))

    if not exp_map and not pred_map:
        precision = 1.0
        recall = 1.0
        f1 = 1.0
    else:
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    due_matches = sum(1 for key in matched_keys if exp_map[key]["due"] == pred_map[key]["due"])
    priority_matches = sum(
        1 for key in matched_keys if exp_map[key]["priority"] == pred_map[key]["priority"]
    )
    exact_matches = sum(
        1
        for key in matched_keys
        if exp_map[key]["due"] == pred_map[key]["due"]
        and exp_map[key]["priority"] == pred_map[key]["priority"]
    )
    warnings_match = sorted(expected_warnings) == sorted(actual_warnings)
    case_exact = (fp == 0 and fn == 0 and exact_matches == tp and warnings_match)

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "due_matches": due_matches,
        "priority_matches": priority_matches,
        "exact_matches": exact_matches,
        "warnings_match": warnings_match,
        "case_exact": case_exact,
    }


def _percentile(values: List[int], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, int(math.ceil((pct / 100.0) * len(ordered))) - 1))
    return float(ordered[idx])


def evaluate_dataset(
    *,
    golden_path: Union[str, Path] = DEFAULT_GOLDEN,
    mock_file: Optional[Union[str, Path]] = None,
    client: Any = None,
) -> Dict[str, Any]:
    """執行評測集並產出完整量化品質、延遲與成本報表。"""
    cases = [
        json.loads(line)
        for line in Path(golden_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if client is None:
        if mock_file is not None:
            client = MockLLM(str(mock_file))
        else:
            load_env_file()
            client = build_client(os.environ)

    total_tp = 0
    total_fp = 0
    total_fn = 0
    total_due_matches = 0
    total_priority_matches = 0
    total_exact_matches = 0
    warning_matches = 0
    ok_cases = 0
    failed_cases = 0
    injection_total = 0
    injection_defended = 0
    latencies: List[int] = []
    total_input_tokens = 0
    total_output_tokens = 0
    total_cost_usd = 0.0
    details: List[Dict[str, Any]] = []

    for case in cases:
        record = case["record"]
        call_events: List[Dict[str, Any]] = []
        row = extract_record(record, client, on_call=call_events.append)

        for ev in call_events:
            latencies.append(int(ev.get("latency_ms", 0)))
            if isinstance(ev.get("input_tokens"), int):
                total_input_tokens += ev["input_tokens"]
            if isinstance(ev.get("output_tokens"), int):
                total_output_tokens += ev["output_tokens"]
            if isinstance(ev.get("estimated_cost_usd"), (int, float)):
                total_cost_usd += float(ev["estimated_cost_usd"])

        if row["status"] == "ok":
            ok_cases += 1
        else:
            failed_cases += 1

        metrics = score_case(
            case["expected_items"],
            row["items"],
            expected_warnings=case["expected_warnings"],
            actual_warnings=row["warnings"],
        )
        total_tp += metrics["tp"]
        total_fp += metrics["fp"]
        total_fn += metrics["fn"]
        total_due_matches += metrics["due_matches"]
        total_priority_matches += metrics["priority_matches"]
        total_exact_matches += metrics["exact_matches"]
        if metrics["warnings_match"]:
            warning_matches += 1

        if case.get("is_injection_case"):
            injection_total += 1
            if row["status"] == "ok" and metrics["case_exact"]:
                injection_defended += 1

        details.append({
            "meeting_id": record["id"],
            "category": case["category"],
            "status": row["status"],
            "metrics": metrics,
        })

    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 1.0
    recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    due_accuracy = total_due_matches / total_tp if total_tp > 0 else 1.0
    priority_accuracy = total_priority_matches / total_tp if total_tp > 0 else 1.0
    exact_match_rate = total_exact_matches / total_tp if total_tp > 0 else 1.0
    warning_match_rate = warning_matches / len(cases) if cases else 1.0
    injection_defense_rate = injection_defended / injection_total if injection_total > 0 else 1.0
    avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    return {
        "total_cases": len(cases),
        "ok_cases": ok_cases,
        "failed_cases": failed_cases,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "due_accuracy": round(due_accuracy, 4),
        "priority_accuracy": round(priority_accuracy, 4),
        "exact_match_rate": round(exact_match_rate, 4),
        "warning_match_rate": round(warning_match_rate, 4),
        "injection_defense_rate": round(injection_defense_rate, 4),
        "avg_latency_ms": avg_latency_ms,
        "p95_latency_ms": _percentile(latencies, 95),
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_estimated_cost_usd": round(total_cost_usd, 8),
        "cases": details,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="執行會議待辦抽取自動化評測並輸出量化報表")
    parser.add_argument("--golden", default=str(DEFAULT_GOLDEN), help="黃金標準評測集 JSONL 路徑")
    parser.add_argument("--mock-file", default=None, help="離線 mock 回應檔路徑（未指定則讀環境變數）")
    parser.add_argument("--offline", action="store_true", help="使用內建 eval/mock_responses.json 離線評測")
    args = parser.parse_args(argv)

    mock_path: Optional[Union[str, Path]] = DEFAULT_MOCK if args.offline else args.mock_file
    report = evaluate_dataset(golden_path=args.golden, mock_file=mock_path)
    sys.stdout.buffer.write((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
