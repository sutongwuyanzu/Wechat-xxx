from __future__ import annotations
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT))
from groupbrief_v2 import _prepare_cache, _load_source, _read_all, _member_names
from groupbrief_core import SHANGHAI, period_bounds


def main():
    ap = argparse.ArgumentParser(description='读取本机同步的微信群记录')
    ap.add_argument('--list-groups', action='store_true')
    ap.add_argument('--group')
    ap.add_argument('--start', type=date.fromisoformat)
    ap.add_argument('--end', type=date.fromisoformat)
    ap.add_argument('--sender')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    if not args.list_groups and (not args.group or not args.out):
        ap.error('请提供 --group 和 --out；或使用 --list-groups')
    if (args.start is None) != (args.end is None):
        ap.error('--start 和 --end 必须一起提供；均不提供表示全部本机记录')
    if args.start and args.start > args.end:
        ap.error('开始日期不能晚于结束日期')
    db = _load_source()(workdir=str(_prepare_cache()))
    if args.list_groups:
        print(json.dumps([g.get('name') for g in db.get_groups() if g.get('name')], ensure_ascii=False))
        return
    gid = db.group_name_to_id(args.group)
    if not gid or db.group_id_to_name(gid) != args.group:
        raise SystemExit('未找到精确匹配的群名；请用 --list-groups 查看，核实后重试。')
    rows = _read_all(db, gid, 200000)
    if args.start:
        start, _ = period_bounds(args.start)
        _, end = period_bounds(args.end)
        rows = [m for m in rows if start <= m['create_time'] < end]
    rows.sort(key=lambda m: (m['create_time'], m.get('sort_seq') or 0))
    names = _member_names(db, gid, rows)
    if args.sender:
        matches = [key for key, value in names.items() if value == args.sender]
        if len(matches) != 1:
            raise SystemExit('昵称未找到或不唯一，请核对。')
        rows = [m for m in rows if m.get('sender_username') == matches[0]]
    speakers = {m.get('sender_username') for m in rows if m.get('sender_username') and m.get('type') != '系统消息'}
    counts = Counter(str(m.get('type')) for m in rows)
    records = []
    for m in rows:
        sender = str(m.get('sender_username') or '')
        content = str(m.get('content') or '')
        if sender and content.startswith(sender + ':') and '\n' in content:
            content = content.partition('\n')[2]
        kind = str(m.get('type') or '未知')
        if kind == '文件/链接/卡片':
            try:
                app = ET.fromstring(content).find('./appmsg')
                sub = app.findtext('type') if app is not None else None
                title = app.findtext('title') if app is not None else None
                content = ('[引用回复] ' if sub == '57' else '[分享标题] ') + (title or '[无可读文字]')
            except ET.ParseError:
                content = '[卡片无法解析]'
        elif kind != '文本':
            content = '[' + kind + '内容未识别]'
        records.append({'time': datetime.fromtimestamp(m['create_time'], SHANGHAI).isoformat(),
                        'sender': names.get(sender) or '未识别', 'type': kind, 'content': content})
    result = {'group': args.group, 'start': str(args.start) if args.start else None,
              'end': str(args.end) if args.end else None, 'sender_filter': args.sender,
              'scope': '仅本机已同步记录；联系人昵称可能与群昵称不同',
              'total': len(rows), 'non_system': sum(m.get('type') != '系统消息' for m in rows),
              'speakers': len(speakers), 'unknown_sender': sum(not m.get('sender_username') and m.get('type') != '系统消息' for m in rows),
              'types': counts, 'messages': records}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({'output': str(args.out), 'total': len(rows), 'speakers': len(speakers), 'types': counts}, ensure_ascii=False))


if __name__ == '__main__':
    main()
