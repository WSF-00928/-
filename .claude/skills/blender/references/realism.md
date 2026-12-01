# 현실 물리 디테일 레퍼런스

"실제처럼" 요구 시 아래 모델을 사용하고, **검증 지표를 RESULT 에 기록**해 사용자에게 수치로 보고한다.
모든 수식은 SI 단위. Blender 내부 단위가 SI 가 아닌 곳은 보정 계수를 명시했다.

## 1. 캐릭터 모션 — `motion`
| 항목 | 모델 | 코드 |
|---|---|---|
| 보폭 | Alexander(1984) λ/l = 2.3·Fr^0.3, Fr = v²/(g·l) | `gait_params` |
| 걷기↔달리기 | Fr ≈ 0.5 전환, 듀티비 걷기 ~0.6 / 달리기 ~0.33(체공) | `mode="auto"` |
| 발 접지 | 접지 중 접촉점(뒤꿈치→발바닥→볼) 월드 고정, 피벗 회전 | `foot_state` |
| 스윙 | min-jerk 궤적 + 클리어런스 아치, 다리 길이 제약 자동 보정 | |
| 골반 | 걷기 역진자(지지 중간 최고) / 달리기 스프링-질량(최저), sway, 회전, 기울기 | `pelvis` |
| 상체 | 흉곽 역회전, 팔 반대위상+지연, 팔꿈치(달리기 ~90°), 전경사, 머리 안정화 | |
| 점프 | 예비동작 → v0=√(2gh) 탄도 포물선 → 착지 감쇠진동 | `jump` |
| 호흡 | 0.25 Hz 흉곽·어깨, 0.08 Hz 체중 이동 | `idle` |

검증: `motion.gait()` 반환 `foot_slide_max_m`(목표 0), `motion.verify_feet()` → `ik_reach_error_max_m`(목표 <0.005).
참고값: 1.4 m/s 걷기 → 보폭 ~1.3 m, 케이던스 ~110–130 spm / 3.5 m/s 달리기 → 보폭 ~2.2 m, ~170–190 spm.

## 2. 스타킹 늘어남·찢어짐 — `garment` + `mat.stocking(dynamic=True)`
| 현상 | 모델 |
|---|---|
| 착용 전 형상 | `rest_tube(ratio_bottom≈.65, ratio_top≈.56, length_ratio≈.88)` — 실제 니트는 다리보다 가늘고 완만한 테이퍼 |
| 연신비 | GN: (변형 후 면적 / rest 면적) → `stretch` (매 프레임, 아마추어 변형 반영) |
| 비침 | 피복률 c = c0·(s_nom/s)^γ, c0 = 0.15+0.0085·D, s_nom 2.2, γ 0.8 → 허벅지·굽힌 무릎이 더 비침 |
| 시선각 | opacity = c + (1−c)·facing^(1/edge_power) (가장자리 짙음) |
| 구멍 | r(t) = r_max(1−e^{−(t−t0)/τ}) 탄성 반동, 웨일 방향 타원(aspect), 노이즈 가장자리, 말림 변위, 실제 정점 삭제 |
| 올 나감 | L(t) = min(L_max, v_run·(t−t0)), down_bias, 부호 횡거리 `run_s` + 범위 `run_a`, 사다리 가로실(rung) |
| 주변 수축 | 구멍 근처 stretch 완화 → 링 바깥 약간 짙음, 링은 실 뭉침으로 불투명 |

검증: `garment.stretch_stats(obj, frame)` — stretch min/max/mean, tear/run 최소값, 정점 수(삭제 확인).
순서 필수: `subsurf → rest_tube → (armature) → fit_garment → stretch_fx → tear… → mat.stocking(dynamic=True)`.

