"""
集锦 BGM — 原创旋律合成 + 按猫咪状态选曲

背景：旧版 ffmpeg sine 三和弦不仅单调，还被两层 amix 归一化衰减到 -30dB（听感=没有 BGM）。
这里用 numpy 直接合成**原创旋律**（不翻唱任何现成歌曲，含哆啦A梦等动漫风格的
「欢快跳跃大调」神韵），按当日行为选风格：

    cheerful（欢快·动漫风）— 玩耍/探索多的日子
    playful（俏皮）        — 活动丰富、追逐跑跳
    gentle （舒缓）        — 以休息为主的日子
    warm   （温馨）        — 平静日常/有小异常后安抚

选曲：LLM 读当日行为摘要挑一首（1 次轻量文本调用，真正「模型选曲」）；
失败/无 key 时规则兜底。渲染产物为 44.1kHz WAV，交由 video_editor 混音。
"""
import logging
import wave
from pathlib import Path

import numpy as np

from ..config import settings

logger = logging.getLogger("petlog.bgm")

SR = 44100

MOODS = {
    "cheerful": "欢快·动漫风",
    "playful": "俏皮",
    "gentle": "舒缓",
    "warm": "温馨",
}

# 十二平均律（A4=440）
_N = {}
for _i, _name in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]):
    for _oct in range(2, 7):
        _N[f"{_name}{_oct}"] = 440.0 * 2 ** ((_i - 9) / 12 + (_oct - 4))


