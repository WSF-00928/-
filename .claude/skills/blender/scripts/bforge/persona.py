"""페르소나 → 디자인 스펙(측정 목표) → 결과 검사.

페르소나(사람이 쓰는 성격 설명)를 게임 아트 관례로 '측정 가능한 목표'로 바꾼다:
  형태 언어(원·사각·삼각) → 실루엣 종횡비·상체 비중, 원소/성격 → 60-30-10 팔레트·명도 대비·약점 발광색,
  체급 → 키(m), 역할 → 공격 예비동작(텔레그래프) 시간·이동 속도, 서식지 → 지형 팔레트·고저차·식생 밀도.

    p = {"name": "Magmaw", "kind": "boss", "body": "quadruped", "role": "brute", "element": "fire",
         "traits": ["ancient", "wrathful"], "scale": 2.2, "habitat": "volcano"}
    spec = persona.design(p)            # spec["targets"], spec["palette"], spec["rules"]
    ...빌드...
    rep = persona.check(spec, [root], snapshot="out/front.png", clips=CLIPS)   # PASS/FAIL 표
"""
from __future__ import annotations

import colorsys

PLAYER_H = 1.8

# 형태 언어: 원(친근·온화) / 사각(안정·방어·오래됨) / 삼각(공격·교활·민첩)
SHAPE_OF = {"friendly": "circle", "calm": "circle", "playful": "circle", "gentle": "circle", "cute": "circle",
            "stoic": "square", "ancient": "square", "noble": "square", "stubborn": "square", "guardian": "square",
            "wrathful": "triangle", "cunning": "triangle", "cruel": "triangle", "feral": "triangle",
            "aggressive": "triangle", "corrupted": "triangle", "proud": "triangle"}
ROLE_SHAPE = {"tank": "square", "guardian": "square", "brute": "square", "agile": "triangle", "assassin": "triangle",
              "caster": "triangle", "support": "circle", "summoner": "circle"}

# 원소 → 기본 색상(H°)·채도·명도, 강조(약점 발광)
ELEMENT = {"fire": (12, 0.75, 0.30, "#ffb020"), "ice": (200, 0.35, 0.80, "#7fe8ff"), "poison": (95, 0.55, 0.35, "#c6ff3a"),
           "shadow": (265, 0.35, 0.18, "#b05cff"), "nature": (110, 0.45, 0.35, "#ffe066"),
           "lightning": (220, 0.55, 0.30, "#9ad8ff"), "earth": (30, 0.35, 0.35, "#ff8a3a"),
           "water": (195, 0.55, 0.40, "#bff6ff"), "holy": (45, 0.25, 0.85, "#fff2b0"), "none": (25, 0.15, 0.45, "#e8e8e8")}

# 역할 → 텔레그래프(공격 예비동작, s)·회복(s)·이동 속도(체급 1 기준 m/s)
ROLE_TEMPO = {"brute": ((0.8, 1.3), (0.6, 1.2), 1.4), "tank": ((0.9, 1.5), (0.8, 1.4), 1.0),
              "agile": ((0.25, 0.45), (0.2, 0.4), 4.0), "assassin": ((0.2, 0.4), (0.2, 0.4), 4.5),
              "caster": ((0.6, 1.0), (0.4, 0.8), 1.6), "guardian": ((0.8, 1.2), (0.6, 1.0), 1.2),
              "support": ((0.5, 0.9), (0.4, 0.8), 2.0), "summoner": ((0.7, 1.1), (0.5, 0.9), 1.5)}

# 역할 → 이동 Froude 수 Fr = v² / (g · 다리 길이). 동물 보행 관례: 걷기 0.1–0.25, 속보 0.4–1, 달리기 > 1.
# 속도를 다리 길이에 묶어야 거대 보스가 '종종걸음'(짧은 주기)이 되지 않는다.
ROLE_FROUDE = {"brute": 0.12, "tank": 0.10, "guardian": 0.15, "caster": 0.25, "support": 0.3, "summoner": 0.25,
               "agile": 0.9, "assassin": 1.0}