## 3. 물 — `water`
| 항목 | 모델 |
|---|---|
| 파속 | 중력-모세관 분산 ω² = (gk + σk³/ρ)·tanh(kd) → `phase_speed(λ, depth)` |
| 수치해 | 감쇠 파동방정식 + 약한 복원항, symplectic Euler, CFL ≤ 0.45 자동 서브스텝, GN Simulation+Repeat Zone |
| 충격 | **부피 보존**(적분 0) — 리커 (2−r²/σ²)e^{−r²/2σ²} / 빗방울은 이산 라플라시안형. 단일 부호 충격은 2D 파동방정식에서 링이 생기지 않음(비물리) |
| 빗방울 | 강우강도 mm/h → 2 mm 빗방울 충돌률 /m²/s |
| 물체 | 컬렉션 근접 → 수면 강제 하강 스프링 → 이동 시 근거리 교란 |
| 켈빈 항적 | 깊은 물 분산 ω²=gk 정위상 해: 2r t²−t+r=0 → 횡파 t₁·발산파 t₂, 위상 (g/U²)√(1+t²)(x+yt), 쐐기 19.47°, λ₀=2πU²/g `kelvin_wake` |
| 경계 | 스펀지 흡수층(열린 수면) / 반사 |
| 흐름 | 2-위상 flow-map 이류 (맥동 없음), 장애물 하류 거품 꼬리 `flow_obstacles` |
| 광학 | IOR 1.333, Beer–Lambert 흡수 볼륨, MNEE 커스틱 `enable_caustics` |
| 바다 | Ocean JONSWAP + `wind.apply_ocean` (풍속·풍향·fetch·백파) |

검증: `obj["bforge_ripple"]` (c, dx, substeps), 프레임별 h 최소/최대(양·음 모두 존재해야 정상 파문),
`obj["bforge_kelvin"]` (U, λ₀) + `wake_h` 속성에서 측정한 쐐기각 = 19.47° (실측 확인).
**프리뷰 전 `--bake` 필수** (시뮬레이션은 프레임 순차 진행 필요).

## 4. 바람 — `wind`
| 항목 | 모델 |
|---|---|
| 풍향 | 기상 관례(불어오는 방위) `from_deg`, 0=북 |
| 세기 | 동압 q=½ρU², Blender strength = 0.1·q (보정) / `beaufort(n)` |
| 돌풍·난류 | 세기 노이즈(gust_period), 풍향 ±20°·turbulence, TURBULENCE 필드 |
| 천 | force field 자동 반응. 깃발은 정점질량 0.012 보정(12 m/s 에서 수평 비행) |
| 식생 | 외팔보 처짐 형상 (z/h)²(6−4z/h+(z/h)²)/3 × q/stiffness + 고유진동 `sway` |
| 비 | 종단속도 ~9 m/s + 수평 풍속 이류 → 기울기 atan(U/9) `apply_particles` |
| 화염 | tanθ = U/√(gD) `fire.flame(wind="scene")` |

## 5. 불 — `fire`
| 항목 | 모델 |
|---|---|
| 화염 높이 | Heskestad L = 0.235·Q^{2/5} − 1.02·D |
| 맥동 | f = 1.5/√D Hz (화염 끝 높이·광원 깜빡임 동기) |
| 색 | 그을음 흑체 T(연료별) + 청색 화학발광(CH*, C2) 기저부 + 금속 방출선(불꽃 반응) |
| 연료 | wood/paper/grass/gasoline/diesel/ethanol/methanol/methane/propane/hydrogen/candle/magnesium |
| 첨가물 | sodium 황 · lithium 진홍 · strontium 적 · calcium 주황 · copper 청록 · boron 녹 · barium 연두 · potassium 연보라 · cesium 청자 · rubidium 적자 |
| 광원 | 복사출력 χr·Q → Blender W (×0.004, 확산 전선은 ×0.0001) |
| 전선 화염 높이 | D = 화염 깊이 ≈ R·τ (0.3–3 m) → Heskestad |
| 확산 | Rothermel 형태 R = R0(1+φw+φs)ηM, 바람 cos⁺ 가중·역풍 감속·오르막 가속, Dijkstra → `ignite_t` |
| 연소 단계 | burn=(t−ignite_t)/τ : 예열 갈변 → 화염(볼륨 전선) → 잉걸(흑체 ~1100→800 K, 균열 마스크) → 탄화 → 회백색 재 |

검증: `fire.flame()` → height/Q_kw/puff_hz/tilt_deg, `fire.spread()` → head_rate_mps, burn_time_s, reached/total.
`time_scale` 로 연출 가속 시 반드시 사용자에게 배속을 명시.

## 보정 계수 요약 (SI ↔ Blender)
| 대상 | 계수 | 근거 |
|---|---|---|
| WIND strength | 0.1·q | 12 m/s 천/파티클 거동 실측 맞춤 |
| 깃발 정점 질량 | 0.012 kg | 12 m/s 수평 비행 |
| 화염 광원 W | 0.004·χr·Q[W] | AgX 기준 노출 |
| 화재 전선 광원 | 0.0001 (상한 6 kW) | 넓은 면광원 과노출 방지 |