# ─── 合成原语 ─────────────────────────────────────────────────────────────
def _tone(freq: float, dur: float, wave_kind: str = "triangle", amp: float = 0.5) -> np.ndarray:
    n = max(1, int(SR * dur))
    t = np.arange(n) / SR
    phase = t * freq
    if wave_kind == "square":
        sig = np.sign(np.sin(2 * np.pi * phase)) * 0.6
    elif wave_kind == "saw":
        sig = 2 * (phase - np.floor(phase + 0.5))
    elif wave_kind == "sine":
        sig = np.sin(2 * np.pi * phase)
    else:  # triangle：近 8-bit 主音色，谐波暖
        sig = 2 * np.abs(2 * (phase - np.floor(phase + 0.5))) - 1
    # 简易包络：快起音 + 轻释放，避免爆音
    env = np.ones(n)
    a = min(int(0.01 * SR), n // 4)
    r = min(int(0.06 * SR), n // 4)
    env[:a] = np.linspace(0, 1, a)
    env[-r:] = np.linspace(1, 0, r)
    return sig * amp * env


def _silence(dur: float) -> np.ndarray:
    return np.zeros(max(1, int(SR * dur)))


def _place(buf: np.ndarray, sig: np.ndarray, at: float) -> None:
    i0 = int(at * SR)
    i1 = min(len(buf), i0 + len(sig))
    if i0 < len(buf):
        buf[i0:i1] += sig[: i1 - i0]


# ─── 原创旋律型（按风格）──────────────────────────────────────────────────
# 旋律用「音名, 拍长(以四分音符=1)」序列；不引用任何现成曲目。
_CHEERFUL_MEL = [  # 欢快动漫风：C 大调、附点跳跃感（哆啦A梦式神韵，原创音型）
    ("C5", 0.5), ("E5", 0.5), ("G5", 0.5), ("E5", 0.5),
    ("A5", 1.0), ("G5", 0.5), ("E5", 0.5), ("G5", 1.0),
    ("F5", 0.5), ("E5", 0.5), ("D5", 0.5), ("E5", 0.5),
    ("C5", 1.5), ("G4", 0.5),
]
_CHEERFUL_BASS = [("C3", 1), ("G2", 1), ("A2", 1), ("E2", 1), ("F2", 1), ("C3", 1), ("G2", 2)]

_PLAYFUL_MEL = [  # 俏皮：短促跳音
    ("E5", 0.25), ("G5", 0.25), ("E5", 0.25), ("C5", 0.25),
    ("D5", 0.5), ("F5", 0.25), ("D5", 0.25), ("B4", 0.5),
    ("C5", 0.25), ("E5", 0.25), ("G5", 0.5), ("A5", 0.5), ("G5", 1.0),
]
_PLAYFUL_BASS = [("C3", 0.5), ("C3", 0.5), ("G2", 0.5), ("G2", 0.5), ("A2", 1), ("F2", 1)]

_GENTLE_MEL = [  # 舒缓：长音摇篮感
    ("E4", 2), ("G4", 2), ("A4", 3), ("G4", 1),
    ("E4", 2), ("D4", 2), ("C4", 4),
]
_GENTLE_BASS = [("C3", 4), ("A2", 4), ("F2", 4), ("G2", 4)]

_WARM_MEL = [  # 温馨：F 大调柔和
    ("A4", 1), ("C5", 1), ("F5", 2), ("E5", 1), ("D5", 1), ("C5", 2),
    ("A4", 1), ("B4", 1), ("D5", 2), ("C5", 4),
]
_WARM_BASS = [("F2", 2), ("C3", 2), ("D2", 2), ("A2", 2), ("F2", 2), ("C3", 2)]

_PHRASES = {
    "cheerful": (_CHEERFUL_MEL, _CHEERFUL_BASS, 132, "triangle", "sine"),
    "playful": (_PLAYFUL_MEL, _PLAYFUL_BASS, 140, "square", "triangle"),
    "gentle": (_GENTLE_MEL, _GENTLE_BASS, 68, "sine", "sine"),
    "warm": (_WARM_MEL, _WARM_BASS, 88, "triangle", "sine"),
}


def render_bgm(mood: str, duration: float, out_path: str | None = None) -> str:
    """合成指定风格的原创 BGM，返回 WAV 路径（时长≈duration 秒）。"""
    mel, bass, bpm, lead_wave, bass_wave = _PHRASES.get(mood, _PHRASES["warm"])
    beat = 60.0 / bpm
    total = max(1, int(SR * duration))
    buf = np.zeros(total, dtype=np.float64)

    # 主旋律与贝斯按循环乐句铺满
    for track, wave_kind, amp, octave_shift in (
        (mel, lead_wave, 0.42, 0),
        (bass, bass_wave, 0.30, 0),
    ):
        t = 0.0
        idx = 0
        while t < duration:
            name, beats = track[idx % len(track)]
            freq = _N.get(name, 440.0)
            if octave_shift:
                freq *= 2 ** octave_shift
            _place(buf, _tone(freq, beats * beat * 0.92, wave_kind, amp), t)
            t += beats * beat
            idx += 1

    # 和声垫：每小节一个柔和三和弦（根-三-五，低响度铺底）
    chord_map = {"cheerful": ["C4", "E4", "G4"], "playful": ["C4", "E4", "G4"],
                 "gentle": ["C4", "E4", "G4"], "warm": ["F4", "A4", "C5"]}
    chord = chord_map.get(mood, chord_map["warm"])
    bar = beat * 4
    t = 0.0
    while t < duration:
        for nm in chord:
            _place(buf, _tone(_N[nm], min(bar * 0.95, duration - t), "sine", 0.10), t)
        t += bar

    # 归一化到舒服响度（峰值 -6dB 左右），远高于旧版 -30dB 的「听不见」
    peak = np.max(np.abs(buf)) or 1.0
    buf = buf / peak * 0.5
    buf = np.clip(buf, -1.0, 1.0)

    stereo = np.repeat(buf[:, None], 2, axis=1)
    pcm = (stereo * 32767).astype(np.int16)

    out = out_path or str(Path(settings.VLOG_OUTPUT_DIR or "/tmp") / f"bgm_{mood}.wav")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    logger.info(f"BGM 合成: mood={mood} {duration:.1f}s → {out}")
    return out


# ─── 选曲（模型优先，规则兜底）────────────────────────────────────────────
def _mood_by_rules(segments: list[dict]) -> str:
    """按当日行为分布选曲：玩耍/探索多→欢快；休息多→舒缓；异常→温馨安抚。"""
    from .behavior_store import BEHAVIOR_ZH  # 局部引入避免环

    counts: dict[str, int] = {}
    alert_any = False
    for seg in segments:
        b = seg.get("behavior", "resting")
        counts[b] = counts.get(b, 0) + 1
        if seg.get("alert"):
            alert_any = True
    active = counts.get("playing", 0) + counts.get("exploring", 0) + counts.get("walking", 0)
    rest = counts.get("resting", 0) + counts.get("inactive", 0)
    if alert_any:
        return "warm"
    if active >= rest * 2 and active >= 2:
        return "playful" if counts.get("playing", 0) >= 2 else "cheerful"
    if rest >= active * 2 and rest >= 2:
        return "gentle"
    return "cheerful" if active >= rest else "warm"


def _mood_by_llm(segments: list[dict]) -> str | None:
    """模型选曲：读当日行为摘要挑风格（1 次轻量文本调用）。失败返回 None。"""
    if not settings.MIMO_API_KEY:
        return None
    from . import cat_monitor

    summary = ", ".join(
        f"{s.get('behavior', '?')}×1" for s in segments[:20]
    )
    prompt = (
        "你是宠物短视频的配乐导演。根据猫咪当日行为摘要，从四个原创 BGM 风格中选一个最贴合的。\n"
        f"行为摘要：{summary}\n"
        "风格：cheerful=欢快动漫风（活泼好动的日子）；playful=俏皮（追逐跑跳多）；"
        "gentle=舒缓（以睡觉休息为主）；warm=温馨（平静日常或需要安抚）。\n"
        '只输出纯JSON：{"mood":"cheerful|playful|gentle|warm"}'
    )
    try:
        result = cat_monitor.call_mimo_text(prompt)
        mood = (result or {}).get("mood", "")
        return mood if mood in MOODS else None
    except Exception as e:
        logger.warning(f"BGM 选曲 LLM 失败，走规则兜底: {e}")
        return None


def pick_mood(segments: list[dict], use_llm: bool = True) -> str:
    """按猫咪状态选 BGM 风格：模型优先，规则兜底。"""
    mood = _mood_by_llm(segments) if use_llm else None
    if mood is None:
        mood = _mood_by_rules(segments)
    logger.info(f"BGM 选曲: {mood}（{MOODS.get(mood, mood)}）")
    return mood
