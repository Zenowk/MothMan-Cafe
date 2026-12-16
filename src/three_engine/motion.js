/**
 * Deterministic Three.js animation library (easings, pose blending, Timeline, starter clips, and Motion QA telemetry).
 */
const clamp01 = (u) => Math.max(0, Math.min(1, u));

export const EASINGS = {
  linear: (u) => clamp01(u),
  smoothstep: (u) => { const t = clamp01(u); return t * t * (3 - 2 * t); },
  easeInQuad: (u) => { const t = clamp01(u); return t * t; },
  easeOutQuad: (u) => { const t = clamp01(u); return 1 - (1 - t) * (1 - t); },
  easeInOutQuad: (u) => { const t = clamp01(u); return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; },
  easeOutCubic: (u) => { const t = clamp01(u); return 1 - Math.pow(1 - t, 3); },
  easeInOutCubic: (u) => { const t = clamp01(u); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; },
  easeOutBack: (u) => { const t = clamp01(u); const c1 = 1.70158; const c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); },
  easeInExpo: (u) => { const t = clamp01(u); return t === 0 ? 0 : Math.pow(2, 10 * t - 10); },
};

const lerp = (a, b, w) => a + (b - a) * w;
const lerp3 = (a, b, w) => [lerp(a[0], b[0], w), lerp(a[1], b[1], w), lerp(a[2], b[2], w)];

const ZERO_POSE = () => ({
  root_pos: [0, 0, 0],
  root_rot: [0, 0, 0],
  hip_y: 0,
  torso: [0, 0, 0],
  head: [0, 0, 0],
  l_arm: [0, 0, -6],
  r_arm: [0, 0, 6],
  l_leg: [0, 0, 0],
  r_leg: [0, 0, 0],
  face: 'neutral',
});

export function blendPoses(a, b, weight) {
  const w = clamp01(weight);
  const pa = { ...ZERO_POSE(), ...a };
  const pb = { ...ZERO_POSE(), ...b };
  return {
    root_pos: lerp3(pa.root_pos, pb.root_pos, w),
    root_rot: lerp3(pa.root_rot, pb.root_rot, w),
    hip_y: lerp(pa.hip_y, pb.hip_y, w),
    torso: lerp3(pa.torso, pb.torso, w),
    head: lerp3(pa.head, pb.head, w),
    l_arm: lerp3(pa.l_arm, pb.l_arm, w),
    r_arm: lerp3(pa.r_arm, pb.r_arm, w),
    l_leg: lerp3(pa.l_leg, pb.l_leg, w),
    r_leg: lerp3(pa.r_leg, pb.r_leg, w),
    face: w >= 0.5 ? pb.face : pa.face,
  };
}

export function layerPose(base, overlay, mask = ['head', 'l_arm', 'r_arm'], weight = 1.0) {
  const out = { ...ZERO_POSE(), ...base };
  const w = clamp01(weight);
  for (const key of mask) {
    if (overlay[key] === undefined) continue;
    if (Array.isArray(overlay[key])) {
      out[key] = lerp3(out[key], overlay[key], w);
    } else if (typeof overlay[key] === 'number') {
      out[key] = lerp(out[key], overlay[key], w);
    } else if (w >= 0.5) {
      out[key] = overlay[key];
    }
  }
  return out;
}

export function idleBreath(t, { amp = 1.0, rate = 1.8, face = 'neutral' } = {}) {
  const s = Math.sin(t * rate);
  return {
    ...ZERO_POSE(),
    hip_y: 0.014 * amp * s,
    torso: [1.5 * amp * s, 0, 0],
    head: [-1.2 * amp * s, Math.sin(t * 0.7) * 3.0 * amp, 0],
    l_arm: [2.0 * amp * s, 0, -7 - 1.5 * amp * s],
    r_arm: [2.0 * amp * s, 0, 7 + 1.5 * amp * s],
    face,
  };
}

export function walkCycle(t, { speed = 2.6, stride = 32, armSwing = 26, face = 'neutral' } = {}) {
  const ph = t * speed * Math.PI;
  const s = Math.sin(ph);
  const bob = Math.abs(Math.cos(ph)) * 0.06;
  return {
    ...ZERO_POSE(),
    hip_y: bob,
    torso: [4, -s * 5, s * 2],
    head: [-3, s * 3, 0],
    l_arm: [-s * armSwing, 0, -8],
    r_arm: [s * armSwing, 0, 8],
    l_leg: [s * stride, 0, 0],
    r_leg: [-s * stride, 0, 0],
    face,
  };
}

export function turnHead(t, start, dur, fromYaw, toYaw, { pitch = 0, face = 'neutral' } = {}) {
  const u = EASINGS.easeInOutCubic((t - start) / Math.max(0.001, dur));
  return {
    head: [pitch, lerp(fromYaw, toYaw, u), 0],
    torso: [0, lerp(fromYaw, toYaw, EASINGS.smoothstep((t - start - 0.1) / Math.max(0.001, dur))) * 0.25, 0],
    face,
  };
}

export function recoilFear(t, start, dur = 0.7) {
  const u = clamp01((t - start) / Math.max(0.001, dur));
  const e = EASINGS.easeOutBack(Math.min(1, u * 1.4));
  const shiver = Math.sin(t * 28) * 1.5 * u;
  return {
    ...ZERO_POSE(),
    hip_y: -0.06 * e,
    torso: [-14 * e, shiver, 0],
    head: [-8 * e, shiver * 1.4, 0],
    l_arm: [-52 * e, 12 * e, -24 * e],
    r_arm: [-52 * e, -12 * e, 24 * e],
    face: u > 0.15 ? 'scared' : 'neutral',
  };
}

export class Timeline {
  constructor() {
    this.clips = [];
  }
  add(start, end, evalFn, { blend = 0.2, mask = null } = {}) {
    this.clips.push({ start, end, evalFn, blend, mask });
    return this;
  }
  evaluate(t) {
    let pose = ZERO_POSE();
    for (const c of this.clips) {
      if (t < c.start || t > c.end) continue;
      const local = t - c.start;
      const wIn = c.blend > 0 ? EASINGS.smoothstep(local / c.blend) : 1;
      const next = c.evalFn(t, local);
      pose = c.mask ? layerPose(pose, next, c.mask, wIn) : blendPoses(pose, next, wIn);
    }
    return pose;
  }
}

export function sampleTelemetry(avatar, t, flags = {}) {
  const r2d = 180 / Math.PI;
  const rotOf = (o) => [o.rotation.x * r2d, o.rotation.y * r2d, o.rotation.z * r2d];
  const pos = avatar.root.position;
  return {
    t: Number(t.toFixed(4)),
    root_pos: [pos.x, pos.y, pos.z],
    root_yaw: avatar.root.rotation.y * r2d,
    joints: {
      torso: rotOf(avatar.torso),
      head: rotOf(avatar.head),
      l_arm: rotOf(avatar.leftArm),
      r_arm: rotOf(avatar.rightArm),
      l_leg: rotOf(avatar.leftLeg),
      r_leg: rotOf(avatar.rightLeg),
    },
    contacts: {},
    cut: Boolean(flags.cut),
    hold: Boolean(flags.hold),
    impact: Boolean(flags.impact),
  };
}
