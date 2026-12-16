"""Reusable parameterized character and creature animation engine (`frame(t)` compatible)."""
from dataclasses import dataclass, field, replace
from math import cos, pi, sin, sqrt
from typing import Callable


def clamp01(u: float) -> float:
    return 0.0 if u <= 0.0 else (1.0 if u >= 1.0 else float(u))


def smoothstep(u: float) -> float:
    u = clamp01(u)
    return u * u * (3.0 - 2.0 * u)


def ease_in_quad(u: float) -> float:
    u = clamp01(u)
    return u * u


def ease_out_quad(u: float) -> float:
    u = clamp01(u)
    return 1.0 - (1.0 - u) * (1.0 - u)


def ease_in_out_cubic(u: float) -> float:
    u = clamp01(u)
    return 4.0 * u * u * u if u < 0.5 else 1.0 - ((-2.0 * u + 2.0) ** 3) / 2.0


def ease_out_cubic(u: float) -> float:
    u = clamp01(u)
    return 1.0 - (1.0 - u) ** 3


def ease_out_back(u: float, overshoot: float = 1.35) -> float:
    u = clamp01(u)
    t = u - 1.0
    return 1.0 + (overshoot + 1.0) * t * t * t + overshoot * t * t


def ease_in_expo(u: float) -> float:
    u = clamp01(u)
    return 0.0 if u == 0.0 else 2.0 ** (10.0 * u - 10.0)


EASINGS: dict[str, Callable[[float], float]] = {
    'linear': clamp01,
    'smoothstep': smoothstep,
    'ease_in_quad': ease_in_quad,
    'ease_out_quad': ease_out_quad,
    'ease_in_out_cubic': ease_in_out_cubic,
    'ease_out_cubic': ease_out_cubic,
    'ease_out_back': ease_out_back,
    'ease_in_expo': ease_in_expo,
    'hold': lambda u: 0.0 if clamp01(u) < 1.0 else 1.0,
}


def _mix(a: float, b: float, w: float) -> float:
    return a + (b - a) * w


def _mix_deg(a: float, b: float, w: float) -> float:
    d = ((b - a + 180.0) % 360.0) - 180.0
    return a + d * w


def _mix_vec(a: tuple[float, ...], b: tuple[float, ...], w: float, *, deg: bool = False) -> tuple[float, ...]:
    fn = _mix_deg if deg else _mix
    return tuple(fn(x, y, w) for x, y in zip(a, b, strict=True))


@dataclass(frozen=True)
class Pose:
    """Articulated joint state and world-space root/contact metadata at a single timestamp."""
    root_pos: tuple[float, float, float] = (0.0, 0.0, 0.0)
    root_rot: tuple[float, float, float] = (0.0, 0.0, 0.0)
    hip_y: float = 0.0
    torso: tuple[float, float, float] = (0.0, 0.0, 0.0)
    head: tuple[float, float, float] = (0.0, 0.0, 0.0)
    l_arm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    r_arm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    l_elbow: float = 0.0
    r_elbow: float = 0.0
    l_leg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    r_leg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    l_knee: float = 0.0
    r_knee: float = 0.0
    expression: str = 'rest'
    contacts: dict[str, dict] = field(default_factory=dict)


def mirror_pose(p: Pose) -> Pose:
    """Flip left/right limb poses and lateral root/torso/head signs cleanly."""
    rx, ry, rz = p.root_pos
    rrx, rry, rrz = p.root_rot
    tx, ty, tz = p.torso
    hx, hy, hz = p.head
    return Pose(
        root_pos=(-rx, ry, rz),
        root_rot=(rrx, -rry, -rrz),
        hip_y=p.hip_y,
        torso=(tx, -ty, -tz),
        head=(hx, -hy, -hz),
        l_arm=(p.r_arm[0], -p.r_arm[1], -p.r_arm[2]),
        r_arm=(p.l_arm[0], -p.l_arm[1], -p.l_arm[2]),
        l_elbow=p.r_elbow,
        r_elbow=p.l_elbow,
        l_leg=(p.r_leg[0], -p.r_leg[1], -p.r_leg[2]),
        r_leg=(p.l_leg[0], -p.l_leg[1], -p.l_leg[2]),
        l_knee=p.r_knee,
        r_knee=p.l_knee,
        expression=p.expression,
        contacts={
            ({'left_foot': 'right_foot', 'right_foot': 'left_foot', 'left_paw': 'right_paw', 'right_paw': 'left_paw'}.get(k, k)): dict(v)
            for k, v in p.contacts.items()
        },
    )


