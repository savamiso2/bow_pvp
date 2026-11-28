"""矢の演出セット（ドット絵）を生成する。

使い方: python3 resourcepack/generate_fx.py
出力:
  pack/assets/minecraft/textures/entity/projectiles/arrow.png  飛んでいる矢（バニラを上書き）
  pack/assets/minecraft/textures/item/arrow.png                アイテムの矢（バニラを上書き）
  pack/assets/minecraft/particles/dust.json + bowrounds:particle/bit_*  軌跡の粒（色付きの粒をドット絵に）
  pack/assets/bowrounds/{items,models,textures}/fx/...         ヒット・着弾のコマ送りスプライト
  pack/assets/bowrounds/sounds.json + sounds/fx/*.ogg          効果音（8bit風に合成）
  fx-preview.png                                               拡大プレビュー

色は design-pillars.md のパレット8色だけ。中間はディザ（網点）で表す。
custom/fx/<フォルダ名>_<ファイル名>.png（例: fx_hit_0.png, projectiles_arrow.png）があれば、そのスプライトは描かずにその画像を使う。
"""
import json
import math
import os
import shutil
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
PACK = os.path.join(HERE, "pack")
CUSTOM = os.path.join(HERE, "custom", "fx")
NS = "bowrounds"

# パレット（design-pillars.md の8色）。真っ白・真っ黒は使わない
INK = (0x14, 0x12, 0x1C, 255)
SHADOW = (0x3B, 0x3A, 0x4A, 255)
MID = (0x8A, 0x8A, 0x9A, 255)
WHITE = (0xF4, 0xF1, 0xE6, 255)  # 紙
MINT = (0x2F, 0xE0, 0xA8, 255)
BLUE = (0x3D, 0x8B, 0xFF, 255)
PINK = (0xFF, 0x2E, 0x7E, 255)
ALERT = (0xFF, 0xD2, 0x3D, 255)  # ヒット・ダメージ・警告
GRAY = MID
GRAY_D = SHADOW
CLEAR = (0, 0, 0, 0)

# 4x4 のベイヤー行列（ディザの閾値）
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 + 1 / 32