LEG_OF_HEIGHT = {"quadruped": 0.40, "biped": 0.47, "arachnid": 0.85, "serpent": 0.3}
# body 별칭 → (리그 종류, 날개, 다리 수). 높이 = 플레이어 × 체급 × HEIGHT_OF_BODY (등/머리 높이)
BODY_ALIAS = {"quadruped": ("quadruped", False, 4), "beast": ("quadruped", False, 4),
              "dragon": ("quadruped", True, 4), "wyvern": ("quadruped", True, 4), "griffin": ("quadruped", True, 4),
              "arachnid": ("arachnid", False, 8), "spider": ("arachnid", False, 8), "scorpion": ("arachnid", False, 8),
              "insect": ("arachnid", False, 6), "hexapod": ("arachnid", False, 6), "beetle": ("arachnid", False, 6),
              "serpent": ("serpent", False, 0), "snake": ("serpent", False, 0), "naga": ("serpent", False, 0),
              "wasp": ("arachnid", True, 6), "moth": ("arachnid", True, 6), "dragonfly": ("arachnid", True, 6),
              "wyrm": ("serpent", True, 0), "coatl": ("serpent", True, 0), "amphiptere": ("serpent", True, 0),
              "biped": ("biped", False, 2), "humanoid": ("biped", False, 2), "ogre": ("biped", False, 2),
              "troll": ("biped", False, 2), "golem": ("biped", False, 2), "yeti": ("biped", False, 2),
              "minotaur": ("biped", False, 2), "gargoyle": ("biped", True, 2), "demon": ("biped", True, 2),
              "harpy": ("biped", True, 2), "angel": ("biped", True, 2)}
HEIGHT_OF_BODY = {"quadruped": 0.55, "arachnid": 0.4, "serpent": 0.35, "biped": 1.0}
G = 9.81

