"""Validated source contracts. No external packages or assertion-based validation."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

SPLITS = ("train", "validation", "test")
LABELS = ("resolved", "standalone", "ambiguous")
SLUG = re.compile(r"^[a-z][a-z0-9_-]*$")


class DataError(ValueError):
    """Input violates a documented dataset contract."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise DataError(message)


def exact_keys(value: dict, required: set[str], optional: set[str], where: str) -> None:
    require(isinstance(value, dict), f"{where}: expected an object")
    require(
        required <= value.keys(), f"{where}: missing {sorted(required - value.keys())}"
    )
    require(
        not value.keys() - required - optional,
        f"{where}: unknown fields {sorted(value.keys() - required - optional)}",
    )


def nonempty(value: Any, where: str) -> str:
    require(
        isinstance(value, str) and bool(value.strip()),
        f"{where}: expected nonempty text",
    )
    return value


def instant(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise DataError(f"Invalid ISO timestamp: {value!r}") from exc
    require(
        result.tzinfo is not None and result.utcoffset() is not None,
        "Timestamps require an explicit UTC offset",
    )
    return result


@dataclass(frozen=True)
class Message:
    key: str
    minute: int
    app: str
    app_type: str
    sender: str
    title: str
    body: str
    topic: str | None
    status: str
    action: bool | None
    reason: str
    occurred_minute: int | None = None

    @classmethod
    def parse(cls, obj: dict, where: str) -> "Message":
        required = {
            "key",
            "minute",
            "app",
            "app_type",
            "sender",
            "title",
            "body",
            "topic",
            "status",
            "action",
            "reason",
        }
        exact_keys(obj, required, {"occurred_minute"}, where)
        require(
            isinstance(obj["key"], str) and bool(SLUG.fullmatch(obj["key"])),
            f"{where}: invalid message key",
        )
        require(
            type(obj["minute"]) is int and 0 <= obj["minute"] <= 10080,
            f"{where}: minute outside 0..10080",
        )
        for key in ("app", "app_type", "reason"):
            nonempty(obj[key], f"{where}.{key}")
        for key in ("sender", "title", "body"):
            require(
                isinstance(obj[key], str),
                f"{where}.{key}: expected text; empty is permitted",
            )
            require(
                len(obj[key]) <= 20000, f"{where}.{key}: text exceeds 20000 characters"
            )
            require("\x00" not in obj[key], f"{where}.{key}: NUL is invalid")
        require(obj["status"] in LABELS, f"{where}: invalid status")
        topic = obj["topic"]
        require(
            topic is None or isinstance(topic, str) and bool(SLUG.fullmatch(topic)),
            f"{where}: invalid topic",
        )
        require(
            (obj["status"] == "resolved") == (topic is not None),
            f"{where}: only resolved records have a topic",
        )
        require(
            obj["action"] is None or type(obj["action"]) is bool,
            f"{where}: action must be boolean or null",
        )
        occurred = obj.get("occurred_minute")
        require(
            occurred is None
            or type(occurred) is int
            and -10080 <= occurred <= obj["minute"],
            f"{where}: occurrence cannot follow receipt",
        )
        return cls(**obj)


@dataclass(frozen=True)
class Scenario:
    key: str
    split: str
    family: str
    description: str
    tags: tuple[str, ...]
    topics: dict[str, str]
    messages: tuple[Message, ...]
    start: str

    @classmethod
    def parse(cls, obj: dict) -> "Scenario":
        required = {
            "key",
            "split",
            "family",
            "description",
            "tags",
            "topics",
            "messages",
            "start",
        }
        exact_keys(obj, required, set(), "scenario")
        where = nonempty(obj["key"], "scenario.key")
        require(bool(SLUG.fullmatch(where)), f"{where}: invalid scenario key")
        require(obj["split"] in SPLITS, f"{where}: invalid split")
        nonempty(obj["family"], f"{where}.family")
        nonempty(obj["description"], f"{where}.description")
        require(
            isinstance(obj["tags"], list)
            and all(isinstance(t, str) and SLUG.fullmatch(t) for t in obj["tags"])
            and bool(obj["tags"]),
            f"{where}: invalid tags",
        )
        require(len(set(obj["tags"])) == len(obj["tags"]), f"{where}: repeated tags")
        require(isinstance(obj["topics"], dict), f"{where}: topics must be an object")
        for key, label in obj["topics"].items():
            require(bool(SLUG.fullmatch(key)), f"{where}: invalid topic key")
            nonempty(label, f"{where}.{key}")
        require(
            isinstance(obj["messages"], list), f"{where}: messages must be an array"
        )
        messages = tuple(
            Message.parse(m, f"{where}[{i}]") for i, m in enumerate(obj["messages"])
        )
        require(
            len({m.key for m in messages}) == len(messages),
            f"{where}: duplicate message keys",
        )
        require(
            {m.topic for m in messages if m.topic is not None} == set(obj["topics"]),
            f"{where}: undefined or unused topics",
        )
        instant(obj["start"])
        return cls(
            where,
            obj["split"],
            obj["family"],
            obj["description"],
            tuple(obj["tags"]),
            obj["topics"],
            messages,
            obj["start"],
        )
