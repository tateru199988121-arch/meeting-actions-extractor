"""功能 1：CMD validate <input.jsonl>"""
import json

import pytest

from conftest import MEETINGS, good, run_cli, stdout_json, write_jsonl
from actions.validate import validate_lines, validate_record


# ---------- validate_record：單筆欄位規則 ----------

def test_valid_record_has_no_errors():
    assert validate_record(good()) == []


def test_extra_fields_ignored():
    assert validate_record(good(location="台北")) == []


@pytest.mark.parametrize("value", [[1, 2], "str", 3, None, True])
def test_non_object_is_invalid_json(value):
    assert validate_record(value) == ["INVALID_JSON"]


def test_missing_fields_listed_in_field_order():
    assert validate_record({"title": "x"}) == [
        "MISSING_FIELD:id", "MISSING_FIELD:date", "MISSING_FIELD:attendees", "MISSING_FIELD:notes"]


@pytest.mark.parametrize("bad_id", ["M1000", "m001", "M01", "M0011", "M001\n", 27, None, True, "Ｍ001", "M٠٠١"])
def test_bad_id_is_type_error(bad_id):
    assert validate_record(good(id=bad_id)) == ["TYPE_ERROR:id"]


@pytest.mark.parametrize("value,expected", [
    ("2026/11/06", ["INVALID_DATE"]),
    ("2026-02-30", ["INVALID_DATE"]),
    ("2026-02-29", ["INVALID_DATE"]),
    ("2026-1-05", ["INVALID_DATE"]),
    ("", ["INVALID_DATE"]),
    (20261106, ["TYPE_ERROR:date"]),
    (None, ["TYPE_ERROR:date"]),
])
def test_bad_date(value, expected):
    assert validate_record(good(date=value)) == expected


def test_leap_day_valid():
    assert validate_record(good(date="2028-02-29")) == []


@pytest.mark.parametrize("title,ok", [("a" * 80, True), ("a" * 81, False), ("  " + "a" * 80 + "  ", True),
                                      ("   ", False), (12345, False), (None, False), ({"a": 1}, False)])
def test_title_bounds(title, ok):
    assert validate_record(good(title=title)) == ([] if ok else ["TYPE_ERROR:title"])


@pytest.mark.parametrize("notes,expected", [
    ("字" * 2000, []),
    ("字" * 2001, ["TYPE_ERROR:notes"]),
    ("   ", ["EMPTY_NOTES"]),
    ("", ["EMPTY_NOTES"]),
    (None, ["TYPE_ERROR:notes"]),
    (False, ["TYPE_ERROR:notes"]),
])
def test_notes_bounds(notes, expected):
    assert validate_record(good(notes=notes)) == expected


@pytest.mark.parametrize("attendees,expected", [
    ([], ["EMPTY_ATTENDEES"]),
    ("王小明, 李佳穎", ["TYPE_ERROR:attendees"]),
    (["王小明", 3], ["TYPE_ERROR:attendees"]),
    (["王小明", "  "], ["TYPE_ERROR:attendees"]),
    (["王小明", ""], ["TYPE_ERROR:attendees"]),
    (None, ["TYPE_ERROR:attendees"]),
    (["周子涵", "吳建宏", "周子涵"], ["DUPLICATE_ATTENDEE"]),
    (["周子涵", " 周子涵 "], ["DUPLICATE_ATTENDEE"]),
])
def test_attendees(attendees, expected):
    assert validate_record(good(attendees=attendees)) == expected


def test_multiple_errors_in_table_order():
    rec = {"id": 5, "date": "2026-13-01", "title": "x", "attendees": [], "notes": " "}
    assert validate_record(rec) == ["TYPE_ERROR:id", "INVALID_DATE", "EMPTY_NOTES", "EMPTY_ATTENDEES"]


# ---------- validate_lines：整檔、行號、重複 id ----------

def lines_of(*rows):
    return [r if (r is None or isinstance(r, str)) else json.dumps(r, ensure_ascii=False) for r in rows]


def test_blank_lines_skipped_but_counted():
    res = validate_lines(lines_of(good(), "", "   ", "{bad"))
    assert res.summary == {"total": 2, "valid": 1,
                           "invalid": [{"line": 4, "id": None, "errors": ["INVALID_JSON"]}]}
    assert [r["id"] for r in res.valid_records] == ["M001"]


@pytest.mark.parametrize("line", ['{"id": NaN, "date": "2026-11-02"}', '{"id": Infinity}', '{"id": -Infinity}',
                                  '{"id": 1e400, "date": "2026-11-02"}'])
def test_nan_infinity_is_invalid_json(line):
    res = validate_lines([line])
    assert res.summary["invalid"] == [{"line": 1, "id": None, "errors": ["INVALID_JSON"]}]


def test_undecodable_line_is_invalid_json():
    res = validate_lines([None])
    assert res.summary["invalid"] == [{"line": 1, "id": None, "errors": ["INVALID_JSON"]}]


