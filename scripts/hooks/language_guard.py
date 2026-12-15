#!/usr/bin/env python3
"""One Codex Stop check for Korean answers and premature handoffs.

For a bare Korean continuation request followed by another recommendation,
ask the model to recheck unfinished work. Never infer permission or repeat
the check on an already continued turn. Keep the installed entry point.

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
CONTINUE = re.compile(
    r"(?:(?:네|예|그럼)\s*[,，]?\s*)?(?:계속\s*|다음\s*(?:작업\s*)?)?"
    r"(?:진행|계속)\s*(?:해\s*(?:줘요?|주세요)|합시다)?[.!~]*"
)
HANDOFF = re.compile(
    r"다음(?:에는|으로는?|은|\s*(?:작업|단계|목표|개선|최적화|핵심))"
    r"[^\n]{0,200}(?:좋겠|추천|권장|제안|진행하겠|검증하겠|분석하겠|파고들겠)"
    r"|^(?:#{1,5} +|\*{2})다음\s*(?:작업|단계|목표|(?:\S+ +){0,2}(?:개선|최적화|공략) 대상)"
    r"|^#{1,5} +다음으로\s*(?:개선|확인|검증|구현)할"
    r"|(?:이어서|계속|다음\s*(?:작업|단계)(?:을|를|로)?)\s*진행할까요",
    re.M,
)
BOUNDARY = re.compile(
    r"승인|권한|사용자\s*(?:결정|선택|확인|입력)|보류|중단 요청|범위 밖|범위 외|"
    r"목표(?:를|가)?\s*(?:모두\s*)?달성(?:했|한 상태| 완료)|"
    r"(?:게시|배포|릴리스|푸시|커밋|삭제|외부 전송)[^\n]{0,35}(?:추천|제안|권장|좋겠|할까요)|"
    r"다음[^\n]{0,60}(?:게시|배포|릴리스|푸시|커밋|삭제|외부 전송)"
)


def prose(text):
    if not isinstance(text, str):
        return ""
    text = FENCED_CODE.sub(" ", text)
    text = INDENTED_CODE.sub(" ", text)
    text = INLINE_CODE.sub(" ", text)
    return URL.sub(" ", text)


def han_runs(text):
    return HAN_RUN.findall(prose(text))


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


def last_user_message(transcript_path, turn_id=None):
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
                        record = json.loads(line.decode("utf-8", errors="replace"))
                        text = user_text(record)
                    except ValueError:
                        continue
                    if text is not None:
                        if turn_id and record["payload"].get("turn_id") != turn_id:
                            return ""
                        return text
    except (OSError, ValueError, TypeError):
        return ""
    return ""


def decide(event):
    if event.get("stop_hook_active"):
        return {}
    answer = event.get("last_assistant_message")
    body = prose(answer)
    runs = HAN_RUN.findall(body)
    turn_id = event.get("turn_id")
    handoff = (
        turn_id and event.get("hook_event_name") == "Stop" and not event.get("agent_id")
        and HANDOFF.search(body) and not BOUNDARY.search(body)
    )
    if not runs and not handoff:
        return {}
    path = event.get("transcript_path")
    user_message = last_user_message(path, turn_id if handoff else None)
    if handoff and CONTINUE.fullmatch(user_message.strip()):
        return {
            "decision": "block",
            "reason": (
                "자동 종료 점검입니다. 새 사용자 지시나 추가 승인이 아닙니다. "
                "기존 목표와 완료 기준, 보류·중단·권한 범위를 다시 확인하세요. "
                "이미 허용된 미완료 작업이 있고 지금 진행할 수 있을 때만 이어서 수행하고 검증하세요. "
                "목표가 끝났거나 결정·권한이 필요하거나 더 진행할 수 없다면 그대로 종료하세요. "
                "범위 밖의 제안은 실행하지 마세요. 답변은 사용자가 지정한 언어, 기본은 한국어로 작성하세요."
            ),
        }
    if not runs or KANA.search(answer):
        return {}
    if handoff and not user_message:
        user_message = last_user_message(path)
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
