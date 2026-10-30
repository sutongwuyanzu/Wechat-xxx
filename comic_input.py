"""Prepare a bounded, pseudonymous transcript in memory for comic generation."""

from datetime import date, datetime

from groupbrief_core import SHANGHAI, DataValidationError, period_bounds


def prepare_transcript(rows: list[dict], day: date, max_characters: int = 40000) -> dict:
    start, end = period_bounds(day)
    selected = [row for row in rows if start <= int(row["create_time"]) < end]
    selected.sort(key=lambda row: (int(row["create_time"]), int(row["sort_seq"])))
    aliases = {}
    messages = []
    skipped_types = {}
    for row in selected:
        kind = str(row.get("type") or "未知")
        if kind == "系统消息":
            continue
        if kind != "文本":
            skipped_types[kind] = skipped_types.get(kind, 0) + 1
            continue
        sender = str(row.get("sender_username") or "")
        if not sender:
            raise DataValidationError("文本消息存在未识别发送者，无法生成漫画")
        content = row.get("content")
        if not isinstance(content, str):
            raise DataValidationError("文本内容无法读取，已停止生成漫画")
        prefix = sender + ":\n"
        if content.startswith(prefix):
            content = content[len(prefix):]
        content = content.strip()
        if not content or content == "[文本]":
            raise DataValidationError("存在无法解码的文本，已停止生成漫画")
        if sender not in aliases:
            aliases[sender] = f"群友{len(aliases) + 1}"
        messages.append({
            "time": datetime.fromtimestamp(int(row["create_time"]), SHANGHAI).strftime("%H:%M"),
            "sender": aliases[sender],
            "text": content,
        })
    if not messages:
        raise DataValidationError("所选日期没有可用于漫画的文本消息")
    if sum(len(message["text"]) for message in messages) > max_characters:
        raise DataValidationError("文本量超过漫画处理上限，已停止，避免遗漏内容")
    return {"date": day.isoformat(), "messages": messages, "skipped_types": skipped_types}
