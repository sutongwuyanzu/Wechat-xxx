"""从本机微信读取指定群和日期，生成统计 JSON 与本地信息图。"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.metadata
import json
import logging
import os
import sys
import tempfile
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from groupbrief_core import SHANGHAI, DataValidationError, build_stats
from groupbrief_render import RENDER_VERSION, render_png


ROOT = Path(__file__).resolve().parent
EXPECTED_SOURCE_VERSION = "1.2.8.1"


def _prepare_cache() -> Path:
    cache_root = Path(
        os.environ.get("GROUPBRIEF_CACHE_ROOT", str(ROOT / ".cache"))
    ).resolve()
    temp_dir = cache_root / "temp"
    keys_dir = cache_root / "keys"
    db_dir = cache_root / "db"
    for folder in (temp_dir, keys_dir, db_dir):
        folder.mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = str(temp_dir)
    os.environ["TMP"] = str(temp_dir)
    os.environ["WECHATAUTO_KEYS_DIR"] = str(keys_dir)
    tempfile.tempdir = str(temp_dir)
    return db_dir


def _load_source():
    installed = importlib.metadata.version("wechatauto-replica")
    if installed != EXPECTED_SOURCE_VERSION:
        raise RuntimeError(
            f"读取库版本为 {installed}，需要 {EXPECTED_SOURCE_VERSION}；"
            "请先核对兼容性，不要自动升级"
        )
    # comtypes 1.4.17 首次安装时可能尚未创建 gen 包。
    try:
        import comtypes.gen  # noqa: F401
    except ModuleNotFoundError:
        import comtypes

        gen_dir = Path(comtypes.__file__).resolve().parent / "gen"
        gen_dir.mkdir(parents=True, exist_ok=True)
        init = gen_dir / "__init__.py"
        if not init.exists():
            init.write_text("# comtypes generated package\n", encoding="utf-8")
        importlib.invalidate_caches()
        import comtypes.gen  # noqa: F401
    from wechatauto import WeChatDB

    return WeChatDB


def _read_all(db, group_id: str, max_messages: int) -> list[dict]:
    rows = db.get_messages(group_id, limit=max_messages + 1, offset=0)
    if len(rows) > max_messages:
        raise DataValidationError(
            f"历史消息超过配置上限 {max_messages}，已停止，避免无声截断"
        )
    return rows


def _member_names(db, group_id: str, rows: list[dict]) -> dict[str, str]:
    names: dict[str, str] = {}
    for member in db.get_group_members(group_id):
        username = member.get("username")
        if username:
            names[str(username)] = str(
                member.get("nick_name") or member.get("remark") or ""
            ).strip()
    for sender in {str(row.get("sender_username") or "") for row in rows}:
        if sender and not names.get(sender):
            nickname = db.get_nickname(sender)
            if nickname and nickname != sender:
                names[sender] = nickname
    return names


def _save_result(stats: dict, output_root: Path) -> tuple[Path, bool]:
    output_key = hashlib.sha256(
        f"{stats['fingerprint']}:{RENDER_VERSION}".encode()
    ).hexdigest()[:16]
    report_dir = (
        output_root
        / stats["date"]
        / output_key
    )
    report_dir.mkdir(parents=True, exist_ok=True)
    json_path = report_dir / "stats.json"
    image_path = report_dir / "groupbrief.png"

    if json_path.exists() != image_path.exists():
        raise RuntimeError("现有报告缺少统计文件或图片，已保留原文件")
    if json_path.exists():
        old = json.loads(json_path.read_text(encoding="utf-8"))
        if not isinstance(old, dict):
            raise RuntimeError("现有统计文件格式无效，已保留原文件")
        old_data = {key: value for key, value in old.items() if key not in ("generated_at", "image_sha256")}
        new_data = {key: value for key, value in stats.items() if key != "generated_at"}
        if old_data != new_data or not old.get("image_sha256"):
            raise RuntimeError("现有统计文件与本轮数据不一致，已保留原文件")
        from PIL import Image

        try:
            with Image.open(image_path) as image:
                image.verify()
        except (OSError, ValueError) as exc:
            raise RuntimeError("现有图片无法打开，已保留原文件") from exc
        if hashlib.sha256(image_path.read_bytes()).hexdigest() != old["image_sha256"]:
            raise RuntimeError("现有图片与统计文件不一致，已保留原文件")
        return report_dir, True

    temp_image = report_dir / f".image-{uuid.uuid4().hex}.tmp"
    render_png(stats, temp_image)
    stats["image_sha256"] = hashlib.sha256(temp_image.read_bytes()).hexdigest()
    temp_image.rename(image_path)
    temp_json = report_dir / f".stats-{uuid.uuid4().hex}.tmp"
    temp_json.write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp_json.rename(json_path)
    return report_dir, False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GroupBrief V2 本地群聊统计与图片")
    parser.add_argument(
        "--date",
        help="统计日期 YYYY-MM-DD；默认统计昨天（北京时间）",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "config.json",
        help="群聊配置 JSON",
    )
    parser.add_argument("--comic", action="store_true", help="将当日文本发送至 OpenAI 生成漫画")
    args = parser.parse_args(argv)

    try:
        target_day = (
            date.fromisoformat(args.date)
            if args.date
            else datetime.now(SHANGHAI).date() - timedelta(days=1)
        )
        if target_day > datetime.now(SHANGHAI).date():
            raise ValueError("不能统计未来日期")
        if args.comic and not os.environ.get("OPENAI_API_KEY", "").strip():
            raise RuntimeError("未检测到 OPENAI_API_KEY；请先在本机环境变量中配置")
        config = json.loads(args.config.read_text(encoding="utf-8"))
        group_name = str(config["group_name"]).strip()
        if not group_name:
            raise ValueError("config.json 的 group_name 不能为空")
        max_messages = int(config.get("max_history_messages", 200000))
        if max_messages < 1:
            raise ValueError("max_history_messages 配置无效")

        db_workdir = _prepare_cache()
        WeChatDB = _load_source()
        source_warnings: list[str] = []

        class WarningCollector(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                if record.levelno >= logging.WARNING:
                    source_warnings.append(record.getMessage())

        collector = WarningCollector()
        source_logger = logging.getLogger("wechatauto")
        source_logger.addHandler(collector)
        try:
            db = WeChatDB(workdir=str(db_workdir))
            group_id = db.group_name_to_id(group_name)
            if not group_id:
                raise DataValidationError("未找到配置的群聊")
            actual_name = str(db.group_id_to_name(group_id) or "").strip()
            if actual_name != group_name:
                raise DataValidationError("群名只匹配到相似会话，已停止以免统计错群")
            rows = _read_all(db, group_id, max_messages)
            if not rows:
                raise DataValidationError("该群未读取到任何历史消息，已停止以免生成空报告")
            names = _member_names(db, group_id, rows)
        finally:
            source_logger.removeHandler(collector)
        if source_warnings:
            raise DataValidationError(
                f"读取过程出现 {len(source_warnings)} 条警告，可能有分片缺失或快照过旧"
            )

        stats = build_stats(
            group_name=actual_name,
            group_id=group_id,
            day=target_day,
            rows=rows,
            member_names=names,
        )
        stats["generated_at"] = datetime.now(SHANGHAI).isoformat(timespec="seconds")
        stats["source_package_version"] = EXPECTED_SOURCE_VERSION
        stats["render_version"] = RENDER_VERSION
        report_dir, existed = _save_result(stats, ROOT / "reports")
        state = "已有相同数据的报告" if existed else "生成完成"
        print(
            f"{state}：{target_day.isoformat()}，"
            f"{stats['message_count']} 条消息，"
            f"{stats['speaker_count']} 人发言，"
            f"图片：{report_dir / 'groupbrief.png'}"
        )
        if args.comic:
            from comic_generate import generate_comic
            from comic_input import prepare_transcript

            transcript = prepare_transcript(rows, target_day)
            print("正在调用 OpenAI GPT Image 2 生成漫画，请稍候……")
            comic_path = generate_comic(transcript, stats, report_dir)
            print(f"漫画生成完成：{comic_path}")
        return 0
    except (DataValidationError, ValueError, KeyError, RuntimeError, OSError) as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
