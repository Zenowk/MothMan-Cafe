/**
 * Deterministic Three.js animation library: easings, pose blending/layering, smooth keyframe
 * clips (velocity-continuous Hermite splines), a Timeline, reusable acting clips, and Motion QA
 * telemetry. Every function is pure in `t`, so any frame renders the same pose.
 *
 * Pose: { root_pos, root_rot, hip_y, torso, head, l_arm, r_arm, l_elbow, r_elbow,
 *         l_leg, r_leg, l_knee, r_knee, face }  (angles in degrees, [x, y, z]).
 * Arms hang along -Y: negative X swings forward, Z spreads sideways (left arm negative, right positive).
 * Elbows bend forward with negative X; knees bend backward with positive X.
 */
const clamp01 = (u) => Math.max(0, Math.min(1, u));
const lerp = (a, b, w) => a + (b - a) * w;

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
const E = EASINGS;

export const JOINTS = ['torso', 'head', 'l_arm', 'r_arm', 'l_elbow', 'r_elbow', 'l_leg', 'r_leg', 'l_knee', 'r_knee'];

export const ZERO_POSE = () => ({
  root_pos: [0, 0, 0],
  root_rot: [0, 0, 0],
  hip_y: 0,
  torso: [0, 0, 0],
  head: [0, 0, 0],
  l_arm: [0, 0, -6],
  r_arm: [0, 0, 6],
  l_elbow: [-6, 0, 0],
  r_elbow: [-6, 0, 0],
  l_leg: [0, 0, 0],
  r_leg: [0, 0, 0],
  l_knee: [0, 0, 0],
  r_knee: [0, 0, 0],
  face: 'neutral',
});

const mix3 = (a, b, w) => [lerp(a[0] || 0, b[0] || 0, w), lerp(a[1] || 0, b[1] || 0, w), lerp(a[2] || 0, b[2] || 0, w)];
const add3 = (a, b, k = 1) => [(a[0] || 0) + (b[0] || 0) * k, (a[1] || 0) + (b[1] || 0) * k, (a[2] || 0) + (b[2] || 0) * k];

export function blendPoses(a, b, weight) {
  const w = clamp01(weight);
  const pa = { ...ZERO_POSE(), ...a };
  const pb = { ...ZERO_POSE(), ...b };
  const out = {
    root_pos: mix3(pa.root_pos, pb.root_pos, w),
    root_rot: mix3(pa.root_rot, pb.root_rot, w),
    hip_y: lerp(pa.hip_y, pb.hip_y, w),
    face: w >= 0.5 ? pb.face : pa.face,
  };
  for (const k of JOINTS) out[k] = mix3(pa[k], pb[k], w);
  return out;
}

/** Overwrite the masked channels of `base` with `overlay`, weighted. */
export function layerPose(base, overlay, mask = ['head', 'l_arm', 'r_arm', 'l_elbow', 'r_elbow'], weight = 1.0) {
  const out = { ...ZERO_POSE(), ...base };
  const w = clamp01(weight);
  for (const key of mask) {
    if (overlay[key] === undefined) continue;
    if (Array.isArray(overlay[key])) out[key] = mix3(out[key], overlay[key], w);
    else if (typeof overlay[key] === 'number') out[key] = lerp(out[key], overlay[key], w);
    else if (w >= 0.5) out[key] = overlay[key];
  }
  return out;
}

/** Sum two partial deltas channel by channel (no default pose mixed in). */
export function mergeDelta(a, b, k = 1) {
  const out = { ...a };
  for (const key of JOINTS) if (b[key]) out[key] = add3(out[key] || [0, 0, 0], b[key], k);
  if (b.hip_y) out.hip_y = (out.hip_y || 0) + b.hip_y * k;
  return out;
}

/** Add `delta` channels on top of `base` (for breath, tremble, head drift). */
export function addPose(base, delta, k = 1) {
  const out = { ...ZERO_POSE(), ...base };
  for (const key of JOINTS) if (delta[key]) out[key] = add3(out[key], delta[key], k);
  if (delta.hip_y) out.hip_y += delta.hip_y * k;
  return out;
}

// ------------------------------------------------------------------ smooth keyframes

