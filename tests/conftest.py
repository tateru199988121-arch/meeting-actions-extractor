"""共用工具：用子行程跑 CLI，保證 stdout 只有 JSON。"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MEETINGS = ROOT / "meetings.jsonl"


def run_cli(*args, env_extra=None, cwd=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("LLM_") and not k.startswith("ACTIONS_")}
    env["PYTHONPATH"] = str(ROOT)
    # 每次呼叫各用一個新的快取目錄，避免測試之間互相命中快取（B2）
    import tempfile
    env["ACTIONS_CACHE_DIR"] = tempfile.mkdtemp(prefix="actions-cache-")
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-m", "actions", *[str(a) for a in args]],
        capture_output=True, env=env, cwd=cwd or ROOT, timeout=60,
    )


def stdout_json(proc):
    text = proc.stdout.decode("utf-8")
    assert "\\u" not in text, "中文不得轉成 \\uXXXX"
    return json.loads(text)


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(r if isinstance(r, str) else json.dumps(r, ensure_ascii=False))
            f.write("\n")
    return path


def good(**over):
    rec = {"id": "M001", "date": "2026-11-02", "title": "週會",
           "attendees": ["王小明", "李佳穎"], "notes": "李佳穎負責在 11/06 前交付切版。"}
    rec.update(over)
    return rec


class FakeLLM:
    """依序回傳預先準備的字串；字串是 Exception 時就丟出。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, meeting_id, system, user):
        self.calls.append((meeting_id, system, user))
        from actions.llm import LLMError
        if not self.responses:
            raise LLMError("no more fake responses")
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def fake_llm():
    return FakeLLM
