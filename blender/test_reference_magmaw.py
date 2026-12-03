"""[테스트용] 보스 컨셉 레퍼런스 + 페르소나 입력 생성.

실제 사용에서는 사용자가 사진/컨셉 아트(정면, 가능하면 배경 제거 PNG)와 페르소나를 준다.
여기서는 사진이 없어 '디자이너가 준 정면 컨셉 실루엣'을 코드로 그려 파이프라인을 검증한다.
출력: docs/reference/magmaw_front_TEST.png, magmaw_side_TEST.png (측면: 등껍질이 기본 모델보다 10 % 길다), magmaw_persona.json
"""
import json
import os

import numpy as np

from bforge import ref

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DIR = os.path.join(ROOT, "docs", "reference")
os.makedirs(DIR, exist_ok=True)

PERSONA = {
    "name": "Magmaw",
    "kind": "boss",
    "body": "quadruped",
    "role": "brute",
    "element": "fire",
    "traits": ["ancient", "wrathful"],
    "scale": 2.2,
    "habitat": "volcano",
    "story": "칼데라 바닥에서 천 년을 잠든 용암 거북. 등껍질 균열로 마그마가 숨쉬듯 빛나고, "
             "느리지만 내려찍기 한 번에 바닥이 갈라진다. 균열(약점)이 빛날 때가 공격 신호.",
    "reference": {"front": "magmaw_front_TEST.png", "side": "magmaw_side_TEST.png"},
}

W = H = 512
img = np.ones((H, W, 3), np.float32) * np.array([0.85, 0.85, 0.86])     # 단색 배경 (마스크 = 테두리색 차이)
yy, xx = np.mgrid[0:H, 0:W]
# 좌표: x ∈ [-1.6, 1.6] m, z ∈ [0, 3.2] m (아래가 0)
X = (xx / (W - 1)) * 3.2 - 1.6
Z = (1 - yy / (H - 1)) * 3.2


def hexc(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)


SHELL, SKIN, LEG, CRACK = hexc("#2f2622"), hexc("#6a4a30"), hexc("#3a2c24"), hexc("#ffa62b")
legs = ((np.abs(np.abs(X) - 0.98) < 0.22) & (Z < 0.95))
img[legs] = LEG
shell = ((X / 1.32) ** 2 + ((Z - 1.25) / 0.78) ** 2) < 1
img[shell] = SHELL
for cx in (-0.8, -0.4, 0.0, 0.4, 0.8):                                   # 등 가시 (삼각형)
    top = 1.25 + 0.78 * np.sqrt(max(0.0, 1 - (cx / 1.32) ** 2))
    tri = (Z > top - 0.12) & (Z < top + 0.38) & (np.abs(X - cx) < 0.16 * (1 - (Z - (top - 0.12)) / 0.5))
    img[tri] = SHELL
rng = np.random.default_rng(4)
for _ in range(9):                                                       # 균열 (발광 약점)
    p = np.array([rng.uniform(-1.0, 1.0), rng.uniform(1.0, 1.8)])
    d = rng.normal(size=2)
    d /= np.linalg.norm(d)
    for s in np.linspace(0, 0.45, 60):
        q = p + d * s + 0.04 * np.sin(s * 25)
        m = ((X - q[0]) ** 2 + (Z - q[1]) ** 2 < 0.028 ** 2) & shell
        img[m] = CRACK
head = ((X / 0.44) ** 2 + ((Z - 1.0) / 0.38) ** 2) < 1
img[head] = SKIN
jaw = ((X / 0.36) ** 2 + ((Z - 0.72) / 0.14) ** 2) < 1
img[jaw] = SKIN * 0.8
for ex in (-0.17, 0.17):
    img[((X - ex) ** 2 + (Z - 1.1) ** 2) < 0.055 ** 2] = CRACK
ref.save(os.path.join(DIR, "magmaw_front_TEST.png"), img)                # 위쪽 행부터 (ref.save 가 뒤집어 기록)

# ---- 측면 (머리 = 왼쪽, 가로축 = 몸 길이). 등껍질 반길이 1.65 m (모델 기본 1.5 → 보정 루프가 찾아야 함)
SW, SH = 640, 379
img = np.ones((SH, SW, 3), np.float32) * np.array([0.85, 0.85, 0.86])
yy, xx = np.mgrid[0:SH, 0:SW]
Y = (xx / (SW - 1)) * 5.4 - 2.6
Z = (1 - yy / (SH - 1)) * 3.2
for ly in (-1.0, 1.0):
    img[(np.abs(Y - ly) < 0.24) & (Z < 0.95)] = LEG
tail = np.zeros_like(Z, bool)
for k in np.linspace(0, 1, 80):
    cy, cz, r = 1.4 + 1.05 * k, 1.0 - 0.58 * k, 0.26 - 0.22 * k
    tail |= (Y - cy) ** 2 + (Z - cz) ** 2 < r ** 2
img[tail] = SKIN
HL = 1.65
shell = (Y / HL) ** 2 + ((Z - 1.25) / np.where(Z > 1.25, 0.78, 0.43)) ** 2 < 1
img[shell] = SHELL
for cy in (-0.35, 0.45):
    top = 1.25 + 0.78 * np.sqrt(max(0.0, 1 - (cy / HL) ** 2))
    img[(Z > top - 0.12) & (Z < top + 0.38) & (np.abs(Y - cy) < 0.16 * (1 - (Z - (top - 0.12)) / 0.5))] = SHELL
img[((Y + 1.5) / 0.48) ** 2 + ((Z - 1.0) / 0.38) ** 2 < 1] = SKIN
img[((Y + 1.55) / 0.45) ** 2 + ((Z - 0.72) / 0.14) ** 2 < 1] = SKIN * 0.8
img[((Y + 1.9) ** 2 + (Z - 1.1) ** 2) < 0.05 ** 2] = CRACK
for _ in range(9):
    p = np.array([rng.uniform(-1.3, 1.3), rng.uniform(1.0, 1.8)])
    d = rng.normal(size=2)
    d /= np.linalg.norm(d)
    for s in np.linspace(0, 0.45, 60):
        q = p + d * s + 0.04 * np.sin(s * 25)
        img[((Y - q[0]) ** 2 + (Z - q[1]) ** 2 < 0.028 ** 2) & shell] = CRACK
img[((Y + 1.5) / 0.48) ** 2 + ((Z - 1.0) / 0.38) ** 2 < 1] = SKIN                 # 머리는 균열 위에
img[((Y + 1.55) / 0.45) ** 2 + ((Z - 0.72) / 0.14) ** 2 < 1] = SKIN * 0.8
img[((Y + 1.9) ** 2 + (Z - 1.1) ** 2) < 0.05 ** 2] = CRACK
ref.save(os.path.join(DIR, "magmaw_side_TEST.png"), img)
with open(os.path.join(DIR, "magmaw_persona.json"), "w", encoding="utf-8") as f:
    json.dump(PERSONA, f, ensure_ascii=False, indent=1)
a = ref.analyze(os.path.join(DIR, "magmaw_front_TEST.png"))
RESULT = {"reference": ref.public(a)}
print("REFERENCE", json.dumps({k: RESULT["reference"][k] for k in ("aspect", "coverage", "palette")}, ensure_ascii=False))
