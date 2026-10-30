"""将聚合统计渲染为本地 PNG，不使用聊天正文。"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


BG = "#F3F1EA"
INK = "#173038"
MUTED = "#65777B"
WHITE = "#FFFFFF"
TEAL = "#168C7B"
LIGHT_TEAL = "#E3F3EE"
CORAL = "#E87557"
GOLD = "#E9B95F"
RENDER_VERSION = "poster-1"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "msyhbd.ttc" if bold else "msyh.ttc"
    path = Path("C:/Windows/Fonts") / name
    if not path.exists():
        raise RuntimeError(f"缺少中文字体：{path}")
    return ImageFont.truetype(str(path), size)


def _fit(draw: ImageDraw.ImageDraw, value: str, size: int, width: int, bold=False):
    font = _font(size, bold)
    text = value
    while text and draw.textbbox((0, 0), text, font=font)[2] > width:
        text = text[:-2] + "…" if len(text) > 1 else ""
    return text, font


def _card(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], radius=28):
    draw.rounded_rectangle(box, radius=radius, fill=WHITE)


def render_png(stats: dict, output: Path) -> None:
    ranks = stats["ranking"][:10]
    visible_rows = max(3, len(ranks))
    rank_top = 565
    rank_bottom = rank_top + 144 + visible_rows * 74
    activity_top = rank_bottom + 26
    activity_bottom = activity_top + 286
    types_top = activity_bottom + 26
    type_rows = max(1, math.ceil(len(stats["message_types"]) / 3))
    types_bottom = types_top + 190 + 58 * (type_rows - 1)
    height = types_bottom + 116

    image = Image.new("RGB", (1200, height), BG)
    draw = ImageDraw.Draw(image)

    draw.rectangle((0, 0, 1200, 325), fill=INK)
    draw.ellipse((928, -170, 1370, 272), outline="#3D6266", width=3)
    draw.ellipse((1000, -108, 1300, 192), outline="#66837F", width=2)
    draw.rounded_rectangle((74, 60, 304, 106), radius=22, fill=TEAL)
    draw.text((95, 67), "GROUPBRIEF V2", font=_font(22, True), fill=WHITE)
    draw.text((72, 132), "群 聊 日 报", font=_font(63, True), fill=WHITE)
    group_name, group_font = _fit(draw, stats["group_name"], 31, 740, True)
    draw.text((75, 233), group_name, font=group_font, fill="#D9E9E6")
    draw.text((852, 250), stats["date"].replace("-", " / "), font=_font(25), fill="#D9E9E6")

    metrics = [
        ("消息总数", str(stats["message_count"]), "条有效消息", TEAL),
        ("发言人数", str(stats["speaker_count"]), "位群友参与", CORAL),
        ("活跃时段", str(sum(bool(x) for x in stats["hourly_counts"])), "个小时有发言", GOLD),
    ]
    for index, (label, number, sub, color) in enumerate(metrics):
        left = 72 + index * 357
        _card(draw, (left, 353, left + 334, 535))
        draw.rounded_rectangle((left + 24, 377, left + 35, 430), radius=5, fill=color)
        draw.text((left + 54, 376), label, font=_font(25), fill=MUTED)
        draw.text((left + 54, 417), number, font=_font(61, True), fill=INK)
        draw.text((left + 54, 496), sub, font=_font(19), fill=MUTED)

    _card(draw, (72, rank_top, 1128, rank_bottom))
    draw.text((108, rank_top + 31), "发言排行榜", font=_font(33, True), fill=INK)
    draw.text((844, rank_top + 41), "按消息条数排序 · TOP 10", font=_font(19), fill=MUTED)
    draw.line((107, rank_top + 99, 1093, rank_top + 99), fill="#E5EBE8", width=2)

    if not ranks:
        draw.text((108, rank_top + 156), "当天没有可统计的发言", font=_font(27), fill=MUTED)
    else:
        maximum = max(item["count"] for item in ranks)
        for index, item in enumerate(ranks):
            y = rank_top + 122 + index * 74
            accent = [CORAL, TEAL, GOLD][index] if index < 3 else "#9AAEAA"
            draw.rounded_rectangle((109, y + 4, 159, y + 54), radius=15, fill=accent)
            draw.text((125 if index < 9 else 119, y + 11), str(index + 1), font=_font(24, True), fill=WHITE)
            name, name_font = _fit(draw, item["name"], 25, 254, True)
            draw.text((181, y + 11), name, font=name_font, fill=INK)
            draw.rounded_rectangle((468, y + 22, 972, y + 39), radius=8, fill=LIGHT_TEAL)
            bar_width = max(12, int(504 * item["count"] / maximum))
            draw.rounded_rectangle((468, y + 22, 468 + bar_width, y + 39), radius=8, fill=accent)
            draw.text((1000, y + 8), str(item["count"]), font=_font(29, True), fill=INK)
            if index < len(ranks) - 1:
                draw.line((181, y + 67, 1085, y + 67), fill="#EEF1EC", width=1)

    _card(draw, (72, activity_top, 1128, activity_bottom))
    draw.text((108, activity_top + 28), "24 小时发言热度", font=_font(31, True), fill=INK)
    hours = stats["hourly_counts"]
    maximum = max(hours, default=0) or 1
    baseline = activity_top + 217
    draw.line((110, baseline, 1090, baseline), fill="#DCE6E1", width=2)
    for hour, count in enumerate(hours):
        x = 111 + hour * 41
        bar_height = 0 if count == 0 else max(7, int(105 * count / maximum))
        if bar_height:
            draw.rounded_rectangle(
                (x, baseline - bar_height, x + 25, baseline),
                radius=7,
                fill=TEAL if hour < 18 else CORAL,
            )
        if hour in (0, 6, 12, 18, 23):
            draw.text((x - 4, baseline + 12), f"{hour:02d}", font=_font(19), fill=MUTED)

    _card(draw, (72, types_top, 1128, types_bottom))
    draw.text((108, types_top + 28), "消息类型", font=_font(31, True), fill=INK)
    draw.text((841, types_top + 39), "系统消息已排除", font=_font(19), fill=MUTED)
    x, y = 108, types_top + 101
    for entry in stats["message_types"]:
        label = f"{entry['type']}  {entry['count']}"
        font = _font(22, True)
        width = draw.textbbox((0, 0), label, font=font)[2] + 48
        if x + width > 1090:
            x, y = 108, y + 58
        if y + 46 > types_bottom - 15:
            break
        draw.rounded_rectangle((x, y, x + width, y + 44), radius=19, fill=LIGHT_TEAL)
        draw.text((x + 23, y + 6), label, font=font, fill=TEAL)
        x += width + 16
    if not stats["message_types"]:
        draw.text((108, y + 5), "无有效消息", font=_font(23), fill=MUTED)

    footer = "本地生成  ·  仅统计本机已同步记录  ·  未上传聊天正文"
    draw.text((73, types_bottom + 39), footer, font=_font(20), fill=MUTED)
    image.save(output, format="PNG", optimize=True)
