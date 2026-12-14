#!/usr/bin/env python3
"""Codex Stop hook that asks for a Korean rewrite when a final answer drifts into Chinese.

Codex passes the Stop event as JSON on stdin. When the last assistant message has a
run of three or more Han characters outside code and URLs, the hook returns a Stop
"block" decision. Codex then continues the turn and uses the reason as the next
prompt. The hook asks once per turn: it allows the stop when `stop_hook_active` is
true.

It also allows the answer when Han text is probably intended:
- the answer contains Japanese kana,
- the latest user message contains Han text, or
- the latest user message asks about Chinese, Japanese, Hanja or translation.

The latest user message comes from the rollout at `transcript_path`. Current Codex
records it as an `event_msg` `item_completed` item of type `UserMessage`; older
rollouts used an `event_msg` of type `user_message`. Both are read.
"""
import json
import os
import re
import sys

HAN_RUN = re.compile(r"[㐀-䶿一-鿿豈-﫿]{3,}")
KANA = re.compile(r"[぀-ヿ]")
FENCED_CODE = re.compile(r"(```|~~~).*?(?:\1|\Z)", re.S)
INDENTED_CODE = re.compile(r"^(?: {4}|\t).*$", re.M)
INLINE_CODE = re.compile(r"`[^`\n]*`")
URL = re.compile(r"https?://\S+")
HAN_REQUEST = re.compile(
    r"중국어|중문|일본어|일어|한자|한문|번역|chinese|japanese|hanzi|kanji|translat", re.I
)
USER_MARKERS = (b'"UserMessage"', b'"user_message"')
CHUNK_BYTES = 1024 * 1024


def han_runs(text):
    if not isinstance(text, str):
        return []
    text = FENCED_CODE.sub(" ", text)
    text = INDENTED_CODE.sub(" ", text)
    text = INLINE_CODE.sub(" ", text)
    text = URL.sub(" ", text)
    return HAN_RUN.findall(text)


def user_text(item):
    """Return the user-typed text of one rollout line, or None if it is not one."""
    if not isinstance(item, dict) or item.get("type") != "event_msg":
        return None
    payload = item.get("payload")
    if not isinstance(payload, dict):
        return None
    if payload.get("type") == "user_message":
        message = payload.get("message")
        return message if isinstance(message, str) else ""
    inner = payload.get("item")
    if payload.get("type") == "item_completed" and isinstance(inner, dict) and inner.get("type") == "UserMessage":
        parts = inner.get("content")
        if not isinstance(parts, list):
            return ""
        return "\n".join(
            part["text"] for part in parts if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
    return None


def last_user_message(transcript_path):
    """Scan the rollout backwards in chunks and return the latest user message, or ""."""
    if not isinstance(transcript_path, str) or not transcript_path:
        return ""
    try:
        with open(transcript_path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            position = handle.tell()
            carry = b""
            while position > 0:
                step = min(CHUNK_BYTES, position)
                position -= step
                handle.seek(position)
                block = handle.read(step) + carry
                lines = block.split(b"\n")
                carry = lines.pop(0) if position > 0 else b""
                for line in reversed(lines):
                    if not any(marker in line for marker in USER_MARKERS):
                        continue
                    try:
                        text = user_text(json.loads(line.decode("utf-8", errors="replace")))
                    except ValueError:
                        continue
                    if text is not None:
                        return text
    except (OSError, ValueError, TypeError):
        return ""
    return ""


def decide(event):
    if event.get("stop_hook_active"):
        return {}
    answer = event.get("last_assistant_message")
    runs = han_runs(answer)
    if not runs or KANA.search(answer):
        return {}
    user_message = last_user_message(event.get("transcript_path"))
    if han_runs(user_message) or HAN_REQUEST.search(user_message):
        return {}
    sample = ", ".join(dict.fromkeys(runs))[:80]
    reason = (
        f"직전 최종 답변에 중국어 한자 문장이 섞였습니다(예: {sample}). "
        "같은 내용을 한국어로 다시 써서 최종 답변으로 보내세요. "
        "코드, 식별자, 경로, 인용한 원문은 그대로 둡니다."
    )
    return {"decision": "block", "reason": reason}


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
    try:
        event = json.loads(raw) if raw else {}
    except ValueError:
        event = {}
    if not isinstance(event, dict):
        event = {}
    sys.stdout.write(json.dumps(decide(event)))


if __name__ == "__main__":
    main()