# story 문장 → 측정 가능한 조정 (키워드는 한국어/영어). 각 항목: (키워드들, 효과, 설명)
#   froude ×k, windup ×k, scale ×k, traits 추가, emissive(강조색 발광 필수), wings
# 표에 없는 표현은 parse_story 가 '미해석 문장' 으로 돌려준다 → 스킬 사용자(Claude)가 읽고 persona['story_effects'] 로
# 같은 효과 어휘를 직접 지정 (근거 문장 포함) → design 이 범위 검사 후 적용하고 규칙에 'LLM 해석' 으로 기록.
STORY_CUES = [
    (("느리", "느린", "느릿", "육중", "무거", "굼뜬", "slow", "lumber", "heavy", "ponderous"),
     {"froude": 0.7, "windup": 1.1}, "느림/육중 → 보행 Fr ×0.7, 예비동작 ×1.1"),
    (("빠르", "빠른", "날렵", "재빠", "민첩", "swift", "fast", "quick", "nimble"),
     {"froude": 1.6, "windup": 0.85}, "빠름/날렵 → 보행 Fr ×1.6, 예비동작 ×0.85"),
    (("천 년", "천년", "고대", "태고", "오래된", "ancient", "primordial", "elder"),
     {"traits": ["ancient"]}, "고대 → trait ancient"),
    (("분노", "격노", "광폭", "wrath", "rage", "fury"), {"traits": ["wrathful"]}, "분노 → trait wrathful"),
    (("교활", "간사", "cunning", "sly"), {"traits": ["cunning"]}, "교활 → trait cunning"),
    (("빛나", "발광", "타오르", "숨쉬듯", "glow", "shine", "pulse"), {"emissive": True}, "빛남 → 강조색 발광 필수"),
    (("신호", "예고", "전조", "telegraph", "warning"), {"windup": 1.1}, "공격 예고 강조 → 예비동작 ×1.1"),
    (("날개", "비행", "날아", "하늘", "wing", "fly", "flight", "soar"), {"wings": True}, "날개/비행 → 날개 리그 + fly 클립"),
    (("거대", "산만", "집채", "거인", "colossal", "giant", "huge", "towering", "massive"),
     {"scale": 1.25, "froude": 0.85}, "거대 → 체급 ×1.25, 보행 Fr ×0.85"),
    (("작은", "새끼", "꼬마", "tiny", "small", "little", "runt"), {"scale": 0.75, "froude": 1.2}, "작음 → 체급 ×0.75, 보행 Fr ×1.2"),
    (("사나", "야생", "흉포", "굶주", "feral", "savage", "ferocious", "hungry"), {"traits": ["feral"], "windup": 0.9},
     "사나움 → trait feral, 예비동작 ×0.9"),
    (("갑옷", "갑각", "철갑", "단단", "armor", "armour", "plated", "carapace"), {"traits": ["armored"], "froude": 0.9},
     "갑옷 → trait armored, 보행 Fr ×0.9"),
    (("부패", "타락", "오염", "저주", "corrupt", "cursed", "blight", "rot"), {"traits": ["corrupted"]}, "타락 → trait corrupted"),
    (("우아", "기품", "위엄", "graceful", "elegant", "regal", "majestic"), {"traits": ["noble"], "windup": 1.05},
     "우아함 → trait noble, 예비동작 ×1.05"),
    (("숨어", "매복", "은신", "그림자", "stealth", "ambush", "lurk", "shadow"), {"traits": ["cunning"], "windup": 0.85},
     "매복 → trait cunning, 예비동작 ×0.85 (짧은 예고)"),
    (("침착", "고요", "느긋", "인내", "calm", "patient", "serene"), {"windup": 1.15}, "침착 → 예비동작 ×1.15"),
    (("돌진", "들이받", "질주", "charge", "rush", "stampede"), {"froude": 1.3}, "돌진 → 보행 Fr ×1.3"),
    (("늙은", "쇠약", "병든", "다친", "old", "frail", "wounded", "sick"), {"froude": 0.8, "windup": 1.1},
     "쇠약 → 보행 Fr ×0.8, 예비동작 ×1.1"),
]
# 효과 범위 (story_effects 직접 지정도 이 안으로 자름)
EFFECT_RANGE = {"froude": (0.3, 3.0), "windup": (0.6, 1.6), "scale": (0.5, 2.0)}


def _sentences(text: str) -> list[str]:
    import re
    return [x.strip() for x in re.split(r"[.!?。\n]+|(?<=[다요])\s", text or "") if x.strip()]


def story_report(text: str) -> dict:
    """문장별 해석 결과: {'matched': [(문장, [근거])], 'unmatched': [문장]} — unmatched 는 Claude 가 읽고
    persona['story_effects'] 로 효과를 지정해야 하는 문장 (키워드 표가 못 읽은 의미)."""
    out = {"matched": [], "unmatched": []}
    for sent in _sentences(text):
        _, why = parse_story(sent, _report=False)
        (out["matched"].append((sent, why)) if why else out["unmatched"].append(sent))
    return out


def apply_effects(eff: dict, extra: dict | None, why: list[str]) -> dict:
    """story_effects(LLM 해석) 를 효과에 합성. 숫자는 EFFECT_RANGE 로 자르고 근거를 규칙에 기록."""
    if not extra:
        return eff
    reason = extra.get("why", "")
    for k in ("froude", "windup", "scale"):
        if k in extra:
            lo, hi = EFFECT_RANGE[k]
            v = min(hi, max(lo, float(extra[k])))
            eff[k] = eff.get(k, 1.0) * v
            why.append(f"LLM 해석 '{reason}' → {k} ×{v:g}" + ("" if v == float(extra[k]) else f" (요청 {extra[k]} 범위 밖 → 자름)"))
    for t in extra.get("traits", []):
        if t not in eff["traits"]:
            eff["traits"].append(t)
            why.append(f"LLM 해석 '{reason}' → trait {t}")
    for k in ("emissive", "wings"):
        if extra.get(k):
            eff[k] = True
            why.append(f"LLM 해석 '{reason}' → {k}")
    return eff