function channelValue(pose, key, i) {
  const v = pose[key];
  if (v === undefined) return undefined;
  return Array.isArray(v) ? v[i] || 0 : v;
}

/**
 * Evaluate keyframes at local time `t`. keys: [[time, partialPose, opts?], ...] sorted by time.
 * Channels interpolate with a velocity-continuous Hermite spline (Catmull-Rom tangents), so motion
 * flows through keys instead of stopping at each one. opts.hold = true pins a key (zero tangent),
 * useful for contacts and deliberate stillness. Missing channels fall back to the base pose.
 */
export function keyframes(t, keys, base = ZERO_POSE()) {
  const out = { ...ZERO_POSE(), ...base };
  if (!keys.length) return out;
  const times = keys.map((k) => k[0]);
  const n = keys.length;
  let i = 0;
  while (i < n - 1 && t >= times[i + 1]) i++;
  const tc = Math.max(times[0], Math.min(times[n - 1], t));
  const i0 = Math.min(i, n - 1);
  const i1 = Math.min(i0 + 1, n - 1);
  const t0 = times[i0], t1 = times[i1];
  const h = Math.max(1e-6, t1 - t0);
  const u = i0 === i1 ? 0 : clamp01((tc - t0) / h);
  const h00 = 2 * u ** 3 - 3 * u ** 2 + 1;
  const h10 = u ** 3 - 2 * u ** 2 + u;
  const h01 = -2 * u ** 3 + 3 * u ** 2;
  const h11 = u ** 3 - u ** 2;

  const allKeys = new Set();
  for (const [, p] of keys) for (const k of Object.keys(p)) allKeys.add(k);
  for (const key of allKeys) {
    if (key === 'face') continue;
    const dims = Array.isArray(ZERO_POSE()[key]) || Array.isArray(keys.find((k) => k[1][key] !== undefined)[1][key]) ? 3 : 1;
    const res = [];
    for (let d = 0; d < dims; d++) {
      const val = (j) => {
        const v = channelValue(keys[j][1], key, d);
        if (v !== undefined) return v;
        // carry the nearest defined value so partial keys don't snap to zero
        for (let s = 1; s < n; s++) {
          const a = channelValue(keys[Math.max(0, j - s)][1], key, d);
          if (a !== undefined) return a;
          const b = channelValue(keys[Math.min(n - 1, j + s)][1], key, d);
          if (b !== undefined) return b;
        }
        return channelValue(out, key, d) || 0;
      };
      const tan = (j) => {
        if (keys[j][2] && keys[j][2].hold) return 0;
        if (j === 0 || j === n - 1) return 0;
        return (val(j + 1) - val(j - 1)) / Math.max(1e-6, times[j + 1] - times[j - 1]);
      };
      const p0 = val(i0), p1 = val(i1);
      res.push(h00 * p0 + h10 * h * tan(i0) + h01 * p1 + h11 * h * tan(i1));
    }
    out[key] = dims === 3 ? res : res[0];
  }
  // Faces switch at keys, never blend.
  for (let j = n - 1; j >= 0; j--) {
    if (keys[j][1].face && t >= times[j]) { out.face = keys[j][1].face; break; }
  }
  return out;
}

// ------------------------------------------------------------------ life layers

/** Breathing + slow head drift; add on top of any held pose so nobody freezes. */
export function breath(t, amp = 1.0, rate = 1.7) {
  const s = Math.sin(t * rate);
  return {
    hip_y: 0.008 * amp * s,
    torso: [1.2 * amp * s, 0, 0],
    head: [-0.9 * amp * s, Math.sin(t * 0.53) * 2.2 * amp, Math.sin(t * 0.37) * 1.2 * amp],
    l_arm: [1.2 * amp * s, 0, -0.8 * amp * s],
    r_arm: [1.2 * amp * s, 0, 0.8 * amp * s],
  };
}

