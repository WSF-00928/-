# 재질 레시피

## 셰이더 빌더 (`mat.Shader`) — 프리셋에 없으면 직접 구성
```python
sh = Shader("CarPaint")
flake = sh.node("ShaderNodeTexVoronoi", Scale=800.0)
sh.link(sh.coords("Object"), "Vector", flake, "Vector")
b = sh.bsdf("#7a0010", 0.35, 0.6, Coat=1.0, Coat_Roughness=0.02)
sh.bump(flake, "Distance", 0.05, target=b)
car_paint = sh.output(b)           # → bpy.types.Material
```
- `node(bl_idname, **inputs_or_props)` — 입력 소켓/노드 속성 모두 kwargs 로
- `link(a, out, b, in)` 소켓은 이름·인덱스·별칭 가능 / `math(op, a, b)` 튜플 `(node, socket)` 로 연결
- `ramp(stops, interpolation)` / `coords(kind, scale, rotation)` / `bump()` / `transparent()` / `output(surface, volume=, displacement=)`

## 스타킹/타이츠 (`mat.stocking`)
원리: 원단을 정면에서 보면 실 사이로 피부가 비치고, 곡면 가장자리에서는 실이 겹쳐 짙어진다.
```
LayerWeight.Facing ^(1/edge_power) → MapRange[base_opacity(데니어) … 1.0] = opacity
Mix(Transparent, Principled(color, sheen, aniso)) by opacity, 미세 니트 범프
```
| 파라미터 | 의미 / 권장 |
|---|---|
| denier | 5 초극세 · 15 시어 · 30–40 세미 · 60+ 불투명 → base_opacity = 0.15+0.0085·D |
| pattern | plain · fishnet(마름모 망, 구멍 완전투명) · rib(골지) · sheer_shine(이방성 광택) |
| gloss | 0 매트 ~ 1 유광 (roughness/specular) |
| edge_power | 클수록 가장자리 짙어지는 폭 넓음 (1.5–3) |
| pattern_scale | 오브젝트 좌표 기준 반복 수 (메쉬 크기 따라 조정, 다리 기준 fishnet 20–60) |

- 반드시 **피부 메쉬 위 별도 메쉬** (같은 메쉬면 피부가 안 비침). `subsurf` → `phys.fit_garment(offset 0.001–0.003)`.
- 상단 밴드/레이스: 같은 프로파일 짧은 튜브 + `denier 60–80, pattern="rib"`.
- 캐릭터 리그 사용 시: garment 에도 같은 Armature 모디파이어를 **Shrinkwrap 앞**에 배치.
- 렌더: Cycles 권장 (투명 바운스 충분). EEVEE 는 `transparent()` 가 Dithered 설정.

## 탄성/질감 소재 요약
| 소재 | 함수 | 핵심 |
|---|---|---|
| 피부 | `skin(tone, sss, pores)` | SSS radius (1,.35,.2), scale .03, Voronoi 모공 범프 |
| 라텍스/PVC | `latex(color, gloss)` | Coat 1, coat roughness .03 |
| 새틴/실크 | `satin` | Anisotropic .8 + Sheen |
| 벨벳 | `velvet` | Sheen 1, roughness .9 |
| 스판/면/데님 | `fabric(weave_scale)` | 대각 직조 범프, sheen .3 |
| 가죽 | `leather` | Voronoi 그레인 범프 + 약한 coat |
| 젤리 | `principled(..., Transmission=.9, Subsurface=.3)` | + `phys.soft_body` |

## 프로시저럴
`wood(light, dark, ring_scale)`, `marble(base, vein)`, `rust(metal_kind, rust_color, amount)`,
`concrete`, `ground(a, b)`, 이미지 PBR `image(color, normal, roughness)` (UV 필요).

## 부분 재질
`mat.assign_by_faces(obj, mat, lambda poly: poly.normal.z > .5)` — 면 조건별 슬롯.
`mat.outline(obj, thickness)` — 반전 헐 외곽선 (툰과 함께).
