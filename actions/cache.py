"""每個 key 一個 JSON 檔案；支援版本與 TTL 過期機制，快取損壞或無法存取時不影響抽取。"""
import json
import os
import tempfile
import time
from typing import Any, Callable, Dict, Optional, Union

from actions.io_utils import loads_strict
from actions.logging_utils import get_logger

_LOGGER = get_logger("actions.cache")
_REQUIRED_ROW_KEYS = frozenset({"meeting_id", "status", "items", "warnings", "error"})
CACHE_VERSION = 2


class ResultCache:
    def __init__(
        self,
        directory: Union[str, os.PathLike[str]],
        *,
        ttl_seconds: Optional[int] = 86400,
        time_fn: Callable[[], float] = time.time,
    ) -> None:
        self.directory = os.fspath(directory)
        self.ttl_seconds = ttl_seconds
        self._time_fn = time_fn

    @staticmethod
    def _warn(message: str) -> None:
        _LOGGER.warning("cache %s", message, extra={"event": "cache_warning"})

    def _is_expired(self, cached_at: float) -> bool:
        if self.ttl_seconds is None or self.ttl_seconds <= 0:
            return False
        return (self._time_fn() - cached_at) > self.ttl_seconds

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        path = os.path.join(self.directory, key + ".json")
        try:
            with open(path, encoding="utf-8") as source:
                raw = loads_strict(source.read())
            if not isinstance(raw, dict):
                raise ValueError("cached result must be an object")

            if "_cache_version" in raw:
                if raw.get("_cache_version") != CACHE_VERSION:
                    return None
                cached_at = raw.get("_cached_at")
                if not isinstance(cached_at, (int, float)) or isinstance(cached_at, bool):
                    raise ValueError("cached timestamp is invalid")
                if self._is_expired(float(cached_at)):
                    return None
                row = raw.get("row")
            else:
                if self._is_expired(os.path.getmtime(path)):
                    return None
                row = raw

            if not isinstance(row, dict):
                raise ValueError("cached result must be an object")
            if not _REQUIRED_ROW_KEYS <= row.keys():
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
        envelope = {
            "_cache_version": CACHE_VERSION,
            "_cached_at": self._time_fn(),
            "row": row,
        }
        try:
            os.makedirs(self.directory, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                delete=False,
                dir=self.directory,
                prefix=".actions-cache-",
                suffix=".tmp",
            ) as output:
                temporary_path = output.name
                json.dump(envelope, output, ensure_ascii=False, allow_nan=False)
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
