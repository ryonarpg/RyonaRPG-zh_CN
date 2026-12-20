#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成萨丽曼魔法店等处魔法预览表（マジックテーブルLv1~3 / magictable）的中文覆盖图。"""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DEFAULT_FONT = r"C:\Windows\Fonts\simsun.ttc"
FALLBACK_FONTS = [
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
]

TABLES = {
    "マジックテーブルLv1.png": {
        "bg": (185, 122, 0),
        "fg": (0, 0, 0),
        "font_size": 12,
        "x": 4,
        "y": 4,
        "line_h": 13,
        "lines": [
            "Lv1魔法 50G PB1个",
            "　（通常魔法）",
            "　火焰、冰霜、雷电、阳光、力量波、",
            "　灵气波、战斧、自爆、狂暴、物品储备",
            "　（回复魔法）",
            "　制作药水",
            "　（赋予魔法）",
            "　魔法武器、力量之拳、制导射击、能量球、",
            "　剑系魔法、混沌之刃",
            "　（反应魔法）",
            "　混沌护甲、受虐狂、钢铁意志、元素转换、",
            "　法师护甲",
            "　（辅助魔法）",
            "　保护、魔法护盾、再生、短剑法术架势、",
            "　生命增幅、护身咒、特拉玛纳",
        ],
    },
    "マジックテーブルLv2.png": {
        "bg": (185, 122, 0),
        "fg": (0, 0, 0),
        "font_size": 12,
        "x": 4,
        "y": 4,
        "line_h": 14,
        "lines": [
            "Lv2魔法 500G PB2个",
            "　（通常魔法）",
            "　超级、钢铁之雷、吸取、克莱特隆火焰、",
            "　屏障、沉默、排斥、德尔丹",
            "　（回复魔法）",
            "　治疗、状态恢复、恢复",
            "　（赋予魔法）",
            "　亡灵打击、末日打击、寒冷之触、灵魂窃取、",
            "　心灵之剑、剑系魔法、穿透",
            "　（反应魔法）",
            "　闪现、抗性魔法、法术抗性、死亡守护",
            "　（辅助魔法）",
            "　加速、快速、冰斧、战争之躯、C领域",
        ],
    },
    "マジックテーブルLv3.png": {
        "bg": (185, 122, 0),
        "fg": (0, 0, 0),
        "font_size": 12,
        "x": 4,
        "y": 4,
        "line_h": 15,
        "lines": [
            "Lv3魔法 5000G PB3个",
            "　（通常魔法）",
            "　圣光、律令死亡、守护奉献、无敌、创造、",
            "　魔法引擎、魔法矩阵",
            "　（回复魔法）",
            "　万灵药",
            "　（辅助魔法）",
            "　玻璃打击、龙鳞、D锚",
        ],
    },
    "magictable.png": {
        "bg": (196, 194, 196),
        "fg": None,  # pick darkest non-zero palette entry
        "font_size": 12,
        "x": 2,
        "y": 2,
        "line_h": 12,
        "lines": [
            "Lv1魔法　300G",
            "　火焰、冰霜、雷电、阳光、力量波、灵气波",
            "　战斧、自爆、狂暴、物品储备、制作药水、",
            "　保护、魔法护盾、再生、剑系魔法、制导射击",
            "　能量球、短剑法术架势、力量之拳、生命增幅",
            "　受虐狂、钢铁意志、魔法武器、法师护甲、",
            "　混沌之刃、混沌护甲、元素转换、特拉玛纳",
            "　护身咒",
            "Lv2魔法　1000G",
            "　吸取、超级、克莱特隆火焰、屏障、沉默、",
            "　排斥、德尔丹、治疗、状态恢复、恢复、",
            "　月光剑、叶片剑、心灵之剑、冰斧、寒冷之触",
            "　亡灵打击、末日打击、战争之躯、灵魂窃取",
            "　穿透、快速、加速、闪现、法术抗性、",
            "　抗性魔法、死亡守护、延迟死亡",
            "Lv3魔法　5000G",
            "　圣光、律令死亡、守护奉献、无敌、创造、",
            "　魔法引擎、魔法矩阵、万灵药、玻璃打击、",
            "　龙鳞、D锚",
        ],
    },
}


def load_font(path, size):
    for candidate in [path] + FALLBACK_FONTS:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def palette_index(im, rgb):
    palette = im.getpalette() or []
    n = len(palette) // 3
    for i in range(1, n):
        if tuple(palette[i * 3 : i * 3 + 3]) == rgb:
            return i
    raise SystemExit("palette color not found (non-zero): %s" % (rgb,))


def darkest_nonzero_index(im):
    palette = im.getpalette() or []
    n = len(palette) // 3
    best_i, best_l = 1, 999999
    for i in range(1, n):
        r, g, b = palette[i * 3 : i * 3 + 3]
        lum = r + g + b
        if lum < best_l:
            best_l = lum
            best_i = i
    return best_i