/** Fear tremble: small fast noise on head, arms and torso. */
export function tremble(t, amp = 1.0) {
  const n = (f, p) => Math.sin(t * f + p) * 0.6 + Math.sin(t * f * 1.73 + p * 2.1) * 0.4;
  return {
    torso: [n(23, 0.1) * 0.8 * amp, n(19, 1.2) * 0.6 * amp, 0],
    head: [n(27, 0.7) * 1.4 * amp, n(21, 2.3) * 1.6 * amp, 0],
    l_arm: [n(25, 1.9) * 1.8 * amp, 0, n(29, 0.4) * 1.2 * amp],
    r_arm: [n(24, 2.7) * 1.8 * amp, 0, n(26, 1.1) * 1.2 * amp],
  };
}

// ------------------------------------------------------------------ locomotion

export function idleBreath(t, { amp = 1.0, rate = 1.8, face = 'neutral' } = {}) {
  return { ...addPose(ZERO_POSE(), breath(t, amp, rate)), face };
}

/** Walk cycle with knee lift, heel strike, counter-swinging arms with elbow follow-through. */
export function walkCycle(t, { speed = 1.0, stride = 30, armSwing = 24, face = 'neutral', bounce = 0.05 } = {}) {
  const ph = t * speed * Math.PI * 2 * 0.9; // ~0.9 steps-pairs per second at speed 1
  const s = Math.sin(ph);
  const kneeL = Math.max(0, Math.sin(ph + Math.PI * 0.5)) * 48 * (stride / 30);
  const kneeR = Math.max(0, Math.sin(ph - Math.PI * 0.5)) * 48 * (stride / 30);
  return {
    ...ZERO_POSE(),
    hip_y: -Math.abs(Math.cos(ph)) * bounce,
    torso: [5, -s * 6, s * 1.5],
    head: [-4, s * 3, -s * 1],
    l_arm: [s * armSwing, 0, -7],
    r_arm: [-s * armSwing, 0, 7],
    l_elbow: [-14 - Math.max(0, s) * 18, 0, 0],
    r_elbow: [-14 - Math.max(0, -s) * 18, 0, 0],
    l_leg: [-s * stride, 0, 0],
    r_leg: [s * stride, 0, 0],
    l_knee: [kneeL, 0, 0],
    r_knee: [kneeR, 0, 0],
    face,
  };
}

/** Sleepwalk: arms floating forward, slow shuffling steps, head lolling. */
export function sleepwalk(t, { speed = 0.55, face = 'sleepy' } = {}) {
  const w = walkCycle(t, { speed, stride: 16, armSwing: 0, face, bounce: 0.025 });
  return {
    ...w,
    torso: [3, Math.sin(t * 1.1) * 4, Math.sin(t * 0.8) * 2.5],
    head: [10 + Math.sin(t * 0.9) * 3, Math.sin(t * 0.6) * 6, 8 + Math.sin(t * 0.7) * 4],
    l_arm: [-78 + Math.sin(t * 1.3) * 4, 0, -4],
    r_arm: [-74 + Math.sin(t * 1.3 + 1) * 4, 0, 4],
    l_elbow: [-12, 0, 0],
    r_elbow: [-16, 0, 0],
  };
}

export function turnHead(t, start, dur, fromYaw, toYaw, { pitch = 0, face = 'neutral' } = {}) {
  const u = E.easeInOutCubic((t - start) / Math.max(0.001, dur));
  return {
    head: [pitch, lerp(fromYaw, toYaw, u), 0],
    torso: [0, lerp(fromYaw, toYaw, E.smoothstep((t - start - 0.1) / Math.max(0.001, dur))) * 0.25, 0],
    face,
  };
}

// ------------------------------------------------------------------ acting clips (local time τ)

/** Knock on a door with the right hand: lift, `count` raps on `rate`, lower. */
export function knock(tau, { count = 3, start = 0.25, rate = 0.32, face } = {}) {
  const lift = E.easeOutCubic(tau / 0.35);
  const end = start + count * rate;
  const lower = E.easeInOutCubic((tau - end - 0.25) / 0.45);
  let rap = 0;
  if (tau > start && tau < end) {
    const p = ((tau - start) % rate) / rate;
    rap = p < 0.35 ? E.easeInQuad(p / 0.35) : 1 - E.easeOutCubic((p - 0.35) / 0.65);
  }
  const up = lift * (1 - lower);
  const pose = addPose(ZERO_POSE(), {
    torso: [3 * up + 2 * rap, -6 * up, 0],
    head: [2 * up, -4 * up, 0],
    r_arm: [-82 * up + 10 * rap, 0, -8 * up],
    r_elbow: [-70 * up - 22 * rap, 0, 0],
  });
  if (face) pose.face = face;
  return pose;
}

