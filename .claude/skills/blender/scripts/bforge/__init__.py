"""bforge — Claude 용 Blender 제어 라이브러리.

빌드 스크립트에서:
    from bforge import *
    reset()
    leg = geo.lathe("Leg", [...])
    mat.assign(leg, mat.stocking(denier=15))
    light.three_point(leg); render.camera(...); render.setup("CYCLES", 64)

모듈:
  core   씬/컬렉션/트랜스폼/색상          geo   메쉬·커브·모디파이어·셰이프키·GN
  mat    셰이더 빌더 + 재질 프리셋         anim  키프레임·루프·노이즈·경로·드라이버
  light  라이트·월드·무드                  fx    불/연기·파티클·폭발·바다·번개·디졸브·블룸
  phys   천·탄성체·강체·의상 피팅·베이크   rig   아마추어·스키닝·IK·포즈·걷기
  render 카메라·렌더 설정·출력·익스포트    report 검증용 씬 리포트
  ── 현실 물리 디테일 ──
  nodes   파이썬 연산자 → 노드 수식 빌더      garment 원단 늘어남·찢어짐·올 나감
  motion  생체역학 보행/달리기/점프/호흡      fire    연소 화학·화염 높이·맥동·확산(산불)
  wind    전역 풍속·풍향·돌풍 → 모든 시스템    water   파동방정식 시뮬·흐름·흡수·액체
  unity   Unity 익스포트 (LOD·콜라이더·휴머노이드·멀티 클립)
  ── 레퍼런스·페르소나·게임 에셋 ──
  ref     사진 ↔ 렌더 정량 비교            persona 페르소나 → 측정 가능한 디자인 스펙·검사
  creature 사족 리그·접지 보행·액션 클립     terrain 지형 → Unity Terrain
"""
from . import anim, compat, core, fx, geo, light, mat, phys, report, render, rig
from . import fire, garment, motion, nodes, unity, unity_kit, water, wind
from . import creature, persona, ref, terrain
from .core import get, hex_color, link, collection, look_at, parent, reset, scene, set_frames, transform

__all__ = ["anim", "compat", "core", "fx", "geo", "light", "mat", "phys", "report", "render", "rig",
           "fire", "garment", "motion", "nodes", "unity", "unity_kit", "water", "wind", "creature", "persona", "ref", "terrain",
           "get", "hex_color", "link", "collection", "look_at", "parent", "reset", "scene", "set_frames",
           "transform"]
__version__ = "2.0.0"
