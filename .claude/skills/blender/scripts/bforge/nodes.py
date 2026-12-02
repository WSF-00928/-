"""노드 수식 빌더 — 셰이더/Geometry Nodes 공용.

파이썬 연산자로 Math/VectorMath 노드 그래프를 생성한다.

    X = NodeExpr(tree)
    p = X.out(pos_node, "Position")         # 벡터
    d = (p - X.vec(0, 0, 1)).length()        # 스칼라
    m = X.smoothstep(0.2, 0.0, d) * 3.0
    X.link(m, target_node, "Value")

스칼라 ↔ 벡터 혼합 시 스칼라는 자동으로 (s,s,s) 브로드캐스트 (곱셈은 SCALE).
"""
from __future__ import annotations

from typing import Union

Num = Union[int, float]


class E:
    """노드 출력 소켓 래퍼."""
    __slots__ = ("X", "sock")

    def __init__(self, X: "NodeExpr", sock):
        self.X, self.sock = X, sock

    @property
    def is_vec(self) -> bool:
        # 색(RGBA)도 3성분 벡터로 취급 — 스칼라로 보면 휘도로 축약되어 회색이 됨
        return self.sock.type in ("VECTOR", "RGBA")

    # -- 산술
    def __add__(self, o): return self.X._bin("ADD", self, o)
    def __radd__(self, o): return self.X._bin("ADD", o, self)
    def __sub__(self, o): return self.X._bin("SUBTRACT", self, o)
    def __rsub__(self, o): return self.X._bin("SUBTRACT", o, self)
    def __mul__(self, o): return self.X._bin("MULTIPLY", self, o)
    def __rmul__(self, o): return self.X._bin("MULTIPLY", o, self)
    def __truediv__(self, o): return self.X._bin("DIVIDE", self, o)
    def __rtruediv__(self, o): return self.X._bin("DIVIDE", o, self)
    def __pow__(self, o): return self.X.math("POWER", self, o)
    def __neg__(self): return self.X._bin("MULTIPLY", self, -1.0)
    def __lt__(self, o): return self.X.math("LESS_THAN", self, o)
    def __gt__(self, o): return self.X.math("GREATER_THAN", self, o)

    # -- 벡터
    @property
    def x(self): return self.X._sep(self, 0)
    @property
    def y(self): return self.X._sep(self, 1)
    @property
    def z(self): return self.X._sep(self, 2)
    def length(self): return self.X.vmath("LENGTH", self, out=1)
    def normalize(self): return self.X.vmath("NORMALIZE", self)
    def dot(self, o): return self.X.vmath("DOT_PRODUCT", self, o, out=1)
    def cross(self, o): return self.X.vmath("CROSS_PRODUCT", self, o)

    # -- 스칼라 함수
    def abs(self): return self.X.math("ABSOLUTE", self)
    def sqrt(self): return self.X.math("SQRT", self)
    def sin(self): return self.X.math("SINE", self)
    def cos(self): return self.X.math("COSINE", self)
    def exp(self): return self.X.math("EXPONENT", self)
    def fract(self): return self.X.math("FRACT", self)
    def floor(self): return self.X.math("FLOOR", self)
    def clamp(self, lo=0.0, hi=1.0):
        return self.X.math("MAXIMUM", self.X.math("MINIMUM", self, hi), lo)
    def min(self, o): return self.X.math("MINIMUM", self, o)
    def max(self, o): return self.X.math("MAXIMUM", self, o)