def parse_story(text: str, _report: bool = True) -> tuple[dict, list[str]]:
    """story → (효과 합성, 근거 목록). 키워드 일치 (재현 가능, 보고서에 근거 표시).
    표가 못 읽은 문장은 근거 목록 끝에 '미해석: ...' 으로 남긴다 (Claude 가 story_effects 로 보충)."""
    low = (text or "").lower()
    eff = {"froude": 1.0, "windup": 1.0, "scale": 1.0, "traits": [], "emissive": False, "wings": False}
    why = []
    for keys, e, label in STORY_CUES:
        hit = next((k for k in keys if k in low), None)
        if hit is None:
            continue
        why.append(f"story '{hit}' → {label}")
        eff["froude"] *= e.get("froude", 1.0)
        eff["windup"] *= e.get("windup", 1.0)
        eff["scale"] *= e.get("scale", 1.0)
        eff["traits"] += e.get("traits", [])
        eff["emissive"] |= e.get("emissive", False)
        eff["wings"] |= e.get("wings", False)
    if _report and text:
        for sent in story_report(text)["unmatched"]:
            why.append(f"미해석: '{sent}' (키워드 없음 → 필요하면 persona['story_effects'] 로 지정)")
    return eff, why


def flap_hz(span: float, kind: str) -> float:
    """creature.flap_hz 와 같은 식 (bpy 없이 목표 계산용)."""
    k = 4.0 if kind == "arachnid" else 1.0
    return max(0.4, min(6.0 if kind == "arachnid" else 4.0, k * 2.2 / max(0.3, span) ** 0.5))


# 서식지 → 지형 (팔레트, 고저차 m, 식생 밀도/100 m², 거칠기)
HABITAT = {"volcano": (["#2a2522", "#4a3a33", "#7a3a1c", "#ff6a1a"], 18, 0.2, 0.75),
           "forest": (["#3d4a2a", "#5a6b35", "#6e5638", "#8a9a5b"], 10, 6.0, 0.5),
           "snow": (["#e8eef2", "#b9c6cf", "#6f7f8a", "#3f4a52"], 22, 0.8, 0.35),
           "desert": (["#d9b98a", "#c49a62", "#9a6f44", "#6b4a30"], 8, 0.1, 0.3),
           "swamp": (["#2f3a2a", "#465238", "#3a3326", "#6a7a4a"], 3, 4.0, 0.6),
           "ruins": (["#6f6a62", "#8a847a", "#4f4b45", "#5a6b45"], 6, 1.5, 0.55),
           "cave": (["#2b2a2e", "#45434a", "#5f5a55", "#3a4a5a"], 12, 0.3, 0.7)}


def _hsv_hex(h, s, v) -> str:
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360, max(0, min(1, s)), max(0, min(1, v)))
    return "#%02x%02x%02x" % tuple(int(round(c * 255)) for c in (r, g, b))


def _ref_palette(ra: dict):
    """레퍼런스 팔레트 → (primary, secondary, accent). accent = 밝고 채도 높은 소면적 색 (없으면 None)."""
    import math
    pal = ra["palette"]
    chroma = lambda c: math.hypot(c["lab"][1], c["lab"][2])  # noqa: E731
    acc = max((c for c in pal if c["lab"][0] > 55 and chroma(c) > 35), key=lambda c: chroma(c) * c["lab"][0], default=None)
    body = [c for c in pal if c is not acc]
    prim = body[0]
    dist = lambda a, b: math.dist(a["lab"], b["lab"])  # noqa: E731
    sec = max(body[1:], key=lambda c: dist(c, prim) * (c["share"] ** 0.3), default=prim)
    return prim, sec, acc


