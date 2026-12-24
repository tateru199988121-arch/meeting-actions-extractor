"""MA-01 測試：LLM 回傳 token 用量與模型資訊，於 --log 寫入 token 數與估算成本。"""
import json
import sys
from types import SimpleNamespace

from conftest import MEETINGS, ROOT, good, run_cli

MOCK_ENV = {"ACTIONS_LLM": "mock", "ACTIONS_MOCK_FILE": str(ROOT / "mock" / "mock-llm.json")}


def test_llm_response_preserves_str_compatibility_and_usage_fields():
    """需求推導：complete() 回傳結構體須包含 text、input_tokens、output_tokens、model，
    同時維持與既有字串介面（== str、isinstance(..., str)）完全相容。
    """
    from actions.llm import LLMResponse

    resp = LLMResponse('{"items": []}', input_tokens=150, output_tokens=30, model="claude-haiku-4-5")
    assert isinstance(resp, str)
    assert resp == '{"items": []}'
    assert resp.text == '{"items": []}'
    assert resp.input_tokens == 150
    assert resp.output_tokens == 30
    assert resp.model == "claude-haiku-4-5"


def test_anthropic_llm_extracts_usage_tokens_and_model(monkeypatch):
    """需求推導：AnthropicLLM.complete() 不得丟棄 response.usage，
    須正確取出 input_tokens、output_tokens 與實際 model 名稱。
    """
    from actions.llm import AnthropicLLM

    captured_create = {}

    class FakeMessages:
        def create(self, **kwargs):
            captured_create.update(kwargs)
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text='{"items": []}')],
                usage=SimpleNamespace(input_tokens=320, output_tokens=64),
                model="claude-3-5-haiku-20241022",
            )

    class FakeAnthropic:
        def __init__(self, **kwargs):
            self.messages = FakeMessages()

    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=FakeAnthropic))
    client = AnthropicLLM("sk-dummy", "claude-3-5-haiku-20241022", max_tokens=1500)
    result = client.complete("M001", "sys", "usr")
    assert captured_create["max_tokens"] == 1500
    assert result == '{"items": []}'
    assert result.text == '{"items": []}'
    assert result.input_tokens == 320
    assert result.output_tokens == 64
    assert result.model == "claude-3-5-haiku-20241022"


def test_openai_llm_extracts_usage_tokens_and_model(monkeypatch):
    """需求推導：OpenAILLM.complete() 不得丟棄 response.usage，
    須將 prompt_tokens/completion_tokens 正規化為 input_tokens/output_tokens 並記錄 model。
    """
    from actions.llm import OpenAILLM

    class FakeCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"items": []}'))],
                usage=SimpleNamespace(prompt_tokens=410, completion_tokens=90),
                model="gpt-4o-mini-2024-07-18",
            )

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    client = OpenAILLM("sk-dummy", "gpt-4o-mini")
    result = client.complete("M001", "sys", "usr")
    assert result == '{"items": []}'
    assert result.input_tokens == 410
    assert result.output_tokens == 90
    assert result.model == "gpt-4o-mini-2024-07-18"


def test_extract_usage_event_records_tokens_and_estimated_cost():
    """需求推導：extract_record 的 on_call 事件須包含 model、input_tokens、output_tokens 與
    estimated_cost_usd；給定 input=$1/1M、output=$5/1M 與 (120, 45) tokens，
    預期成本為 (120*1.0 + 45*5.0) / 1_000_000 = 0.000345 USD。
    """
    from actions.extract import extract_record
    from actions.llm import LLMResponse, estimate_cost_usd

    assert estimate_cost_usd("custom-model", 120, 45, input_rate_per_1m=1.0, output_rate_per_1m=5.0) == 0.000345

    class UsageFakeLLM:
        input_cost_per_1m = 1.0
        output_cost_per_1m = 5.0

        def complete(self, meeting_id, system, user):
            payload = json.dumps({
                "items": [{
                    "owner": "李佳穎",
                    "task": "交付切版",
                    "due": "2026-11-06",
                    "priority": "medium",
                    "evidence": "李佳穎負責在 11/06 前交付切版",
                    "due_text": "11/06 前",
                }]
            }, ensure_ascii=False)
            return LLMResponse(payload, input_tokens=120, output_tokens=45, model="custom-model")

    events = []
    row = extract_record(good(), UsageFakeLLM(), on_call=events.append)
    assert row["status"] == "ok"
    assert len(events) == 1
    ev = events[0]
    assert ev["model"] == "custom-model"
    assert ev["input_tokens"] == 120
    assert ev["output_tokens"] == 45
    assert ev["estimated_cost_usd"] == 0.000345


def test_cli_usage_log_includes_token_and_cost_fields(tmp_path):
    """需求推導：CLI extract --log 寫出的 JSONL 每筆呼叫紀錄須具備
    model、input_tokens、output_tokens、estimated_cost_usd 欄位（與 README 宣稱一致）。
    """
    log = tmp_path / "usage.jsonl"
    proc = run_cli(
        "extract", MEETINGS, "--out", tmp_path / "out.jsonl", "--log", log, "--no-cache",
        env_extra=MOCK_ENV,
    )
    assert proc.returncode == 3
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 19
    for row in rows:
        assert {"model", "input_tokens", "output_tokens", "estimated_cost_usd"} <= set(row)
        assert row["model"] == "mock"
        assert isinstance(row["input_tokens"], int) and row["input_tokens"] >= 0
        assert isinstance(row["output_tokens"], int) and row["output_tokens"] >= 0
        assert row["estimated_cost_usd"] == 0.0