def blend_poses(a: Pose, b: Pose, alpha: float) -> Pose:
    """Interpolate cleanly between two Poses using shortest-path angular blending."""
    w = clamp01(alpha)
    if w <= 0.0:
        return a
    if w >= 1.0:
        return b
    merged_contacts = dict(a.contacts)
    if w >= 0.5:
        merged_contacts.update(b.contacts)
    return Pose(
        root_pos=_mix_vec(a.root_pos, b.root_pos, w),
        root_rot=_mix_vec(a.root_rot, b.root_rot, w, deg=True),
        hip_y=_mix(a.hip_y, b.hip_y, w),
        torso=_mix_vec(a.torso, b.torso, w, deg=True),
        head=_mix_vec(a.head, b.head, w, deg=True),
        l_arm=_mix_vec(a.l_arm, b.l_arm, w, deg=True),
        r_arm=_mix_vec(a.r_arm, b.r_arm, w, deg=True),
        l_elbow=_mix(a.l_elbow, b.l_elbow, w),
        r_elbow=_mix(a.r_elbow, b.r_elbow, w),
        l_leg=_mix_vec(a.l_leg, b.l_leg, w, deg=True),
        r_leg=_mix_vec(a.r_leg, b.r_leg, w, deg=True),
        l_knee=_mix(a.l_knee, b.l_knee, w),
        r_knee=_mix(a.r_knee, b.r_knee, w),
        expression=b.expression if w >= 0.5 else a.expression,
        contacts=merged_contacts,
    )


def layer_pose(base: Pose, overlay: Pose, weight: float, mask: tuple[str, ...] = ('head', 'torso', 'l_arm', 'r_arm', 'l_elbow', 'r_elbow')) -> Pose:
    """Additive/weighted override layer (e.g., upper-body head track or arm reach over a walk cycle)."""
    w = clamp01(weight)
    if w <= 0.0:
        return base
    kw = {}
    for field_name in mask:
        va = getattr(base, field_name)
        vb = getattr(overlay, field_name)
        if isinstance(va, tuple):
            kw[field_name] = tuple(x + y * w for x, y in zip(va, vb, strict=True))
        else:
            kw[field_name] = va + vb * w
    if overlay.expression != 'rest' and w >= 0.5:
        kw['expression'] = overlay.expression
    return replace(base, **kw)


def _kf(keyframes: tuple[tuple[float, Pose, str], ...], u: float) -> Pose:
    """Evaluate a sorted sequence of (normalized_time, Pose, easing_name) keyframes."""
    u = clamp01(u)
    if u <= keyframes[0][0]:
        return keyframes[0][1]
    for i in range(len(keyframes) - 1):
        t0, p0, _ = keyframes[i]
        t1, p1, ease_name = keyframes[i + 1]
        if u <= t1:
            span = max(1e-6, t1 - t0)
            fn = EASINGS.get(ease_name, smoothstep)
            return blend_poses(p0, p1, fn((u - t0) / span))
    return keyframes[-1][1]


def idle_breath(u: float, *, speed: float = 1.0, intensity: float = 1.0, scale: float = 1.0, emotion: str = 'neutral', **_) -> Pose:
    """Subtle asymmetric breathing and micro-weight shift so characters stay alive without robotic oscillation."""
    s = intensity
    phase = 2.0 * pi * (u * speed)
    chest = sin(phase)
    micro = sin(phase * 0.5 + 0.8)
    head_base = (8.0 * s, 0.0, 0.0) if emotion in ('fear', 'sad') else (0.0, 2.0 * micro * s, 1.5 * chest * s)
    arm_base = (6.0 * s, 0.0, 6.0 + 2.0 * chest * s)
    return Pose(
        hip_y=0.02 * s * scale * (0.5 + 0.5 * chest),
        torso=(1.2 * chest * s, 1.5 * micro * s, 0.8 * micro * s),
        head=head_base,
        l_arm=arm_base,
        r_arm=(arm_base[0] - 2.0 * chest * s, 0.0, -6.0 - 2.0 * chest * s),
        expression='fear' if emotion == 'fear' else 'rest',
        contacts={'left_foot': {'planted': True, 'y': 0.0}, 'right_foot': {'planted': True, 'y': 0.0}},
    )