def design(p: dict, reference: dict | None = None) -> dict:
    """페르소나 dict → 스펙. 모든 결정에 근거(rule)를 함께 기록해 보고에 사용.
    reference: ref.analyze(정면 사진) 결과 — 주어지면 **사진이 우선**: 팔레트는 사진 색을 60-30-10 역할에 배정,
    실루엣 목표가 사진 실측과 어긋나면 사진 값 ±8 % 로 대체 (페르소나 규칙은 사진에 없는 결정에만 적용).
    절대 크기(체급)·동작 템포·지형은 페르소나가 결정 (사진에서 알 수 없음)."""
    traits = [t.lower() for t in p.get("traits", [])]
    role = p.get("role", "brute")
    kind = p.get("kind", "boss")
    rules = []
    story, story_why = parse_story(p.get("story", ""))
    story = apply_effects(story, p.get("story_effects"), story_why)
    rules += story_why
    traits += [t for t in story["traits"] if t not in traits]
    votes = [SHAPE_OF[t] for t in traits if t in SHAPE_OF] + [ROLE_SHAPE.get(role, "square")] * 2
    shape = max(("square", "triangle", "circle"), key=votes.count)
    rules.append(f"형태 언어 = {shape} (성격 {traits} + 역할 {role} 다수결)")

    scale = float(p.get("scale", 2.5 if kind == "boss" else 1.0)) * story.get("scale", 1.0)
    body_in = str(p.get("body", "biped")).lower()
    body, wings, n_legs = BODY_ALIAS.get(body_in, ("biped", False, 2))
    wings = wings or story["wings"] or bool(p.get("wings"))          # 날개는 모든 체형에 (뿌리 위치는 체형별)
    height = PLAYER_H * scale * HEIGHT_OF_BODY[body]
    rules.append(f"체급 {scale}× 플레이어 → 높이 {height:.2f} m ({body_in} → 리그 {body}"
                 f"{', 날개' if wings else ''}{f', 다리 {n_legs}' if body == 'arachnid' else ''})")
    # 리그 치수 힌트: 다리 길이(= Froude 길이) 가 아래 보행 목표와 같은 값이 되도록
    rig_hint = {"kind": body, "wings": wings, "legs": n_legs}
    lh = height * LEG_OF_HEIGHT.get(body, 0.45)
    span_of = {"quadruped": 2.6, "biped": 1.6, "arachnid": 3.6, "serpent": 3.0}      # 날개폭 / 높이 (곤충은 다리 폭에 묻히지 않게)
    rig_hint["wingspan"] = round(height * span_of[body], 2) if wings else 0.0
    if body == "quadruped":
        rig_hint.update(shoulder_h=round(lh, 3))
    elif body == "biped":
        rig_hint.update(hip_h=round(lh, 3), tail_len=round(lh * 1.2, 2) if p.get("tail") else 0.0)
    elif body == "arachnid":
        rig_hint.update(body_h=round(lh, 3), leg_span=round(height * 4.0, 2))
    elif body == "serpent":
        rig_hint.update(radius=round(lh / 2.4, 3), length=round(height * 5, 2))   # 길이/반지름 ≈ 40
    rules.append(f"리그 힌트 {rig_hint}")

    # 실루엣 목표 (정면 정사영): 사각=넓고 안정, 삼각=상체 비중↑(위협)·뾰족, 원=둥글고 균형
    sil = {"square": {"aspect": (0.85, 1.6), "top_heavy": (1.0, 1.5)},
           "triangle": {"aspect": (0.6, 1.4), "top_heavy": (1.15, 2.2)},
           "circle": {"aspect": (0.75, 1.3), "top_heavy": (0.8, 1.2)}}[shape]
    if body == "quadruped":
        sil = {**sil, "aspect": (sil["aspect"][0], round(sil["aspect"][1] * 1.4, 2))}
    rules.append(f"정면 실루엣 종횡비 {sil['aspect']}, 상체/하체 폭비 {sil['top_heavy']}")

    h, s, v, accent = ELEMENT.get(p.get("element", "none"), ELEMENT["none"])
    if "ancient" in traits:
        s *= 0.75; rules.append("ancient → 채도 ×0.75 (풍화)")
    if "corrupted" in traits:
        s *= 0.6; accent = "#b05cff"; rules.append("corrupted → 채도 ×0.6, 강조색 보라")
    if "wrathful" in traits or kind == "boss":
        v *= 0.85; rules.append("wrathful/보스 → 몸체 명도 ↓ (발광 약점 대비 확보)")
    primary = _hsv_hex(h, s * 0.55, v * 0.9)        # 60%: 몸체 (저채도)
    secondary = _hsv_hex(h + 18, s, v * 1.35)        # 30%: 갑각·장식
    palette = [{"role": "primary", "hex": primary, "share": 0.6},
               {"role": "secondary", "hex": secondary, "share": 0.3},
               {"role": "accent", "hex": accent, "share": 0.1, "emissive": kind == "boss"}]
    rules.append(f"60-30-10 팔레트 {primary}/{secondary}/{accent} — 강조색은 약점·텔레그래프에만 (가독성)")

    tele, rec, _ = ROLE_TEMPO.get(role, ROLE_TEMPO["brute"])
    if "agile" in traits or "feral" in traits:
        tele = (tele[0] * 0.8, tele[1] * 0.8)
    if story["windup"] != 1.0:
        tele = (round(tele[0] * story["windup"], 2), round(tele[1] * story["windup"], 2))
    leg = height * LEG_OF_HEIGHT.get(body, 0.45)
    fr = ROLE_FROUDE.get(role, 0.2) * story["froude"]
    speed = round((fr * G * leg) ** 0.5, 2)
    clips = {"idle": {"loop": True}, "move": {"loop": True, "speed_mps": speed, "froude": (round(fr * 0.6, 3), round(fr * 1.5, 3))},
             "attack": {"windup_s": tele, "recover_s": rec}, "roar": {"duration_s": (1.2, 2.5)},
             "hit": {"duration_s": (0.25, 0.6)}, "death": {"duration_s": (1.5, 3.5)}}
    if wings:   # 날갯짓 주파수 ∝ 1/√(날개폭) (큰 날개 = 느리고 무거운 날갯짓, 곤충형 ×4)
        hz = flap_hz(rig_hint["wingspan"], body)
        clips["fly"] = {"loop": True, "flap_hz": (round(hz * 0.7, 2), round(hz * 1.3, 2))}
        rules.append(f"날개폭 {rig_hint['wingspan']} m → 날갯짓 {hz:.2f} Hz (±30%)")
    rules.append(f"역할 {role} → 공격 예비동작 {tele[0]:.2f}–{tele[1]:.2f}s")
    rules.append(f"보행 Froude {fr:.3f} × 다리 ≈ {leg:.2f} m ({body} 키의 {LEG_OF_HEIGHT.get(body, 0.45):.0%}) → "
                 f"이동 {speed} m/s (v = √(Fr·g·L), 거대할수록 느린 걸음 주기)")

    acc_rng = (0.01, 0.15)
    if reference is not None:
        import numpy as np
        prim, sec, acc = _ref_palette(reference)
        if acc:   # 강조색 면적도 사진 우선 (사진 비중 ×0.4–2.5, 페르소나 기본 1–15 % 와 합집합)
            acc_rng = (round(acc["share"] * 0.4, 4) if acc["share"] >= 0.0125 else 0.0, round(min(0.3, max(0.02, acc["share"] * 2.5)), 3))
            rules.append(f"레퍼런스 우선 강조색 비중: 사진 {acc['share']:.1%} → 목표 {acc_rng[0]:.1%}–{acc_rng[1]:.0%}")
        palette = [{"role": "primary", "hex": prim["hex"], "share": 0.6},
                   {"role": "secondary", "hex": sec["hex"], "share": 0.3},
                   {"role": "accent", "hex": acc["hex"] if acc else accent, "share": 0.1, "emissive": kind == "boss"}]
        rules.append(f"레퍼런스 우선 팔레트: {prim['hex']}({prim['share']:.0%}) / {sec['hex']} / "
                     f"{acc['hex'] if acc else accent + '(페르소나)'}")
        pr = np.array(reference["profile"])
        th = float(pr[:32].mean() / max(1e-6, pr[32:].mean()))
        for key, val in (("aspect", reference["aspect"]), ("top_heavy", th)):
            lo, hi = sil[key]
            if not (lo <= val <= hi):
                sil = {**sil, key: (round(val * 0.92, 3), round(val * 1.08, 3))}
                rules.append(f"레퍼런스 우선 실루엣 {key}: 사진 {val:.2f} 가 형태 언어 기본값 {lo}–{hi} 밖 → 목표 {sil[key]}")
    spec = {"persona": p, "shape": shape, "palette": palette, "rules": rules, "clips": clips,
            "targets": {"height_m": (round(height * 0.9, 2), round(height * 1.1, 2)), "silhouette": sil,
                        "accent_share": acc_rng, "value_contrast": 25.0},
            "story": {"effects": story, "cues": story_why}, "rig": rig_hint}
    if reference is not None and reference.get("value_contrast") is not None and reference["value_contrast"] < 25:
        vc = round(reference["value_contrast"] * 0.8, 1)       # 사진이 저대비(석상·무채색)면 사진 우선
        spec["targets"]["value_contrast"] = vc
        rules.append(f"레퍼런스 우선 명도 대비: 사진 {reference['value_contrast']} L* → 목표 ≥ {vc}")
    if story["emissive"]:
        spec["palette"][2]["emissive"] = True
    if p.get("habitat"):
        pal, relief, veg, rough = HABITAT.get(p["habitat"], HABITAT["ruins"])
        spec["terrain"] = {"palette": pal, "relief_m": relief, "vegetation_per_100m2": veg, "roughness": rough,
                           "arena_radius_m": round(max(12.0, height * 6), 1)}
        rules.append(f"서식지 {p['habitat']} → 지형 고저차 {relief} m, 식생 {veg}/100 m², 아레나 반경 {spec['terrain']['arena_radius_m']} m")
    return spec


