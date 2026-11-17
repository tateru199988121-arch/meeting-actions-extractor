"""每個 key 一個 JSON 檔案；快取損壞或無法存取時不影響抽取。"""
import json
import os
import sys
import tempfile
from typing import Any, Dict, Optional

from actions.io_utils import loads_strict


class ResultCache:
    def __init__(self, directory):
        self.directory = os.fspath(directory)

    @staticmethod
    def _warn(message: str) -> None:
        print("warning: cache " + message.replace("\r", " ").replace("\n", " "),
              file=sys.stderr)

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        path = os.path.join(self.directory, key + ".json")
        try:
            with open(path, encoding="utf-8") as source:
                row = loads_strict(source.read())
            if not isinstance(row, dict):
                raise ValueError("cached result must be an object")
            if not {"meeting_id", "status", "items", "warnings", "error"} <= row.keys():
                raise ValueError("cached result is missing required fields")
            return row
        except FileNotFoundError:
            return None
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            self._warn("cannot read {}: {}".format(path, exc))
            return None

    def put(self, key: str, row: Dict[str, Any]) -> None:
        path = os.path.join(self.directory, key + ".json")
        temporary_path = None
        try:
            os.makedirs(self.directory, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", delete=False,
                dir=self.directory, prefix=".actions-cache-", suffix=".tmp",
            ) as output:
                temporary_path = output.name
                json.dump(row, output, ensure_ascii=False, allow_nan=False)
                output.write("\n")
            os.replace(temporary_path, path)
        except (OSError, ValueError, TypeError, UnicodeError, RecursionError) as exc:
            self._warn("cannot write {}: {}".format(path, exc))
        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    self._warn("cannot remove {}: {}".format(temporary_path, exc))