def walk_cycle(u: float, *, speed: float = 1.0, intensity: float = 1.0, scale: float = 1.0,
               target_pos: tuple[float, float, float] | None = None, emotion: str = 'neutral', **_) -> Pose:
    """Coordinated stride, hip bob, spinal counter-twist, and opposite arm swing with contact phases."""
    p = u * speed * 2.0 * pi
    swing = sin(p)
    cos_p = cos(p)
    stride_deg = 28.0 * intensity * (0.75 if emotion == 'creep' else 1.0)
    lean = 10.0 * intensity if emotion == 'creep' else 4.0 * intensity
    arm_amp = 22.0 * intensity
    bob = (abs(sin(p)) * 0.09 - 0.02) * scale * intensity
    rx, ry, rz = target_pos if target_pos is not None else (0.0, 0.0, u * 3.8 * speed * scale)
    l_planted = swing <= 0.15
    r_planted = swing >= -0.15
    return Pose(
        root_pos=(rx, ry, rz),
        hip_y=bob,
        torso=(lean, -4.5 * swing * intensity, 1.8 * cos_p * intensity),
        head=(-lean * 0.5, 3.0 * swing * intensity, 0.0),
        l_arm=(-arm_amp * swing, 0.0, 7.0),
        r_arm=(arm_amp * swing, 0.0, -7.0),
        l_leg=(stride_deg * swing, 0.0, 0.0),
        r_leg=(-stride_deg * swing, 0.0, 0.0),
        l_knee=max(0.0, -24.0 * cos_p * intensity),
        r_knee=max(0.0, 24.0 * cos_p * intensity),
        contacts={
            'left_foot': {'planted': l_planted, 'y': 0.0 if l_planted else 0.16 * scale * max(0.0, swing)},
            'right_foot': {'planted': r_planted, 'y': 0.0 if r_planted else 0.16 * scale * max(0.0, -swing)},
        },
    )


def run_cycle(u: float, *, speed: float = 1.0, intensity: float = 1.0, scale: float = 1.0,
              target_pos: tuple[float, float, float] | None = None, **_) -> Pose:
    """Forward-leaning sprint with strong arm pump, high knees, and double-frequency vertical drop."""
    p = u * speed * 3.2 * pi
    swing = sin(p)
    cos_p = cos(p)
    rx, ry, rz = target_pos if target_pos is not None else (0.0, 0.0, u * 7.2 * speed * scale)
    return Pose(
        root_pos=(rx, ry, rz),
        hip_y=(0.14 * abs(sin(p)) - 0.06) * scale * intensity,
        torso=(16.0 * intensity, -8.0 * swing * intensity, 2.5 * cos_p * intensity),
        head=(-10.0 * intensity, 4.0 * swing * intensity, 0.0),
        l_arm=(-48.0 * swing * intensity + 18.0, 0.0, 12.0),
        r_arm=(48.0 * swing * intensity + 18.0, 0.0, -12.0),
        l_elbow=68.0,
        r_elbow=68.0,
        l_leg=(46.0 * swing * intensity, 0.0, 0.0),
        r_leg=(-46.0 * swing * intensity, 0.0, 0.0),
        l_knee=max(0.0, -52.0 * cos_p * intensity),
        r_knee=max(0.0, 52.0 * cos_p * intensity),
        expression='fear',
        contacts={
            'left_foot': {'planted': swing < -0.35, 'y': max(0.0, 0.35 * scale * (swing + 0.35))},
            'right_foot': {'planted': swing > 0.35, 'y': max(0.0, 0.35 * scale * (0.35 - swing))},
        },
    )