def test_duplicate_id_keeps_first_valid():
    res = validate_lines(lines_of(good(), good(), good()))
    assert res.summary["valid"] == 1
    assert res.summary["invalid"] == [
        {"line": 2, "id": "M001", "errors": ["DUPLICATE_ID"]},
        {"line": 3, "id": "M001", "errors": ["DUPLICATE_ID"]},
    ]


def test_duplicate_of_invalid_record_is_valid():
    res = validate_lines(lines_of(good(notes=" "), good()))
    assert res.summary["valid"] == 1
    assert res.summary["invalid"] == [{"line": 1, "id": "M001", "errors": ["EMPTY_NOTES"]}]
    assert res.valid_records[0]["notes"] == good()["notes"]


def test_id_null_when_missing_and_raw_when_wrong_type():
    res = validate_lines(lines_of({"date": "2026-11-02"}, good(id=27)))
    assert res.summary["invalid"][0]["id"] is None
    assert res.summary["invalid"][1] == {"line": 2, "id": 27, "errors": ["TYPE_ERROR:id"]}


# ---------- CLI ----------

EXPECTED_MEETINGS_INVALID = [
    {"line": 8, "id": "M003", "errors": ["DUPLICATE_ID"]},
    {"line": 9, "id": "M009", "errors": ["MISSING_FIELD:notes"]},
    {"line": 10, "id": "M010", "errors": ["TYPE_ERROR:attendees"]},
    {"line": 11, "id": "M011", "errors": ["INVALID_DATE"]},
    {"line": 12, "id": "M012", "errors": ["EMPTY_NOTES"]},
    {"line": 15, "id": "M015", "errors": ["TYPE_ERROR:title"]},
    {"line": 16, "id": None, "errors": ["INVALID_JSON"]},
    {"line": 19, "id": "M019", "errors": ["INVALID_DATE"]},
    {"line": 20, "id": "M020", "errors": ["MISSING_FIELD:attendees"]},
    {"line": 23, "id": "M023", "errors": ["EMPTY_ATTENDEES"]},
    {"line": 24, "id": "M024", "errors": ["DUPLICATE_ATTENDEE"]},
    {"line": 27, "id": 27, "errors": ["TYPE_ERROR:id"]},
    {"line": 28, "id": "M013", "errors": ["DUPLICATE_ID"]},
]


def test_cli_meetings_jsonl():
    before = MEETINGS.read_bytes()
    p = run_cli("validate", MEETINGS)
    assert p.returncode == 2
    assert stdout_json(p) == {"total": 28, "valid": 15, "invalid": EXPECTED_MEETINGS_INVALID}
    assert MEETINGS.read_bytes() == before, "輸入檔不得被修改"


def test_cli_all_valid_exit_0(tmp_path):
    f = write_jsonl(tmp_path / "a.jsonl", [good(), good(id="M002")])
    p = run_cli("validate", f)
    assert p.returncode == 0
    assert stdout_json(p) == {"total": 2, "valid": 2, "invalid": []}


def test_cli_missing_file_exit_1(tmp_path):
    p = run_cli("validate", tmp_path / "nope.jsonl")
    assert p.returncode == 1
    assert p.stdout == b""
    assert p.stderr.strip() != b""
    assert b"Traceback" not in p.stderr


def test_cli_directory_exit_1(tmp_path):
    p = run_cli("validate", tmp_path)
    assert p.returncode == 1 and p.stdout == b"" and b"Traceback" not in p.stderr


@pytest.mark.parametrize("content", [b"", b"\n\n  \n"])
def test_cli_empty_or_blank_file(tmp_path, content):
    f = tmp_path / "e.jsonl"
    f.write_bytes(content)
    p = run_cli("validate", f)
    assert p.returncode == 0
    assert stdout_json(p) == {"total": 0, "valid": 0, "invalid": []}


def test_cli_non_utf8_and_no_trailing_newline(tmp_path):
    f = tmp_path / "b.jsonl"
    f.write_bytes(json.dumps(good(), ensure_ascii=False).encode() + b"\n" + "{\"id\": \"M002\"}".encode("big5") + b"\xff\xfe\n"
                  + json.dumps(good(id="M003"), ensure_ascii=False).encode())
    p = run_cli("validate", f)
    assert p.returncode == 2
    out = stdout_json(p)
    assert out["total"] == 3 and out["valid"] == 2
    assert out["invalid"] == [{"line": 2, "id": None, "errors": ["INVALID_JSON"]}]


def test_cli_utf8_bom_first_line(tmp_path):
    f = tmp_path / "bom.jsonl"
    f.write_bytes(b"\xef\xbb\xbf" + json.dumps(good(), ensure_ascii=False).encode() + b"\n")
    p = run_cli("validate", f)
    assert p.returncode == 0 and stdout_json(p)["valid"] == 1


def test_cli_huge_line(tmp_path):
    f = write_jsonl(tmp_path / "h.jsonl", [good(notes="字" * 600_000)])
    p = run_cli("validate", f)
    assert p.returncode == 2
    assert stdout_json(p)["invalid"] == [{"line": 1, "id": "M001", "errors": ["TYPE_ERROR:notes"]}]