def render(src_path, dst_path, cfg, font_path):
    src = Image.open(src_path).convert("P")
    out = src.copy()
    bg_idx = palette_index(out, cfg["bg"])
    fg_idx = palette_index(out, cfg["fg"]) if cfg["fg"] is not None else darkest_nonzero_index(out)

    # Clear entire canvas with opaque background index
    out.paste(bg_idx, (0, 0, out.width, out.height))

    fnt = load_font(font_path, cfg["font_size"])
    # Render crisp 1-bit text mask (no anti-aliasing)
    mask = Image.new("1", out.size, 0)
    draw = ImageDraw.Draw(mask)
    y = cfg["y"]
    for line in cfg["lines"]:
        bbox = draw.textbbox((cfg["x"], y), line, font=fnt)
        if bbox[2] > out.width - 2:
            raise SystemExit(f"{src_path.name}: line overflows width ({bbox[2]} > {out.width - 2}): {line}")
        draw.text((cfg["x"], y), line, font=fnt, fill=1)
        y += cfg["line_h"]
    if y - cfg["line_h"] + cfg["font_size"] > out.height:
        raise SystemExit(f"{src_path.name}: text overflows height ({y} > {out.height})")

    out.paste(fg_idx, (0, 0), mask)
    out.save(dst_path, optimize=True)


PANORAMA_MAGIC = {
    "src_rel": ("Panorama", "魔法習得.png"),
    "dst_rel": ("Panorama", "魔法習得.png"),
    "erase_boxes": [
        # (x0, y0, x1, y1, sample_bg_x)
        (150, 7, 313, 25, 10),   # SHIFTキーで魔法詳細
        (8, 215, 125, 232, 190),  # プライムブルー 残り
        (142, 215, 158, 232, 190),  # 個
        (246, 215, 277, 232, 190),  # 料金
    ],
    "shadow_idx": 33,
    "white_grad": [34, 34, 35, 35, 36, 36, 37, 37, 38, 39, 39, 39],
    "cyan_grad": [41, 41, 42, 42, 43, 43, 44, 44, 45, 46, 47, 47],
    "labels": [
        # (text, x, y, grad_key, right_align_x)
        ("SHIFT键查看魔法详情", None, 9, "cyan_grad", 309),
        ("原初蓝", 10, 217, "white_grad", None),
        ("剩余", 97, 217, "cyan_grad", None),
        ("个", 144, 217, "cyan_grad", None),
        ("费用", 251, 217, "cyan_grad", None),
    ],
}


def render_panorama(src_path, dst_path, cfg, font_path):
    src = Image.open(src_path).convert("P")
    out = src.copy()
    px = out.load()

    # Erase original Japanese text using per-row background gradient sampling
    for x0, y0, x1, y1, bg_x in cfg["erase_boxes"]:
        for y in range(y0, y1):
            bg = px[bg_x, y]
            for x in range(x0, x1):
                px[x, y] = bg

    fnt = load_font(font_path, 12)
    shadow_idx = cfg["shadow_idx"]
    for text, x, y, grad_key, right_x in cfg["labels"]:
        grad = cfg[grad_key]
        mask = Image.new("1", out.size, 0)
        draw = ImageDraw.Draw(mask)
        if right_x is not None:
            bbox = draw.textbbox((0, 0), text, font=fnt)
            x = right_x - (bbox[2] - bbox[0])
        draw.text((x, y), text, font=fnt, fill=1)
        mpx = mask.load()
        # Draw (1, 1) drop shadow first
        for yy in range(max(0, y - 1), min(out.height - 1, y + 14)):
            for xx in range(max(0, x - 1), min(out.width - 1, out.width - 1)):
                if mpx[xx, yy]:
                    px[xx + 1, yy + 1] = shadow_idx
        # Draw vertical gradient foreground
        for yy in range(max(0, y - 1), min(out.height, y + 14)):
            gi = min(max(yy - y, 0), len(grad) - 1)
            col = grad[gi]
            for xx in range(max(0, x - 1), out.width):
                if mpx[xx, yy]:
                    px[xx, yy] = col

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst_path, optimize=True)


def validate(src_path, dst_path):
    if not dst_path.exists():
        return ["missing output"]
    src = Image.open(src_path)
    dst = Image.open(dst_path)
    problems = []
    if dst.mode != "P":
        problems.append("mode is %s, expected P" % dst.mode)
    if dst.size != src.size:
        problems.append("size is %s, expected %s" % (dst.size, src.size))
    sp = src.getpalette() or []
    dp = dst.getpalette() or []
    if dp[:3] != sp[:3]:
        problems.append("palette[0] is %s, expected %s" % (tuple(dp[:3]), tuple(sp[:3])))
    if "transparency" in dst.info:
        problems.append("unexpected transparency chunk")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game-dir", required=True)
    ap.add_argument("--out", default="language/zh_CN/Picture")
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    game = Path(args.game_dir)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    rc = 0
    for name, cfg in TABLES.items():
        src = game / "Picture" / name
        dst = out / name
        if not src.exists():
            print("missing source: " + str(src))
            rc = 1
            continue
        if not args.check:
            render(src, dst, cfg, args.font)
        problems = validate(src, dst)
        if problems:
            print(f"FAIL {name}: " + "; ".join(problems))
            rc = 1
        else:
            print(f"OK: {name}")

    # Also render/check Panorama/魔法習得.png
    psrc = game.joinpath(*PANORAMA_MAGIC["src_rel"])
    pdst = out.parent.joinpath(*PANORAMA_MAGIC["dst_rel"])
    if not psrc.exists():
        print("missing source: " + str(psrc))
        rc = 1
    else:
        if not args.check:
            render_panorama(psrc, pdst, PANORAMA_MAGIC, args.font)
        problems = validate(psrc, pdst)
        if problems:
            print("FAIL Panorama/魔法習得.png: " + "; ".join(problems))
            rc = 1
        else:
            print("OK: Panorama/魔法習得.png")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