class NodeExpr:
    def __init__(self, tree, x0: float = -1200, y0: float = -600):
        self.tree = tree
        self._x, self._y = x0, y0
        self._sep_cache: dict = {}

    # ---------------------------------------------------------- 내부
    def new(self, bl_idname: str, **props):
        n = self.tree.nodes.new(bl_idname)
        n.location = (self._x, self._y)
        self._y -= 160
        if self._y < -3000:
            self._y, self._x = -600, self._x + 220
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def out(self, node, name: str | int = 0) -> E:
        if isinstance(name, int):
            return E(self, node.outputs[name])
        sock = next((s for s in node.outputs if (s.name == name or s.identifier == name)
                     and getattr(s, "enabled", True)), None)
        if sock is None:
            raise KeyError(f"{node.bl_idname}: output '{name}'")
        return E(self, sock)

    def feed(self, sock, v) -> None:
        """입력 소켓에 상수 또는 E 연결."""
        if isinstance(v, E):
            self.tree.links.new(v.sock, sock)
        elif isinstance(v, (tuple, list)) and sock.type != "VECTOR" and sock.type != "RGBA":
            raise TypeError("vector constant fed into scalar socket")
        else:
            sock.default_value = v

    def link(self, v, node, name: str | int) -> None:
        sock = node.inputs[name] if isinstance(name, int) else next(
            s for s in node.inputs if (s.name == name or s.identifier == name) and getattr(s, "enabled", True))
        self.feed(sock, v)

    @staticmethod
    def _isvec(v) -> bool:
        return (isinstance(v, E) and v.is_vec) or isinstance(v, (tuple, list))

    def _bin(self, op: str, a, b) -> E:
        if self._isvec(a) or self._isvec(b):
            if op == "MULTIPLY" and not (self._isvec(a) and self._isvec(b)):
                vec, s = (a, b) if self._isvec(a) else (b, a)
                n = self.new("ShaderNodeVectorMath", operation="SCALE")
                self.feed(n.inputs[0], vec)
                self.feed(n.inputs["Scale"], s)
                return E(self, n.outputs[0])
            if op == "DIVIDE" and self._isvec(a) and not self._isvec(b):
                return self._bin("MULTIPLY", a, 1.0 / b if isinstance(b, (int, float)) else self.math("DIVIDE", 1.0, b))
            return self.vmath(op, self.vec_of(a), self.vec_of(b))
        return self.math(op, a, b)

    def vec_of(self, v):
        if isinstance(v, (int, float)):
            return (float(v),) * 3
        if isinstance(v, E) and not v.is_vec:
            return self.vec(v, v, v)
        return v

    def _sep(self, v: E, i: int) -> E:
        key = id(v.sock)
        n = self._sep_cache.get(key)
        if n is None:
            n = self.new("ShaderNodeSeparateXYZ")
            self.feed(n.inputs[0], v)
            self._sep_cache[key] = n
        return E(self, n.outputs[i])

    # ---------------------------------------------------------- 공개 API
    def math(self, op: str, a, b=None, c=None, clamp=False) -> E:
        n = self.new("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.feed(n.inputs[i], v)
        return E(self, n.outputs[0])

    def vmath(self, op: str, a, b=None, out: int = 0) -> E:
        n = self.new("ShaderNodeVectorMath", operation=op)
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs[1], b)
        return E(self, n.outputs[out])

    def vec(self, x, y, z) -> E:
        n = self.new("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.feed(n.inputs[i], v)
        return E(self, n.outputs[0])

    def value(self, v: float) -> E:
        n = self.new("ShaderNodeValue")
        n.outputs[0].default_value = v
        return E(self, n.outputs[0])

    def map_range(self, v, a0, a1, b0=0.0, b1=1.0, mode="LINEAR", clamp=True) -> E:
        n = self.new("ShaderNodeMapRange", interpolation_type=mode, clamp=clamp)
        for name, val in (("Value", v), ("From Min", a0), ("From Max", a1), ("To Min", b0), ("To Max", b1)):
            sock = next(s for s in n.inputs if s.name == name and s.type == "VALUE")
            self.feed(sock, val)
        return E(self, next(s for s in n.outputs if s.name == "Result"))

    def smoothstep(self, e0, e1, v) -> E:
        """GLSL smoothstep(e0,e1,v) — e0>e1 이면 반전."""
        return self.map_range(v, e0, e1, 0.0, 1.0, "SMOOTHSTEP")

    def mix(self, a, b, t) -> E:
        return a + (b - a) * t if isinstance(a, E) or isinstance(b, E) else self.math("ADD", a, (b - a) * t)

    def noise(self, vector=None, scale=5.0, detail=2.0, roughness=0.5, w=None, dims="3D") -> tuple[E, E]:
        """(fac, color)."""
        n = self.new("ShaderNodeTexNoise", noise_dimensions=dims if w is None else "4D")
        if vector is not None:
            self.feed(n.inputs["Vector"], vector)
        self.feed(n.inputs["Scale"], scale)
        self.feed(n.inputs["Detail"], detail)
        self.feed(n.inputs["Roughness"], roughness)
        if w is not None:
            self.feed(n.inputs["W"], w)
        return E(self, n.outputs[0]), E(self, n.outputs[1])

    def blackbody(self, kelvin) -> E:
        """흑체 복사 색 (셰이더 트리 전용)."""
        n = self.new("ShaderNodeBlackbody")
        self.feed(n.inputs[0], kelvin)
        return E(self, n.outputs[0])