/** Tap the glass with one finger: slow raise, two light taps, hold. */
export function tapGlass(tau, { taps = 2, start = 0.5, rate = 0.42, face } = {}) {
  const up = E.easeInOutCubic(tau / 0.5);
  let tap = 0;
  if (tau > start && tau < start + taps * rate) {
    const p = ((tau - start) % rate) / rate;
    tap = Math.sin(Math.min(1, p / 0.4) * Math.PI);
  }
  const pose = addPose(ZERO_POSE(), {
    head: [4 * up, 0, 10 * up],
    r_arm: [-88 * up + 6 * tap, 0, -6 * up],
    r_elbow: [-34 * up - 12 * tap, 0, 0],
    torso: [2 * up + 1.5 * tap, 0, 0],
  });
  if (face) pose.face = face;
  return pose;
}

/** Sleepy eye rub with both fists, slumped. */
export function rubEyes(tau, { face = 'sleepy' } = {}) {
  const up = E.easeInOutCubic(tau / 0.6) * (1 - E.easeInOutCubic((tau - 2.2) / 0.6));
  const c = Math.sin(tau * 9) * up;
  return {
    ...ZERO_POSE(),
    hip_y: -0.03 * up,
    torso: [8 * up, 0, 0],
    head: [12 * up, c * 3, 0],
    l_arm: [-120 * up + c * 5, 0, 22 * up],
    r_arm: [-120 * up - c * 5, 0, -22 * up],
    l_elbow: [-118 * up, 0, 0],
    r_elbow: [-118 * up, 0, 0],
    face,
  };
}

/** Point up/ahead with the right arm, head following. */
export function pointAt(tau, { pitch = -40, yaw = 0, face } = {}) {
  const u = E.easeOutBack(tau / 0.45);
  const pose = addPose(ZERO_POSE(), {
    torso: [-4 * u, yaw * 0.25 * u, 0],
    head: [pitch * 0.5 * u, yaw * 0.6 * u, 0],
    r_arm: [(-90 + pitch) * u, yaw * 0.4 * u, 4],
    r_elbow: [-4 * u, 0, 0],
  });
  if (face) pose.face = face;
  return pose;
}

export function wave(tau, { face = 'smile' } = {}) {
  const up = E.easeOutCubic(tau / 0.4);
  const sw = Math.sin(tau * 8) * up;
  return addPose({ ...ZERO_POSE(), face }, {
    head: [0, 0, 6 * up],
    r_arm: [-20 * up, 0, 150 * up],
    r_elbow: [-30 * up + sw * 22, 0, 0],
  });
}

/** Hands clutched at the chest, quick breathing and darting glances. */
export function nervousIdle(t, { face = 'worried' } = {}) {
  const glance = Math.sin(t * 0.9) * 12 + Math.sin(t * 2.3) * 4;
  return addPose({
    ...ZERO_POSE(),
    torso: [4, 0, 0],
    head: [-2, glance, 0],
    l_arm: [-34, 0, 18],
    r_arm: [-34, 0, -18],
    l_elbow: [-96, 0, 0],
    r_elbow: [-96, 0, 0],
    face,
  }, mergeDelta(breath(t, 1.6, 3.2), tremble(t, 0.5)));
}

/** Lean in and whisper with a hand cupped beside the mouth. */
export function whisperLean(tau, { face = 'whisper' } = {}) {
  const u = E.easeInOutCubic(tau / 0.6);
  return addPose({ ...ZERO_POSE(), face }, {
    torso: [12 * u, 0, 0],
    head: [6 * u, 0, -4 * u],
    r_arm: [-38 * u, 0, -24 * u],
    r_elbow: [-118 * u, 0, 0],
    l_arm: [-8 * u, 0, 0],
  });
}