def turn_in_place(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Head leads shoulders and hips settle: avoids spinning a rigid statue."""
    deg = 180.0 * intensity
    return _kf((
        (0.00, Pose(root_rot=(0.0, 0.0, 0.0), torso=(0.0, 0.0, 0.0), head=(0.0, 0.0, 0.0)), 'linear'),
        (0.18, Pose(root_rot=(0.0, deg * 0.06, 0.0), hip_y=-0.07, torso=(4.0, deg * 0.14, 0.0), head=(0.0, deg * 0.42, 0.0), l_leg=(-12.0, 0.0, 0.0)), 'ease_in_quad'),
        (0.62, Pose(root_rot=(0.0, deg * 0.88, 0.0), hip_y=0.04, torso=(-3.0, deg * 0.16, 0.0), head=(0.0, deg * 0.12, 0.0), r_arm=(18.0, 0.0, -12.0)), 'ease_out_cubic'),
        (0.84, Pose(root_rot=(0.0, deg * 1.03, 0.0), hip_y=-0.03, torso=(2.0, -4.0, 0.0), head=(0.0, 0.0, 0.0)), 'ease_out_back'),
        (1.00, Pose(root_rot=(0.0, deg, 0.0), hip_y=0.0, torso=(0.0, 0.0, 0.0), head=(0.0, 0.0, 0.0)), 'smoothstep'),
    ), u)


def sit_to_stand(u: float, *, scale: float = 1.0, **_) -> Pose:
    """Shift CoG forward over feet -> rise -> extend knees -> settle upright."""
    return _kf((
        (0.00, Pose(hip_y=-0.52 * scale, torso=(5.0, 0.0, 0.0), l_leg=(-88.0, 0.0, 0.0), r_leg=(-88.0, 0.0, 0.0), l_knee=88.0, r_knee=88.0), 'linear'),
        (0.24, Pose(hip_y=-0.56 * scale, torso=(26.0, 0.0, 0.0), l_arm=(24.0, 0.0, 12.0), r_arm=(24.0, 0.0, -12.0), l_leg=(-82.0, 0.0, 0.0), r_leg=(-82.0, 0.0, 0.0), l_knee=88.0, r_knee=88.0), 'ease_in_quad'),
        (0.68, Pose(hip_y=-0.10 * scale, torso=(12.0, 0.0, 0.0), l_arm=(14.0, 0.0, 8.0), r_arm=(14.0, 0.0, -8.0), l_leg=(-18.0, 0.0, 0.0), r_leg=(-18.0, 0.0, 0.0), l_knee=22.0, r_knee=22.0), 'ease_out_cubic'),
        (1.00, Pose(hip_y=0.0, torso=(0.0, 0.0, 0.0), l_arm=(4.0, 0.0, 6.0), r_arm=(4.0, 0.0, -6.0)), 'smoothstep'),
    ), u)


def reach_and_grab(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Anticipate shoulder back -> arc right arm toward target -> slight lean -> follow-through."""
    a = intensity
    return _kf((
        (0.00, Pose(), 'linear'),
        (0.20, Pose(torso=(-4.0 * a, -8.0 * a, 0.0), head=(2.0, -4.0 * a, 0.0), r_arm=(-14.0 * a, 0.0, -6.0)), 'ease_in_quad'),
        (0.65, Pose(torso=(10.0 * a, 12.0 * a, 0.0), head=(-4.0, 8.0 * a, 0.0), r_arm=(84.0 * a, 0.0, -8.0), l_arm=(-10.0 * a, 0.0, 10.0)), 'ease_out_cubic'),
        (0.85, Pose(torso=(6.0 * a, 8.0 * a, 0.0), head=(-2.0, 6.0 * a, 0.0), r_arm=(72.0 * a, 0.0, -6.0)), 'ease_out_back'),
        (1.00, Pose(torso=(4.0 * a, 6.0 * a, 0.0), head=(-2.0, 6.0 * a, 0.0), r_arm=(64.0 * a, 0.0, -6.0)), 'smoothstep'),
    ), u)


def open_door(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Reach handle -> twist torso as weight shifts back -> pull door clear -> settle."""
    return _kf((
        (0.00, Pose(), 'linear'),
        (0.25, Pose(torso=(8.0, 10.0, 0.0), r_arm=(68.0 * intensity, 0.0, -8.0), head=(-4.0, 8.0, 0.0)), 'ease_out_cubic'),
        (0.45, Pose(torso=(6.0, 8.0, -4.0), r_arm=(64.0, -16.0, -8.0)), 'ease_in_quad'),
        (0.80, Pose(hip_y=-0.05, torso=(-6.0, -14.0, 0.0), r_arm=(46.0, 0.0, -28.0), l_arm=(-12.0, 0.0, 12.0), head=(2.0, 10.0, 0.0)), 'ease_out_cubic'),
        (1.00, Pose(torso=(0.0, -4.0, 0.0), r_arm=(18.0, 0.0, -10.0)), 'smoothstep'),
    ), u)


def carry_prop(u: float, *, speed: float = 1.0, intensity: float = 1.0, **_) -> Pose:
    """Weighted walk carrying a heavy prop in both solid block arms cleanly in front of chest."""
    base = walk_cycle(u, speed=speed * 0.85, intensity=intensity * 0.75, emotion='creep')
    strain = sin(u * pi * 2.0 * speed) * 2.0 * intensity
    return replace(
        base,
        hip_y=base.hip_y - 0.06,
        torso=(-6.0 * intensity + strain, base.torso[1] * 0.4, base.torso[2]),
        l_arm=(62.0, 0.0, -14.0),
        r_arm=(62.0, 0.0, 14.0),
        l_elbow=48.0,
        r_elbow=48.0,
    )


def point_at(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Sharp purposeful arm raise toward target with torso counterbalance."""
    return _kf((
        (0.00, Pose(), 'linear'),
        (0.18, Pose(torso=(-5.0, -10.0, 0.0), r_arm=(-12.0, 0.0, -8.0)), 'ease_in_quad'),
        (0.55, Pose(torso=(8.0, 12.0, 0.0), head=(0.0, 10.0, 0.0), r_arm=(96.0 * intensity, 0.0, -6.0), l_arm=(-8.0, 0.0, 10.0)), 'ease_out_back'),
        (1.00, Pose(torso=(6.0, 10.0, 0.0), head=(0.0, 10.0, 0.0), r_arm=(90.0 * intensity, 0.0, -6.0)), 'smoothstep'),
    ), u)


def look_around(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Three-beat scan (glance left -> hold -> double-take right) with subtle shoulder follow."""
    a = 34.0 * intensity
    return _kf((
        (0.00, Pose(), 'linear'),
        (0.28, Pose(head=(4.0, -a, 4.0), torso=(2.0, -8.0, 0.0)), 'ease_out_cubic'),
        (0.48, Pose(head=(4.0, -a * 0.9, 4.0), torso=(2.0, -6.0, 0.0)), 'smoothstep'),
        (0.76, Pose(head=(-8.0, a, -4.0), torso=(4.0, 10.0, 0.0), r_arm=(14.0, 0.0, -10.0)), 'ease_out_back'),
        (1.00, Pose(head=(-6.0, a * 0.85, 0.0), torso=(2.0, 8.0, 0.0)), 'smoothstep'),
    ), u)


def fear_recoil(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Jolt backward onto heels, shoulders hunch up, forearms guard chest, trembling hold."""
    s = intensity
    jolt = sin(u * 28.0) * (1.2 if u > 0.45 else 0.0) * s
    pose = _kf((
        (0.00, Pose(), 'linear'),
        (0.14, Pose(hip_y=-0.10 * s, torso=(10.0 * s, 0.0, 0.0), head=(12.0 * s, 0.0, 0.0), l_arm=(18.0, 0.0, 14.0), r_arm=(18.0, 0.0, -14.0)), 'ease_in_quad'),
        (0.36, Pose(hip_y=-0.16 * s, root_pos=(0.0, 0.0, 0.32 * s), torso=(-16.0 * s, 4.0 * s, 0.0), head=(-10.0 * s, 0.0, -6.0 * s), l_arm=(58.0 * s, 0.0, 22.0), r_arm=(58.0 * s, 0.0, -22.0), l_leg=(-20.0, 0.0, 0.0), r_leg=(14.0, 0.0, 0.0), expression='shock'), 'ease_in_expo'),
        (0.70, Pose(hip_y=-0.12 * s, root_pos=(0.0, 0.0, 0.38 * s), torso=(-12.0 * s, 2.0, 0.0), head=(-8.0 * s, 0.0, -4.0 * s), l_arm=(48.0 * s, 0.0, 18.0), r_arm=(48.0 * s, 0.0, -18.0), expression='fear'), 'ease_out_back'),
        (1.00, Pose(hip_y=-0.10 * s, root_pos=(0.0, 0.0, 0.38 * s), torso=(-10.0 * s, 2.0, 0.0), head=(-6.0 * s, 0.0, -3.0 * s), l_arm=(44.0 * s, 0.0, 16.0), r_arm=(44.0 * s, 0.0, -16.0), expression='fear'), 'smoothstep'),
    ), u)
    return replace(pose, torso=(pose.torso[0], pose.torso[1] + jolt, pose.torso[2]))


def shock_freeze(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Deliberate horror freeze: sharp intake jolt followed by locked wide-eyed stillness."""
    return _kf((
        (0.00, Pose(), 'linear'),
        (0.18, Pose(hip_y=0.05 * intensity, torso=(-8.0 * intensity, 0.0, 0.0), head=(-12.0 * intensity, 0.0, 4.0), l_arm=(24.0, 0.0, 16.0), r_arm=(24.0, 0.0, -16.0), expression='gasp'), 'ease_in_expo'),
        (1.00, Pose(hip_y=0.03 * intensity, torso=(-6.0 * intensity, 0.0, 0.0), head=(-10.0 * intensity, 0.0, 4.0), l_arm=(22.0, 0.0, 14.0), r_arm=(22.0, 0.0, -14.0), expression='shock'), 'hold'),
    ), u)


def defensive_brace(u: float, *, intensity: float = 1.0, **_) -> Pose:
    """Low guard stance bracing forward against impact or intruder."""
    return _kf((
        (0.00, Pose(), 'linear'),
        (0.35, Pose(hip_y=-0.22 * intensity, torso=(18.0 * intensity, -8.0, 0.0), head=(-14.0, 6.0, 0.0), l_arm=(66.0, 0.0, -18.0), r_arm=(52.0, 0.0, 14.0), l_leg=(-26.0, 0.0, 6.0), r_leg=(22.0, 0.0, -6.0), expression='focus'), 'ease_out_cubic'),
        (1.00, Pose(hip_y=-0.20 * intensity, torso=(16.0 * intensity, -6.0, 0.0), head=(-12.0, 6.0, 0.0), l_arm=(64.0, 0.0, -16.0), r_arm=(50.0, 0.0, 12.0), l_leg=(-26.0, 0.0, 6.0), r_leg=(22.0, 0.0, -6.0), expression='focus'), 'smoothstep'),
    ), u)


def creature_stalk(u: float, *, speed: float = 1.0, intensity: float = 1.0, scale: float = 1.0, **_) -> Pose:
    """Asymmetric predatory stalk: head locked forward, uneven stride, shoulders rolling."""
    p = u * speed * 2.0 * pi
    lead = sin(p)
    lag = sin(p - 0.55)
    return Pose(
        root_pos=(0.0, 0.0, u * 3.1 * speed * scale),
        hip_y=(-0.38 - 0.08 * cos(2.0 * p)) * scale,
        torso=(42.0 * intensity, 8.0 * lag * intensity, 5.0 * lead * intensity),
        head=(-36.0 * intensity, -6.0 * lag * intensity, 3.0 * lead),
        l_arm=(42.0 + 30.0 * lead * intensity, 0.0, 16.0),
        r_arm=(42.0 - 30.0 * lead * intensity, 0.0, -16.0),
        l_leg=(-34.0 - 24.0 * lead * intensity, 0.0, 6.0),
        r_leg=(-34.0 + 24.0 * lead * intensity, 0.0, -6.0),
        contacts={
            'left_paw': {'planted': lead > 0.25, 'y': 0.0 if lead > 0.25 else 0.22 * scale},
            'right_paw': {'planted': lead < -0.25, 'y': 0.0 if lead < -0.25 else 0.22 * scale},
        },
    )


def creature_crawl(u: float, *, speed: float = 1.0, intensity: float = 1.0, scale: float = 1.0, **_) -> Pose:
    """Low four-point diagonal crawl along floorboards or low furniture clearance."""
    p = u * speed * 2.0 * pi
    s1 = sin(p)
    s2 = cos(p)
    return Pose(
        root_pos=(0.0, 0.0, u * 2.8 * speed * scale),
        hip_y=(-0.85 + 0.04 * abs(s1)) * scale,
        torso=(76.0, 6.0 * s1 * intensity, 4.0 * s2 * intensity),
        head=(-62.0, -5.0 * s1 * intensity, 2.0 * s2),
        l_arm=(85.0 + 26.0 * s1 * intensity, 0.0, 16.0),
        r_arm=(85.0 - 26.0 * s1 * intensity, 0.0, -16.0),
        l_leg=(-64.0 - 20.0 * s1 * intensity, 0.0, 8.0),
        r_leg=(-64.0 + 20.0 * s1 * intensity, 0.0, -8.0),
        contacts={
            'left_paw': {'planted': s1 <= 0.0, 'y': 0.0 if s1 <= 0.0 else 0.14 * scale},
            'right_paw': {'planted': s1 >= 0.0, 'y': 0.0 if s1 >= 0.0 else 0.14 * scale},
            'left_foot': {'planted': s1 >= 0.0, 'y': 0.0 if s1 >= 0.0 else 0.10 * scale},
            'right_foot': {'planted': s1 <= 0.0, 'y': 0.0 if s1 <= 0.0 else 0.10 * scale},
        },
    )


def creature_climb_surface(u: float, *, height: float = 1.75, depth: float = 1.2, intensity: float = 1.0, **_) -> Pose:
    """Twelve-phase articulated climb (e.g., under bed onto mattress): root follows planted limb contacts."""
    return _kf((
        # 1. Crouch beneath surface + 2. Head raise to target
        (0.00, Pose(root_pos=(0.0, 0.0, 0.0), hip_y=-0.92, torso=(76.0, 0.0, 0.0), head=(-58.0, 0.0, 0.0), l_arm=(80.0, 0.0, 16.0), r_arm=(80.0, 0.0, -16.0), contacts={'left_paw': {'planted': True, 'y': 0.0}, 'right_paw': {'planted': True, 'y': 0.0}}), 'linear'),
        # 3. Shift weight backward onto hindquarters before freeing front arm
        (0.14, Pose(root_pos=(0.0, 0.0, -0.18), hip_y=-0.88, torso=(64.0, -6.0, 0.0), head=(-46.0, 0.0, 0.0), l_arm=(66.0, 0.0, 14.0), r_arm=(72.0, 0.0, -14.0), l_leg=(-70.0, 0.0, 8.0), r_leg=(-70.0, 0.0, -8.0), contacts={'left_paw': {'planted': False, 'y': 0.1}, 'right_paw': {'planted': True, 'y': 0.0}}), 'ease_in_quad'),
        # 4. Extend left arm upward toward surface edge + 5. Plant left paw on surface
        (0.32, Pose(root_pos=(0.0, height * 0.18, depth * 0.16), hip_y=-0.64, torso=(46.0, -12.0, 0.0), head=(-32.0, 0.0, 0.0), l_arm=(118.0 * intensity, 0.0, 12.0), r_arm=(58.0, 0.0, -16.0), contacts={'left_paw': {'planted': True, 'y': height}, 'right_paw': {'planted': True, 'y': 0.0}}), 'ease_out_cubic'),
        # 6. Transfer weight onto planted left arm + 7. Pull torso upward
        (0.54, Pose(root_pos=(0.0, height * 0.62, depth * 0.48), hip_y=-0.38, torso=(52.0, 8.0, 0.0), head=(-38.0, 0.0, 0.0), l_arm=(76.0, 0.0, 14.0), r_arm=(110.0 * intensity, 0.0, -12.0), l_leg=(-44.0, 0.0, 8.0), r_leg=(-58.0, 0.0, -8.0), contacts={'left_paw': {'planted': True, 'y': height}, 'right_paw': {'planted': True, 'y': height}}), 'ease_in_out_cubic'),
        # 8. Both arms braced on mattress + 9. Drag hindquarters up over frame edge
        (0.78, Pose(root_pos=(0.0, height * 0.96, depth * 0.86), hip_y=-0.32, torso=(64.0, 0.0, 0.0), head=(-48.0, 0.0, 0.0), l_arm=(64.0, 0.0, 18.0), r_arm=(64.0, 0.0, -18.0), l_leg=(-72.0, 0.0, 10.0), r_leg=(-64.0, 0.0, -10.0), contacts={'left_paw': {'planted': True, 'y': height}, 'right_paw': {'planted': True, 'y': height}}), 'ease_out_cubic'),
        # 10. Settle into supported crouch on top + 11. Lock head/eyes onto threat + 12. Ready for next beat
        (1.00, Pose(root_pos=(0.0, height, depth), hip_y=-0.44, torso=(56.0, 0.0, 0.0), head=(-52.0, 4.0, 0.0), l_arm=(52.0, 0.0, 16.0), r_arm=(52.0, 0.0, -16.0), l_leg=(-52.0, 0.0, 8.0), r_leg=(-52.0, 0.0, -8.0), contacts={'left_paw': {'planted': True, 'y': height}, 'right_paw': {'planted': True, 'y': height}}), 'ease_out_back'),
    ), u)


CLIPS: dict[str, Callable[..., Pose]] = {
    'idle_breath': idle_breath,
    'walk_cycle': walk_cycle,
    'run_cycle': run_cycle,
    'turn_in_place': turn_in_place,
    'sit_to_stand': sit_to_stand,
    'reach_and_grab': reach_and_grab,
    'open_door': open_door,
    'carry_prop': carry_prop,
    'point_at': point_at,
    'look_around': look_around,
    'fear_recoil': fear_recoil,
    'shock_freeze': shock_freeze,
    'defensive_brace': defensive_brace,
    'creature_stalk': creature_stalk,
    'creature_crawl': creature_crawl,
    'creature_climb_surface': creature_climb_surface,
}


@dataclass(frozen=True)
class Clip:
    """Parameterized scheduled action inside a Timeline."""
    action: str | Callable[..., Pose]
    start: float
    duration: float
    speed: float = 1.0
    intensity: float = 1.0
    scale: float = 1.0
    emotion: str = 'neutral'
    target_pos: tuple[float, float, float] | None = None
    target_character: str = ''
    contact_point: tuple[float, float, float] | None = None
    blend_in: float = 0.16
    blend_out: float = 0.16
    loop: bool = False
    mirror: bool = False
    priority: int = 0
    overlay: bool = False
    kwargs: dict = field(default_factory=dict)

    def evaluate_local(self, t: float) -> tuple[Pose, float]:
        if t < self.start or (not self.loop and t > self.start + self.duration):
            return Pose(), 0.0
        elapsed = max(0.0, t - self.start)
        u = ((elapsed / max(1e-6, self.duration)) % 1.0) if self.loop else clamp01(elapsed / max(1e-6, self.duration))
        fn = CLIPS[self.action] if isinstance(self.action, str) else self.action
        pose = fn(
            u,
            speed=self.speed,
            intensity=self.intensity,
            scale=self.scale,
            emotion=self.emotion,
            target_pos=self.target_pos,
            contact_point=self.contact_point,
            **self.kwargs,
        )
        if self.mirror:
            pose = mirror_pose(pose)
        w = 1.0
        if self.blend_in > 0.0 and elapsed < self.blend_in:
            w = min(w, smoothstep(elapsed / self.blend_in))
        if not self.loop and self.blend_out > 0.0 and t > (self.start + self.duration - self.blend_out):
            rem = self.start + self.duration - t
            w = min(w, smoothstep(rem / self.blend_out))
        return pose, w


class Timeline:
    """Layered deterministic animation track evaluator (`evaluate(t)` + Motion QA sampler)."""

    def __init__(self, clips: list[Clip] | tuple[Clip, ...] = (), *, rig_name: str = 'rig', scale: float = 1.0):
        self.clips = sorted(clips, key=lambda c: (c.priority, c.start))
        self.rig_name = rig_name
        self.scale = scale

    def evaluate(self, t: float, base: Pose | None = None) -> Pose:
        current = base or idle_breath(t * 0.5, scale=self.scale)
        for clip in self.clips:
            pose, weight = clip.evaluate_local(t)
            if weight <= 0.0:
                continue
            if clip.overlay:
                current = layer_pose(current, pose, weight)
            else:
                current = blend_poses(current, pose, weight)
        return current

    def sample_telemetry(
        self,
        times: list[float] | tuple[float, ...],
        *,
        rig_type: str = 'R6',
        rig_height: float = 4.0,
        floor_y: float = 0.0,
        cuts: tuple[float, ...] = (),
        holds: tuple[tuple[float, float], ...] = (),
        impacts: tuple[float, ...] = (),
    ) -> dict:
        """Sample per-frame joint/root/contact telemetry for `src/motion_qa.py`."""
        dt_cut = 0.045
        samples = []
        for t in times:
            p = self.evaluate(t)
            is_cut = any(abs(t - c) <= dt_cut for c in cuts)
            is_impact = any(abs(t - im) <= dt_cut for im in impacts)
            is_hold = any(a <= t <= b for a, b in holds)
            contacts_world = {}
            for cname, meta in p.contacts.items():
                foot_x = p.root_pos[0] + (-0.37 * self.scale if 'left' in cname else 0.37 * self.scale)
                foot_z = p.root_pos[2]
                contacts_world[cname] = {
                    'planted': bool(meta.get('planted', False)),
                    'pos': [round(foot_x, 5), round(p.root_pos[1] + float(meta.get('y', 0.0)), 5), round(foot_z, 5)],
                }
            samples.append({
                't': round(float(t), 4),
                'cut': is_cut,
                'impact': is_impact,
                'hold': is_hold,
                'root_pos': [round(v, 5) for v in p.root_pos],
                'root_rot': [round(v, 4) for v in p.root_rot],
                'joints': {
                    'hip_y': round(p.hip_y, 5),
                    'torso': [round(v, 4) for v in p.torso],
                    'head': [round(v, 4) for v in p.head],
                    'l_arm': [round(v, 4) for v in p.l_arm],
                    'r_arm': [round(v, 4) for v in p.r_arm],
                    'l_leg': [round(v, 4) for v in p.l_leg],
                    'r_leg': [round(v, 4) for v in p.r_leg],
                },
                'contacts': contacts_world,
            })
        return {
            'rig_name': self.rig_name,
            'rig_type': rig_type,
            'rig_height': rig_height,
            'floor_y': floor_y,
            'samples': samples,
        }