def save(img, *parts):
    path = os.path.join(PACK, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    custom = os.path.join(CUSTOM, parts[-2] + "_" + parts[-1])
    if os.path.exists(custom):
        img = Image.open(custom).convert("RGBA")
    img.save(path)
    return img


def write_json(data, *parts):
    path = os.path.join(PACK, *parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def from_grid(rows, palette, size):
    img = Image.new("RGBA", size, CLEAR)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                img.putpixel((x, y), palette[ch])
    return img


# ---------------------------------------------------------------- 矢

# 矢は色を持たない（誰の矢かは軌跡の色で分かる）。紙色と灰色だけで形を作る
ARROW_PALETTE = {
    "F": WHITE, "f": MID, "W": WHITE, "S": WHITE, "s": MID, "k": SHADOW,
    "H": WHITE, "h": MID,
}


def entity_arrow():
    """飛んでいる矢。配置はバニラの arrow.png（32x32）と同じ：上の 32x5 が側面、その下の 10x5 が後ろから見た十字。"""
    side = [
        "FWf..........................fWF",
        ".FWf.........hH..Hh.........fWF.",
        "kksSsSsSsSsSsHWWWWHsSsSsSsSsSskk",
        ".FWf.........hH..Hh.........fWF.",
        "FWf..........................fWF",
    ]
    back = [
        "..F....F..",
        "..W....W..",
        "FWkWFFWkWF",
        "..W....W..",
        "..F....F..",
    ]
    img = Image.new("RGBA", (32, 32), CLEAR)
    img.alpha_composite(from_grid(side, ARROW_PALETTE, (32, 5)), (0, 0))
    img.alpha_composite(from_grid(back, ARROW_PALETTE, (10, 5)), (0, 5))
    return img


def item_arrow():
    rows = [
        "................",
        "................",
        "............hHH.",
        "..........hHWHH.",
        "..........HWHh..",
        "..........HHh...",
        ".........sS.h...",
        "........Ss......",
        ".......sS.......",
        "......Ss........",
        ".....sS.........",
        "...fFs..........",
        "..fFWF..........",
        "..FWf...........",
        "...F............",
        "................",
    ]
    return from_grid(rows, ARROW_PALETTE, (16, 16))


# ---------------------------------------------------------------- 軌跡の粒

def dither_shape(size, field, levels):
    """field(x, y) が返す 0..1 の濃さを、levels（濃い順の色）とディザで塗る。"""
    img = Image.new("RGBA", (size, size), CLEAR)
    n = len(levels)
    for y in range(size):
        for x in range(size):
            v = field(x + 0.5, y + 0.5)
            if v <= 0:
                continue
            v = min(v, 1) * n
            i = int(v)
            frac = v - i
            if frac > BAYER[y % 4, x % 4]:
                i += 1
            if i <= 0:
                continue
            img.putpixel((x, y), levels[n - min(i, n)])
    return img


def bit(frame):
    """軌跡の粒（8x8、白黒）。色はプラグインが付ける。frame 7 が出た直後、0 が消える直前。"""
    r = 0.6 + frame * 0.5  # ひし形の半径
    c = 4

    def field(x, y):
        d = abs(x - c) + abs(y - c)
        return 1.25 - d / max(r, 0.01) * 0.9 if d <= r + 0.5 else 0

    img = dither_shape(8, field, [WHITE, GRAY, GRAY_D])
    if frame <= 1:
        img = Image.new("RGBA", (8, 8), CLEAR)
        img.putpixel((3, 3), WHITE)
        if frame == 1:
            img.putpixel((4, 3), GRAY)
            img.putpixel((3, 4), GRAY)
    return img


# ---------------------------------------------------------------- ヒット・着弾

def burst(frame, frames, palette, size=32, spikes=8, ring=True, core_size=3.2):
    """中心から広がる星形の火花。frame が進むほど広がって、網点で薄くなって消える。"""
    t = frame / frames
    c = size / 2
    core = (1 - t) * core_size
    ring_r = 3 + t * 11
    ring_w = 2.2 * (1 - t * 0.4)
    spike_len = 6 + t * 9
    fade = 1 - t ** 1.2

    def field(x, y):
        dx, dy = x - c, y - c
        d = math.hypot(dx, dy)
        a = math.atan2(dy, dx)
        v = 0.0
        if d < core:
            v = max(v, 1.2)
        if ring:
            v = max(v, (1 - abs(d - ring_r) / ring_w) * fade)
        # 縦横の長いトゲと斜めの短いトゲ
        k = (a / (2 * math.pi) * spikes) % 1
        on_spike = min(k, 1 - k) * 2 * math.pi / spikes * d  # トゲの中心線からの距離
        length = spike_len if round(a / (2 * math.pi) * spikes) % 2 == 0 else spike_len * 0.55
        start = core + t * 6
        if start < d < start + length and on_spike < 1.1:
            v = max(v, (1.1 - (d - start) / length * 0.8) * fade)
        return v

    return dither_shape(size, field, palette)


HIT_FRAMES = 5
IMPACT_FRAMES = 4


def hit_frames():
    return [burst(i, HIT_FRAMES, [WHITE, ALERT, SHADOW]) for i in range(HIT_FRAMES)]


def impact_frames():
    # 白黒で描いて、ゲーム内で撃った人の色に染める。プレイヤーへのヒットより目立たないよう暗めにする
    return [burst(i, IMPACT_FRAMES, [WHITE, MID, SHADOW], size=16, spikes=4, ring=False, core_size=2.4)
            for i in range(IMPACT_FRAMES)]


def write_sprite_item(name, img, tinted):
    img = save(img, "assets", NS, "textures", "item", "fx", name + ".png")
    write_json({"parent": "minecraft:item/generated", "textures": {"layer0": f"{NS}:item/fx/{name}"}},
               "assets", NS, "models", "item", "fx", name + ".json")
    model = {"type": "minecraft:model", "model": f"{NS}:item/fx/{name}"}
    if tinted:
        # DYED_COLOR の色で染める（撃った人の色）
        model["tints"] = [{"type": "minecraft:dye", "default": -1}]
    write_json({"model": model}, "assets", NS, "items", "fx", name + ".json")
    return img


# ---------------------------------------------------------------- 効果音（8bit 風）

RATE = 22050


def square(freq, dur, duty=0.5):
    t = np.arange(int(RATE * dur)) / RATE
    phase = np.cumsum(freq(t) if callable(freq) else np.full_like(t, freq)) / RATE
    return np.where((phase % 1) < duty, 1.0, -1.0)


def envelope(n, attack=0.004, release=1.0):
    t = np.arange(n) / RATE
    env = np.minimum(t / attack, 1) * np.exp(-t * (6 / max(release, 1e-3)))
    return env


def noise(dur, step=4, n=None):
    n = n if n is not None else int(RATE * dur)
    raw = np.repeat(np.random.default_rng(7).choice([-1.0, 1.0], n // step + 1), step)[:n]
    return raw


def sfx_hit():
    """当てたとき：高い2音のピコッ＋ノイズのザッ。"""
    a = square(1568, 0.05, 0.25) * envelope(int(RATE * 0.05), release=0.4)
    b = square(2093, 0.09, 0.25) * envelope(int(RATE * 0.09), release=0.5)
    tone = np.concatenate([a, b])
    n = noise(0, 3, n=len(tone)) * envelope(len(tone), release=0.12) * 0.5
    return (tone * 0.55 + n) * 0.7


def sfx_impact():
    """壁や床に刺さったとき：低いノイズのコツッ。"""
    dur = 0.08
    n = noise(dur, 10) * envelope(int(RATE * dur), release=0.18)
    t = square(lambda tt: 300 - tt * 2000, dur, 0.5) * envelope(int(RATE * dur), release=0.12)
    return (n * 0.6 + t * 0.3) * 0.7


def sfx_shoot():
    """撃ったとき：下がっていくピュン。"""
    dur = 0.14
    s = square(lambda tt: 1400 * np.exp(-tt * 14) + 260, dur, 0.5) * envelope(int(RATE * dur), release=0.6)
    return s * 0.35


def write_sound(name, samples):
    out = os.path.join(PACK, "assets", NS, "sounds", "fx", name + ".ogg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out[:-4] + ".wav"
    pcm = (np.clip(samples, -1, 1) * 32000).astype(np.int16)
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-c:a", "libvorbis", "-q:a", "4",
                    "-map_metadata", "-1", "-fflags", "+bitexact", out], check=True)
    os.remove(tmp)


# ---------------------------------------------------------------- プレビュー

def preview(sections):
    scale = 8
    pad = 16
    rows = []
    for title, imgs in sections:
        rows.append((title, imgs))
    width = max(sum(i.width * scale + pad for i in imgs) for _, imgs in rows) + pad
    height = sum(max(i.height for i in imgs) * scale + pad + 22 for _, imgs in rows) + pad
    out = Image.new("RGBA", (width, height), (0x16, 0x16, 0x22, 255))
    draw = ImageDraw.Draw(out)
    y = pad
    for title, imgs in rows:
        draw.text((pad, y), title, fill=(220, 220, 230, 255))
        y += 18
        x = pad
        for img in imgs:
            big = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
            # 透明部分が分かるように市松模様を敷く
            checker = Image.new("RGBA", big.size, (0x22, 0x22, 0x30, 255))
            cd = ImageDraw.Draw(checker)
            for cy in range(0, big.height, scale):
                for cx in range(0, big.width, scale):
                    if (cx // scale + cy // scale) % 2:
                        cd.rectangle([cx, cy, cx + scale - 1, cy + scale - 1], fill=(0x1A, 0x1A, 0x26, 255))
            checker.alpha_composite(big)
            out.alpha_composite(checker, (x, y))
            x += big.width + pad
        y += max(i.height for i in imgs) * scale + pad
    out.convert("RGB").save(os.path.join(HERE, "fx-preview.png"))


def tint(img, color):
    arr = np.array(img).astype(np.float32)
    arr[..., :3] *= np.array(color[:3], np.float32) / 255
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def main():
    ent = save(entity_arrow(), "assets", "minecraft", "textures", "entity", "projectiles", "arrow.png")
    item = save(item_arrow(), "assets", "minecraft", "textures", "item", "arrow.png")

    bits = []
    for i in range(8):
        bits.append(save(bit(i), "assets", NS, "textures", "particle", f"bit_{i}.png"))
    # dust（色付きの粒）を差し替える。大きい順に並べる（粒は時間とともに後ろのコマへ進む）
    write_json({"textures": [f"{NS}:bit_{i}" for i in range(7, -1, -1)]},
               "assets", "minecraft", "particles", "dust.json")

    hits = [write_sprite_item(f"hit_{i}", img, tinted=False) for i, img in enumerate(hit_frames())]
    impacts = [write_sprite_item(f"impact_{i}", img, tinted=True) for i, img in enumerate(impact_frames())]

    sounds = {"hit": sfx_hit(), "impact": sfx_impact(), "shoot": sfx_shoot()}
    for name, samples in sounds.items():
        write_sound(name, samples)
    write_json({f"fx.{name}": {"sounds": [f"{NS}:fx/{name}"], "subtitle": f"subtitles.{NS}.fx.{name}"}
                for name in sounds}, "assets", NS, "sounds.json")
    subtitles = {"hit": ("Arrow hits", "矢が命中"), "impact": ("Arrow lands", "矢が刺さる"), "shoot": ("Arrow fired", "矢を撃つ")}
    for lang, idx in (("en_us", 0), ("ja_jp", 1)):
        write_json({f"subtitles.{NS}.fx.{k}": v[idx] for k, v in subtitles.items()},
                   "assets", NS, "lang", lang + ".json")

    preview([
        ("arrow (entity 32x32 / item 16x16)", [ent.crop((0, 0, 32, 10)), item]),
        ("trail bits 8x8 (tinted by player color)", [tint(b, BLUE) for b in reversed(bits)]
         + [tint(b, PINK) for b in reversed(bits)][:4]),
        ("hit on player 32x32 (5 frames)", hits),
        ("impact on block 16x16 (4 frames, tinted)", [tint(i, MINT) for i in impacts]
         + [tint(i, PINK) for i in impacts]),
    ])
    print("done")


if __name__ == "__main__":
    main()