/** Unnatural stillness that slowly tilts the head; for something wrong at the door. */
export function creepTilt(t, { tilt = 16, rate = 0.35, face = 'void' } = {}) {
  const k = Math.sin(t * rate) * 0.5 + 0.5;
  return {
    ...ZERO_POSE(),
    torso: [1, 0, Math.sin(t * 0.21) * 1],
    head: [3, Math.sin(t * 0.17) * 3, tilt * E.smoothstep(k)],
    l_arm: [0, 0, -3],
    r_arm: [0, 0, 3],
    l_elbow: [-4, 0, 0],
    r_elbow: [-4, 0, 0],
    face,
  };
}

/** Reach across and clamp a hand over someone's mouth (right hand), body bracing behind. */
export function coverMouth(tau, { across = 34, lift = -70, elbow = -62, face = 'terror' } = {}) {
  const ant = E.easeInQuad(tau / 0.12) * (1 - E.easeOutCubic((tau - 0.12) / 0.25));
  const go = E.easeOutBack((tau - 0.1) / 0.32);
  return addPose({ ...ZERO_POSE(), face }, mergeDelta({
    hip_y: -0.05 * go,
    torso: [8 * go - 4 * ant, -10 * go, 0],
    head: [10 * go, -8 * go, 0],
    r_arm: [lift * go + 10 * ant, 0, -across * go],
    r_elbow: [elbow * go, 0, 0],
    l_arm: [-46 * go, 0, 6 * go],
    l_elbow: [-60 * go, 0, 0],
    l_knee: [10 * go, 0, 0],
    r_knee: [10 * go, 0, 0],
  }, tremble(tau, 0.7 * go)));
}

/** Startled flinch: snap back, arms up, then a shaky hold. Returns step-back distance in `step`. */
export function flinch(tau, { face = 'terror', back = 0.35 } = {}) {
  const u = E.easeOutBack(tau / 0.3);
  const pose = addPose({ ...ZERO_POSE(), face }, mergeDelta({
    hip_y: -0.07 * u,
    torso: [-14 * u, 0, 0],
    head: [-10 * u, 0, 0],
    l_arm: [-62 * u, 0, 20 * u],
    r_arm: [-62 * u, 0, -20 * u],
    l_elbow: [-80 * u, 0, 0],
    r_elbow: [-80 * u, 0, 0],
    l_leg: [10 * u, 0, 0],
    r_leg: [-16 * u, 0, 0],
    l_knee: [14 * u, 0, 0],
    r_knee: [22 * u, 0, 0],
  }, tremble(tau, 1.0 * u)));
  pose.step = back * E.easeOutCubic(tau / 0.35);
  return pose;
}

/** Kneel/crouch down to something at floor level. */
export function crouch(tau, { depth = 1.0, face } = {}) {
  const u = E.easeInOutCubic(tau / 0.7) * depth;
  const pose = addPose(ZERO_POSE(), {
    hip_y: -0.42 * u,
    torso: [28 * u, 0, 0],
    head: [-14 * u, 0, 0],
    l_leg: [-70 * u, 0, -4],
    r_leg: [-70 * u, 0, 4],
    l_knee: [112 * u, 0, 0],
    r_knee: [112 * u, 0, 0],
    l_arm: [-40 * u, 0, 0],
    r_arm: [-58 * u, 0, 0],
    r_elbow: [-18 * u, 0, 0],
  });
  if (face) pose.face = face;
  return pose;
}

export function recoilFear(t, start, dur = 0.7) {
  const p = flinch(Math.max(0, t - start));
  return { ...p, face: t - start > 0.1 ? 'scared' : 'neutral' };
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
      const wIn = c.blend > 0 ? E.smoothstep(local / c.blend) : 1;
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
      l_elbow: rotOf(avatar.leftElbow),
      r_elbow: rotOf(avatar.rightElbow),
      l_leg: rotOf(avatar.leftLeg),
      r_leg: rotOf(avatar.rightLeg),
      l_knee: rotOf(avatar.leftKnee),
      r_knee: rotOf(avatar.rightKnee),
    },
    contacts: {},
    cut: Boolean(flags.cut),
    hold: Boolean(flags.hold),
    impact: Boolean(flags.impact),
  };
}
