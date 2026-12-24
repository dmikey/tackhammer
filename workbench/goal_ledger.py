import json
import math
import re
import secrets
from copy import deepcopy

_MAX_BLOB = 128 * 1024
_KEYS = {"goal", "server", "tool", "digest", "items", "run", "phase", "refs"}


def _text(value, limit=256):
    if type(value) is not str or not 1 <= len(value) <= limit:
        raise ValueError("invalid text")


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _json_value(value, depth=0):
    kind = type(value)
    if depth > 16:
        raise ValueError("arguments nested too deeply")
    if kind is dict:
        for key, child in value.items():
            if type(key) is not str:
                raise ValueError("argument keys must be strings")
            _json_value(child, depth + 1)
    elif kind is list:
        for child in value:
            _json_value(child, depth + 1)
    elif kind is int and value.bit_length() <= 1024:
        return
    elif kind is float and math.isfinite(value):
        return
    elif kind not in (str, bool, type(None)):
        raise ValueError("invalid JSON argument")


class Plan:
    """The host saves begin() before calling and confirms only after provider readback."""

    def __init__(self, data):
        if type(data) is not dict or data.keys() != _KEYS:
            raise ValueError("invalid snapshot fields")
        for key in ("goal", "server", "tool", "digest"):
            _text(data[key], 4096 if key == "goal" else 512)
        _text(data["run"], 32)
        if not re.fullmatch(r"[0-9a-f]{32}", data["run"]):
            raise ValueError("invalid run ID")
        items, refs, phase = data["items"], data["refs"], data["phase"]
        if type(items) is not list or len(items) > 12 or any(type(x) is not dict for x in items):
            raise ValueError("invalid items")
        if type(refs) is not list or len(refs) > len(items):
            raise ValueError("invalid refs")
        for ref in refs:
            _text(ref)
        if len(set(refs)) != len(refs):
            raise ValueError("duplicate remote ID")
        allowed = ("complete",) if len(refs) == len(items) else ("ready", "uncertain")
        if type(phase) is not str or phase not in allowed:
            raise ValueError("invalid phase")
        _json_value(items)
        if len(json.dumps(items, separators=(",", ":"))) > 64 * 1024:
            raise ValueError("arguments too large")
        self._data = deepcopy(data)

    @classmethod
    def new(cls, goal: str, server: str, tool: str, digest: str, items: list[dict]):
        return cls(dict(goal=goal, server=server, tool=tool, digest=digest,
                        items=items, run=secrets.token_hex(16), refs=[],
                        phase="ready" if items else "complete"))

    @classmethod
    def load(cls, blob: str):
        _text(blob, _MAX_BLOB)
        try:
            return cls(json.loads(blob, object_pairs_hook=_pairs))
        except RecursionError as exc:
            raise ValueError("snapshot nested too deeply") from exc

    def dump(self) -> str:
        return json.dumps(self._data, separators=(",", ":"), allow_nan=False)

    goal = property(lambda self: self._data["goal"])
    server = property(lambda self: self._data["server"])
    tool = property(lambda self: self._data["tool"])
    digest = property(lambda self: self._data["digest"])
    phase = property(lambda self: self._data["phase"])
    index = property(lambda self: len(self._data["refs"]))
    refs = property(lambda self: self._data["refs"].copy())
    items = property(lambda self: deepcopy(self._data["items"]))

    def marker(self, i: int) -> str:
        if type(i) is not int or not 0 <= i < len(self._data["items"]):
            raise ValueError("invalid step index")
        return f"th-{self._data['run']}-{i}"

    def begin(self):
        if self.phase != "ready":
            raise ValueError("only a ready step may begin")
        self._data["phase"] = "uncertain"

    def confirm(self, ref: str):
        """Record the remote ID verified by readback for marker(self.index)."""
        if self.phase != "uncertain":
            raise ValueError("only an uncertain step may be confirmed")
        _text(ref)
        if ref in self._data["refs"]:
            raise ValueError("duplicate remote ID")
        self._data["refs"].append(ref)
        self._data["phase"] = "complete" if self.index == len(self._data["items"]) else "ready"