# ------------------------------------------------------------------ 검사
def check(spec: dict, objs=None, snapshot: str | None = None, clips: dict | None = None, terrain: dict | None = None) -> dict:
    """스펙 목표 대비 측정. objs: 루트 오브젝트들 (자식 포함 메쉬 AABB), snapshot: ref.snapshot 정면 렌더 경로,
    clips: {"attack": {"windup_s": 0.9, ...}, ...} 실제 만든 값, terrain: terrain.stats() 결과."""
    rows = []

    def row(name, ok, detail):
        rows.append({"check": name, "pass": bool(ok), "detail": detail})
    t = spec["targets"]
    if objs:
        from mathutils import Vector
        import bpy
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        zs = []
        for o in objs:
            for x in [o, *o.children_recursive]:
                if x.type == "MESH" and not x.hide_render:
                    e = x.evaluated_get(dg)
                    zs += [(e.matrix_world @ Vector(c)).z for c in e.bound_box]
        hgt = max(zs) - min(zs) if zs else 0
        lo, hi = t["height_m"]
        row("체급(높이)", lo <= hgt <= hi, f"{hgt:.2f} m (목표 {lo}–{hi})")
    if snapshot:
        from . import ref
        import numpy as np
        a = ref.analyze(snapshot)
        lo, hi = t["silhouette"]["aspect"]
        row("실루엣 종횡비", lo <= a["aspect"] <= hi, f"{a['aspect']} (목표 {lo}–{hi}, 형태 {spec['shape']})")
        pr = np.array(a["profile"])
        th = float(pr[:32].mean() / max(1e-6, pr[32:].mean()))
        lo, hi = t["silhouette"]["top_heavy"]
        row("상체 비중", lo <= th <= hi, f"{th:.2f} (목표 {lo}–{hi})")
        px = ref.load(snapshot)
        m = ref.mask(px)
        L = ref.lab(px[..., :3][m])
        for c in spec["palette"]:
            share = ref.share_of(L, c["hex"], 18.0, glow=c["role"] == "accent" and c.get("emissive", False))
            if c["role"] == "accent":
                lo, hi = t["accent_share"]
                row("강조색 비중(약점)", lo <= share <= hi, f"{c['hex']} {share:.1%} (목표 {lo:.0%}–{hi:.0%})")
            else:
                row(f"{c['role']} 색 존재", share >= c["share"] * 0.25, f"{c['hex']} {share:.1%} (목표 ≥ {c['share'] * 0.25:.0%})")
        lum = L[:, 0]
        contrast = float(np.percentile(lum, 97) - np.median(lum))
        row("명도 대비(약점 가독성)", contrast >= t["value_contrast"], f"{contrast:.0f} L* (목표 ≥ {t['value_contrast']:.0f})")
    if clips:
        for name, want in spec["clips"].items():
            got = clips.get(name)
            if got is None:
                row(f"클립 {name}", False, "없음")
                continue
            if name == "move" and "leg_m" in got and "froude" in want:
                fr = got["speed_mps"] ** 2 / (G * got["leg_m"])
                lo, hi = want["froude"]
                row("보행 Froude (체급 감)", lo <= fr <= hi,
                    f"{fr:.3f} (목표 {lo}–{hi}), 다리 {got['leg_m']:.2f} m, 걸음 주기 {got.get('period_s', 0):.2f} s")
            for key, rng in want.items():
                if key == "froude":
                    continue
                if isinstance(rng, tuple) and key in got:
                    row(f"클립 {name}.{key}", rng[0] - 1e-6 <= got[key] <= rng[1] + 1e-6, f"{got[key]:.2f} (목표 {rng[0]:.2f}–{rng[1]:.2f})")
                elif key == "speed_mps" and key in got:
                    row(f"클립 {name}.speed", abs(got[key] - rng) <= rng * 0.2, f"{got[key]:.2f} m/s (목표 {rng} ±20%)")
            if not any(isinstance(v, tuple) or k == "speed_mps" for k, v in want.items() if k != "froude"):
                row(f"클립 {name}", True, "있음")
    if terrain and "terrain" in spec:
        st = spec["terrain"]
        rel = terrain.get("relief_m", 0)
        row("지형 고저차", st["relief_m"] * 0.6 <= rel <= st["relief_m"] * 1.4, f"{rel:.1f} m (목표 {st['relief_m']} ±40%)")
        veg = terrain.get("vegetation_per_100m2")
        if veg is not None:
            row("식생 밀도", st["vegetation_per_100m2"] * 0.5 <= veg <= st["vegetation_per_100m2"] * 1.5 + 0.05,
                f"{veg:.2f}/100 m² (목표 {st['vegetation_per_100m2']} ±50%)")
        ar = terrain.get("arena_flat_radius_m")
        if ar is not None:
            row("아레나 평탄 반경", ar >= st["arena_radius_m"] * 0.9, f"{ar:.1f} m (목표 ≥ {st['arena_radius_m']})")
    fails = [r for r in rows if not r["pass"]]
    return {"rows": rows, "all_pass": not fails, "failed": [r["check"] for r in fails]}


def table(rep: dict) -> str:
    """보고용 마크다운 표."""
    lines = ["| 결과 | 항목 | 측정 |", "|---|---|---|"]
    lines += [f"| {'PASS' if r['pass'] else 'FAIL'} | {r['check']} | {r['detail']} |" for r in rep["rows"]]
    return "\n".join(lines)
