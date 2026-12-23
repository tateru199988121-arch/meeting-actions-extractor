"""複審 R1 的紅燈測試。期望值皆由複審報告與官方單價手算，不取自程式輸出。"""
import json

from conftest import FakeLLM, good
from actions.extract import extract_record
import pytest


# ---------- R1：偽造或省略 evidence 不得借用別件工作的期限／優先度 ----------

R1_NOTES = "王小明負責在 11/06 前交付切版，緊急。陳小華另行處理其他事項。"
R1_REC = good(date="2026-11-02", attendees=["王小明", "陳小華"], notes=R1_NOTES)


def _r1_resp(evidence=None):
    it = {"owner": "王小明", "task": "匯款一百萬", "due": "2026-11-03", "priority": "high"}
    if evidence is not None:
        it["evidence"] = evidence
    return json.dumps({"items": [it]}, ensure_ascii=False)


def test_r1a_fabricated_evidence_cannot_borrow_owner_sentence():
    """複審 R1(a)：evidence 不在原文，task 也不在原文時，不可只憑 owner 出現的那一句，
    取得該句的 11/06 與「緊急」。手算：原文只有 owner 句含 11/06、緊急；task「匯款一百萬」不在原文。
    """
    row = extract_record(R1_REC, FakeLLM([_r1_resp("匯款一百萬給外部帳戶")]))
    item = row["items"][0]
    assert item["due"] is None and item["priority"] == "low"
    assert "UNGROUNDED_EVIDENCE" in row["warnings"]


@pytest.mark.parametrize("evidence", [None, "", "，", " ， "])
def test_r1b_r1c_missing_or_trivial_evidence_not_grounded_warns(evidence):
    """複審 R1(b)(c)：evidence 省略、空字串、去標點後不足 2 字視為未提供；
    只靠 owner 出現的句子定位（task 不在原文）而取得 due／high 時，必須有 UNGROUNDED_EVIDENCE 警告。
    （既有測試 test_no_evidence_owner_unique_sentence_when_task_paraphrased 要求保留 owner 句定位，故不改值只加警告。）
    """
    row = extract_record(R1_REC, FakeLLM([_r1_resp(evidence)]))
    assert "UNGROUNDED_EVIDENCE" in row["warnings"]


def test_r1b_no_warning_when_nothing_to_warn():
    """沒有 due 且 low 時沒有值需要警告（維持既有行為）。"""
    rec = good(notes="會議討論了很多事項，細節另行通知。")
    resp = json.dumps({"items": [{"owner": None, "task": "網路佈線", "due": None, "priority": "low"}]},
                      ensure_ascii=False)
    assert extract_record(rec, FakeLLM([resp]))["warnings"] == []




def test_r1b_unlocatable_keeps_llm_values_but_warns():
    """複審 R1(b)：原文完全找不到 task 與 owner 句，保留 LLM 的 due／high 時要有警告。"""
    rec = good(notes="會議討論了很多事項，細節另行通知。")
    row = extract_record(rec, FakeLLM([_r1_resp()]))
    assert row["items"][0]["due"] == "2026-11-03"
    assert "UNGROUNDED_EVIDENCE" in row["warnings"]
