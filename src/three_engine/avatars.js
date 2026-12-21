/**
 * Roblox-style block avatars for Three.js.
 *
 * - Bevelled block parts (rounded edges catch light like Roblox avatars).
 * - Painted clothing: CanvasTexture shirts and pants (hoodie, stripes, pajama, raincoat, plaid, tee, jeans).
 * - Elbows and knees: two-segment limbs, so poses can bend (`l_elbow`, `r_elbow`, `l_knee`, `r_knee`).
 * - Faces render on the head's front (+Z) face as a CanvasTexture, flush and lit by the scene.
 *
 * Pose angles are degrees [x, y, z]. Arms hang along -Y; negative X swings a limb forward.
 */
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

// ---------------------------------------------------------------- geometry

const GEO_CACHE = new Map();

/** Box with rounded edges: spherify vertices outside the inner box onto radius r. UVs stay per face. */
export function roundedBox(w, h, d, r = 0.05, seg = 5) {
  const key = `${w.toFixed(3)}|${h.toFixed(3)}|${d.toFixed(3)}|${r.toFixed(3)}|${seg}`;
  if (GEO_CACHE.has(key)) return GEO_CACHE.get(key);
  const geo = new THREE.BoxGeometry(w, h, d, seg, seg, seg);
  const pos = geo.attributes.position;
  const hx = w / 2 - r, hy = h / 2 - r, hz = d / 2 - r;
  const v = new THREE.Vector3();
  const inner = new THREE.Vector3();
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    inner.set(
      Math.max(-hx, Math.min(hx, v.x)),
      Math.max(-hy, Math.min(hy, v.y)),
      Math.max(-hz, Math.min(hz, v.z)),
    );
    const dir = v.clone().sub(inner);
    if (dir.lengthSq() > 1e-12) {
      dir.normalize().multiplyScalar(r);
      v.copy(inner).add(dir);
      pos.setXYZ(i, v.x, v.y, v.z);
    }
  }
  geo.computeVertexNormals();
  GEO_CACHE.set(key, geo);
  return geo;
}

function mesh(geo, mat, cast = true) {
  const m = new THREE.Mesh(geo, mat);
  m.castShadow = cast;
  m.receiveShadow = true;
  return m;
}

// ---------------------------------------------------------------- color helpers

function shade(hex, k) {
  const c = new THREE.Color(hex);
  if (k < 0) c.lerp(new THREE.Color('#000000'), -k);
  else c.lerp(new THREE.Color('#ffffff'), k);
  return `#${c.getHexString()}`;
}

function canvas(w = 256, h = 256) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return [c, c.getContext('2d')];
}

function tex(c) {
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

// ---------------------------------------------------------------- clothing

/**
 * Paint one clothing panel. part: 'front' | 'back' | 'side' | 'sleeve' | 'top' | 'leg' | 'legFront'.
 * cloth: { color, accent, pattern, print, trim }.
 */
function paintCloth(g, W, H, cloth, part) {
  const base = cloth.color || '#3a4a6a';
  const accent = cloth.accent || shade(base, 0.35);
  const pat = cloth.pattern || 'plain';
  g.fillStyle = base;
  g.fillRect(0, 0, W, H);

  if (pat === 'stripes' || pat === 'pajama_stripes') {
    const n = 7;
    g.fillStyle = accent;
    for (let i = 0; i < n; i++) {
      if (i % 2) g.fillRect(0, (i * H) / n, W, H / n);
    }
  } else if (pat === 'plaid') {
    g.globalAlpha = 0.55;
    g.fillStyle = accent;
    for (let i = 0; i < 6; i++) {
      g.fillRect((i * W) / 6, 0, W / 14, H);
      g.fillRect(0, (i * H) / 6, W, H / 14);
    }
    g.globalAlpha = 1;
  } else if (pat === 'pajama') {
    // Little moons and stars on a soft base.
    g.fillStyle = accent;
    const rng = mulberry(7 + W + H + part.length);
    for (let i = 0; i < 14; i++) {
      const x = rng() * W, y = rng() * H, s = 6 + rng() * 6;
      if (i % 3 === 0) {
        g.beginPath();
        g.arc(x, y, s, 0, Math.PI * 2);
        g.fill();
        g.fillStyle = base;
        g.beginPath();
        g.arc(x + s * 0.45, y - s * 0.3, s * 0.85, 0, Math.PI * 2);
        g.fill();
        g.fillStyle = accent;
      } else {
        star(g, x, y, s * 0.8);
      }
    }
  }

  // Soft fabric shading so flat colors read as cloth.
  const grad = g.createLinearGradient(0, 0, 0, H);
  grad.addColorStop(0, 'rgba(255,255,255,0.06)');
  grad.addColorStop(1, 'rgba(0,0,0,0.16)');
  g.fillStyle = grad;
  g.fillRect(0, 0, W, H);

  const dark = shade(base, -0.45);
  const trim = cloth.trim || shade(base, -0.25);

  if (part === 'front' || part === 'back') {
    // Ribbed hem band
    g.fillStyle = trim;
    g.fillRect(0, H * 0.88, W, H * 0.12);
    g.strokeStyle = 'rgba(0,0,0,0.18)';
    g.lineWidth = 2;
    for (let x = 4; x < W; x += 8) {
      g.beginPath();
      g.moveTo(x, H * 0.88);
      g.lineTo(x, H);
      g.stroke();
    }
  }

  if (part === 'front') {
    if (pat === 'hoodie' || cloth.style === 'hoodie') {
      // Kangaroo pocket, drawstrings, neckline
      g.fillStyle = shade(base, -0.12);
      g.beginPath();
      g.moveTo(W * 0.2, H * 0.86);
      g.lineTo(W * 0.28, H * 0.58);
      g.lineTo(W * 0.72, H * 0.58);
      g.lineTo(W * 0.8, H * 0.86);
      g.closePath();
      g.fill();
      g.strokeStyle = dark;
      g.lineWidth = 4;
      g.stroke();
      g.strokeStyle = cloth.strings || '#f2f2f2';
      g.lineWidth = 7;
      g.lineCap = 'round';
      for (const x of [0.42, 0.58]) {
        g.beginPath();
        g.moveTo(W * x, H * 0.08);
        g.lineTo(W * x, H * 0.36);
        g.stroke();
      }
      g.fillStyle = dark;
      g.beginPath();
      g.ellipse(W / 2, 0, W * 0.2, H * 0.1, 0, 0, Math.PI);
      g.fill();
      if (cloth.print) {
        g.fillStyle = cloth.printColor || '#f4efe4';
        g.font = `900 ${Math.round(H * 0.11)}px "MontserratBlack", sans-serif`;
        g.textAlign = 'center';
        g.fillText(cloth.print, W / 2, H * 0.5);
      }
    } else if (pat === 'raincoat' || cloth.style === 'raincoat') {
      // Placket, snaps, flap pockets, reflective band
      g.fillStyle = shade(base, -0.18);
      g.fillRect(W * 0.47, 0, W * 0.06, H * 0.88);
      g.fillStyle = '#d8d3c4';
      for (let i = 0; i < 4; i++) {
        g.beginPath();
        g.arc(W * 0.5, H * (0.14 + i * 0.19), 6, 0, Math.PI * 2);
        g.fill();
      }
      g.fillStyle = shade(base, -0.15);
      for (const x of [0.12, 0.62]) {
        g.fillRect(W * x, H * 0.6, W * 0.26, H * 0.08);
      }
      g.fillStyle = 'rgba(230,236,240,0.85)';
      g.fillRect(0, H * 0.74, W, H * 0.05);
      // Wet streaks
      g.strokeStyle = 'rgba(255,255,255,0.22)';
      g.lineWidth = 3;
      const rng = mulberry(11);
      for (let i = 0; i < 9; i++) {
        const x = rng() * W, y = rng() * H * 0.6;
        g.beginPath();
        g.moveTo(x, y);
        g.lineTo(x + 2, y + 18 + rng() * 26);
        g.stroke();
      }
    } else if (pat === 'pajama' || pat === 'pajama_stripes' || cloth.style === 'pajama') {
      // Collar and buttons
      g.fillStyle = cloth.trim || '#fff3f6';
      g.beginPath();
      g.moveTo(W * 0.3, 0);
      g.lineTo(W * 0.5, H * 0.2);
      g.lineTo(W * 0.7, 0);
      g.closePath();
      g.fill();
      g.fillStyle = '#ffffff';
      for (let i = 0; i < 4; i++) {
        g.beginPath();
        g.arc(W * 0.5, H * (0.3 + i * 0.15), 7, 0, Math.PI * 2);
        g.fill();
      }
    } else {
      // Tee neckline + optional chest print
      g.fillStyle = dark;
      g.beginPath();
      g.ellipse(W / 2, 0, W * 0.16, H * 0.08, 0, 0, Math.PI);
      g.fill();
      if (cloth.print) {
        g.fillStyle = cloth.printColor || '#f4efe4';
        g.font = `900 ${Math.round(H * 0.12)}px "MontserratBlack", sans-serif`;
        g.textAlign = 'center';
        g.fillText(cloth.print, W / 2, H * 0.45);
      }
    }
  }
  if (part === 'sleeve') {
    g.fillStyle = trim;
    g.fillRect(0, H * 0.9, W, H * 0.1);
    if (pat === 'raincoat' || cloth.style === 'raincoat') {
      g.fillStyle = 'rgba(230,236,240,0.85)';
      g.fillRect(0, H * 0.72, W, H * 0.05);
    }
  }
  if (part === 'leg' || part === 'legFront') {
    if (pat === 'jeans') {
      g.strokeStyle = 'rgba(214,170,90,0.6)';
      g.lineWidth = 2;
      g.setLineDash([6, 5]);
      g.beginPath();
      g.moveTo(W * 0.12, 0);
      g.lineTo(W * 0.12, H);
      g.moveTo(W * 0.88, 0);
      g.lineTo(W * 0.88, H);
      g.stroke();
      g.setLineDash([]);
      g.fillStyle = 'rgba(255,255,255,0.08)';
      g.fillRect(W * 0.25, H * 0.35, W * 0.5, H * 0.25);
    }
    g.fillStyle = trim;
    g.fillRect(0, H * 0.92, W, H * 0.08);
  }
}

function star(g, x, y, r) {
  g.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = (i * Math.PI) / 5 - Math.PI / 2;
    const rr = i % 2 ? r * 0.45 : r;
    g.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr);
  }
  g.closePath();
  g.fill();
}

function mulberry(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const CLOTH_CACHE = new Map();
function clothMat(cloth, part, roughness) {
  const key = JSON.stringify([cloth, part]);
  if (!CLOTH_CACHE.has(key)) {
    const [c, g] = canvas(256, 256);
    paintCloth(g, 256, 256, cloth, part);
    CLOTH_CACHE.set(key, tex(c));
  }
  return new THREE.MeshStandardMaterial({
    map: CLOTH_CACHE.get(key),
    roughness: cloth.gloss ? 0.32 : roughness,
    metalness: 0.0,
  });
}

function asCloth(v, fallback) {
  if (!v) return { color: fallback };
  if (typeof v === 'string') return { color: v };
  return v;
}

// ---------------------------------------------------------------- faces

const FACE_CACHE = new Map();
const INK = '#1b1418';

function drawFaceCanvas(mood = 'neutral', skin = '#f2c9a0') {
  const key = `${mood}|${skin}`;
  if (FACE_CACHE.has(key)) return FACE_CACHE.get(key);
  const [c, g] = canvas(512, 512);
  g.fillStyle = skin;
  g.fillRect(0, 0, 512, 512);
  const grad = g.createLinearGradient(0, 0, 0, 512);
  grad.addColorStop(0, 'rgba(255,255,255,0.05)');
  grad.addColorStop(0.55, 'rgba(0,0,0,0)');
  grad.addColorStop(1, 'rgba(0,0,0,0.12)');
  g.fillStyle = grad;
  g.fillRect(0, 0, 512, 512);
  // Cheek blush
  g.fillStyle = 'rgba(232,120,120,0.16)';
  for (const x of [128, 384]) {
    g.beginPath();
    g.ellipse(x, 318, 46, 26, 0, 0, Math.PI * 2);
    g.fill();
  }

  const eyeY = 236, lx = 170, rx = 342;
  g.lineCap = 'round';
  g.lineJoin = 'round';

  const dotEye = (cx, cy, rX = 30, rY = 42, look = [0, 0]) => {
    g.fillStyle = INK;
    g.beginPath();
    g.ellipse(cx + look[0], cy + look[1], rX, rY, 0, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = '#ffffff';
    g.beginPath();
    g.ellipse(cx + look[0] - rX * 0.3, cy + look[1] - rY * 0.38, rX * 0.32, rY * 0.26, 0, 0, Math.PI * 2);
    g.fill();
  };
  const whiteEye = (cx, cy, rX, rY, pupil, look = [0, 0]) => {
    g.fillStyle = '#fbf8f2';
    g.strokeStyle = INK;
    g.lineWidth = 9;
    g.beginPath();
    g.ellipse(cx, cy, rX, rY, 0, 0, Math.PI * 2);
    g.fill();
    g.stroke();
    dotEye(cx + look[0], cy + look[1], pupil, pupil * 1.1);
  };
  const brow = (cx, cy, tilt, len = 70, w = 15) => {
    // tilt > 0 lifts the inner end (worry); tilt < 0 drops it (anger)
    const inner = cx < 256 ? 1 : -1;
    g.strokeStyle = INK;
    g.lineWidth = w;
    g.beginPath();
    g.moveTo(cx - (len / 2) * inner, cy);
    g.lineTo(cx + (len / 2) * inner, cy - tilt);
    g.stroke();
  };
  const mouthLine = (y, w, curve = 0, lw = 12) => {
    g.strokeStyle = INK;
    g.lineWidth = lw;
    g.beginPath();
    g.moveTo(256 - w / 2, y);
    g.quadraticCurveTo(256, y + curve, 256 + w / 2, y);
    g.stroke();
  };
  const mouthOpen = (y, w, h, teeth = false) => {
    g.fillStyle = '#3a1218';
    g.strokeStyle = INK;
    g.lineWidth = 9;
    g.beginPath();
    g.ellipse(256, y, w / 2, h / 2, 0, 0, Math.PI * 2);
    g.fill();
    g.stroke();
    if (teeth) {
      g.fillStyle = '#fbf6ea';
      g.fillRect(256 - w * 0.36, y - h * 0.42, w * 0.72, h * 0.22);
    }
    g.fillStyle = '#c4505a';
    g.beginPath();
    g.ellipse(256, y + h * 0.24, w * 0.26, h * 0.14, 0, 0, Math.PI * 2);
    g.fill();
  };
  const voidEyes = (speak) => {
    for (const cx of [lx, rx]) {
      const rg = g.createRadialGradient(cx, eyeY, 10, cx, eyeY, 92);
      rg.addColorStop(0, 'rgba(0,0,0,0.55)');
      rg.addColorStop(1, 'rgba(0,0,0,0)');
      g.fillStyle = rg;
      g.beginPath();
      g.arc(cx, eyeY, 92, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = '#000000';
      g.beginPath();
      g.ellipse(cx, eyeY + 6, 62, 74, 0, 0, Math.PI * 2);
      g.fill();
      // Wet catchlights: the only light in the eye is a reflection on its surface.
      g.fillStyle = 'rgba(255,255,255,0.92)';
      g.beginPath();
      g.ellipse(cx - 22, eyeY - 26, 11, 15, -0.5, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = 'rgba(255,255,255,0.55)';
      g.beginPath();
      g.arc(cx + 20, eyeY + 30, 5, 0, Math.PI * 2);
      g.fill();
    }
    if (speak === 'none') return;
    if (speak) {
      g.fillStyle = '#060406';
      g.beginPath();
      g.ellipse(256, 372, 26, 30, 0, 0, Math.PI * 2);
      g.fill();
    } else {
      mouthLine(370, 46, 0, 10);
    }
  };

  switch (mood) {
    case 'smile':
    case 'wide_smile':
      dotEye(lx, eyeY);
      dotEye(rx, eyeY);
      brow(lx, 150, -4);
      brow(rx, 150, -4);
      mouthLine(338, mood === 'wide_smile' ? 170 : 110, 52);
      break;
    case 'worried':
      dotEye(lx, eyeY + 6, 28, 38);
      dotEye(rx, eyeY + 6, 28, 38);
      brow(lx, 160, 26);
      brow(rx, 160, 26);
      mouthLine(372, 80, -26, 11);
      break;
    case 'whisper':
      dotEye(lx, eyeY + 4, 26, 36, [8, 0]);
      dotEye(rx, eyeY + 4, 26, 36, [8, 0]);
      brow(lx, 160, 18);
      brow(rx, 160, 18);
      mouthOpen(370, 34, 30);
      break;
    case 'scared':
      whiteEye(lx, eyeY, 50, 58, 18);
      whiteEye(rx, eyeY, 50, 58, 18);
      brow(lx, 138, 30);
      brow(rx, 138, 30);
      mouthOpen(378, 56, 52);
      break;
    case 'terror':
    case 'shock':
      whiteEye(lx, eyeY, 58, 66, 13);
      whiteEye(rx, eyeY, 58, 66, 13);
      brow(lx, 128, 36);
      brow(rx, 128, 36);
      mouthOpen(388, 92, 80, true);
      break;
    case 'sleepy':
    case 'blink':
      g.strokeStyle = INK;
      g.lineWidth = 13;
      for (const cx of [lx, rx]) {
        g.beginPath();
        g.moveTo(cx - 36, eyeY + 4);
        g.quadraticCurveTo(cx, eyeY + 30, cx + 36, eyeY + 4);
        g.stroke();
      }
      brow(lx, 162, -2);
      brow(rx, 162, -2);
      if (mood === 'sleepy') mouthOpen(368, 30, 34);
      else mouthLine(360, 70, 6);
      break;
    case 'murmur':
      g.strokeStyle = INK;
      g.lineWidth = 13;
      for (const cx of [lx, rx]) {
        g.beginPath();
        g.moveTo(cx - 36, eyeY + 4);
        g.quadraticCurveTo(cx, eyeY + 30, cx + 36, eyeY + 4);
        g.stroke();
      }
      brow(lx, 162, -2);
      brow(rx, 162, -2);
      mouthOpen(368, 46, 44);
      break;
    case 'angry':
      whiteEye(lx, eyeY, 40, 34, 16);
      whiteEye(rx, eyeY, 40, 34, 16);
      brow(lx, 176, -30);
      brow(rx, 176, -30);
      mouthLine(372, 90, -22);
      break;
    case 'void':
      voidEyes(false);
      break;
    case 'void_speak':
      voidEyes(true);
      break;
    case 'void_monster': {
      // Ear-to-ear grin with rows of sharp teeth.
      voidEyes('none');
      g.fillStyle = '#0a0306';
      g.beginPath();
      g.moveTo(40, 300);
      g.quadraticCurveTo(256, 520, 472, 300);
      g.quadraticCurveTo(256, 400, 40, 300);
      g.fill();
      g.fillStyle = '#f1ead6';
      const edge = (x, top) => {
        const u = (x - 256) / 216;
        return top ? 300 + 100 * (1 - u * u) * 0.5 - 2 : 300 + 220 * (1 - u * u) * 0.5 - 8;
      };
      for (let x = 58; x < 456; x += 26) {
        const yt = edge(x + 13, true);
        g.beginPath();
        g.moveTo(x, yt - 4);
        g.lineTo(x + 26, yt - 4);
        g.lineTo(x + 13, yt + 30 * (1 - ((x - 256) / 260) ** 2) + 6);
        g.fill();
        const yb = edge(x + 13, false);
        g.beginPath();
        g.moveTo(x, yb + 4);
        g.lineTo(x + 26, yb + 4);
        g.lineTo(x + 13, yb - 26 * (1 - ((x - 256) / 260) ** 2) - 4);
        g.fill();
      }
      break;
    }
    case 'void_grin':
    case 'dread': {
      voidEyes(false);
      g.fillStyle = '#ffffff';
      g.fillStyle = skin;
      g.fillRect(150, 340, 212, 60);
      g.fillStyle = '#060406';
      g.beginPath();
      g.moveTo(92, 330);
      g.quadraticCurveTo(256, 450, 420, 330);
      g.quadraticCurveTo(256, 392, 92, 330);
      g.fill();
      g.fillStyle = '#efe6cf';
      for (let i = -5; i <= 5; i++) {
        const x = 256 + i * 28;
        const yTop = 330 + 62 * (1 - (i / 6) ** 2) * 0.55;
        g.fillRect(x - 9, yTop, 18, 24);
      }
      break;
    }
    default:
      dotEye(lx, eyeY);
      dotEye(rx, eyeY);
      brow(lx, 152, 0);
      brow(rx, 152, 0);
      mouthLine(356, 70, 6);
  }
  const t = tex(c);
  FACE_CACHE.set(key, t);
  return t;
}

// ---------------------------------------------------------------- hair

function buildHair(style, color, H) {
  const g = new THREE.Group();
  const mat = new THREE.MeshStandardMaterial({ color, roughness: style === 'hood' ? 0.34 : 0.7 });
  const w = H.w, h = H.h, d = H.d;
  const add = (sx, sy, sz, x, y, z, rx = 0, ry = 0, rz = 0, r = 0.04) => {
    const m = mesh(roundedBox(sx, sy, sz, Math.min(r, sx / 2.1, sy / 2.1, sz / 2.1), 4), mat);
    m.position.set(x, y, z);
    m.rotation.set(rx, ry, rz);
    g.add(m);
    return m;
  };
  const cap = (extra = 0.06) => add(w + extra, 0.16, d + extra, 0, h / 2 + 0.05, -0.01);
  const back = (len = 0.5) => add(w + 0.06, len, 0.14, 0, h / 2 - len / 2 + 0.06, -d / 2 - 0.03);
  const sides = (len = 0.36, z = -0.08) => {
    add(0.1, len, d * 0.7, -w / 2 - 0.03, h / 2 - len / 2 + 0.05, z);
    add(0.1, len, d * 0.7, w / 2 + 0.03, h / 2 - len / 2 + 0.05, z);
  };

  if (style === 'hood') {
    // Raincoat hood: shell around top, sides and back with a thick front rim framing the face.
    add(w + 0.18, 0.16, d + 0.16, 0, h / 2 + 0.09, -0.02, 0, 0, 0, 0.07);
    add(0.12, h + 0.12, d + 0.12, -w / 2 - 0.07, 0.02, -0.03, 0, 0, 0, 0.05);
    add(0.12, h + 0.12, d + 0.12, w / 2 + 0.07, 0.02, -0.03, 0, 0, 0, 0.05);
    add(w + 0.18, h + 0.1, 0.12, 0, 0.02, -d / 2 - 0.07, 0, 0, 0, 0.05);
    add(w + 0.22, 0.12, 0.12, 0, h / 2 + 0.06, d / 2 + 0.02, 0, 0, 0, 0.05);
    add(0.12, h * 0.8, 0.12, -w / 2 - 0.06, -0.02, d / 2 + 0.02, 0, 0, 0, 0.05);
    add(0.12, h * 0.8, 0.12, w / 2 + 0.06, -0.02, d / 2 + 0.02, 0, 0, 0, 0.05);
  } else if (style === 'buzz') {
    cap(0.02);
  } else if (style === 'bun') {
    cap();
    back(0.62);
    const bun = mesh(new THREE.SphereGeometry(0.2, 16, 12), mat);
    bun.position.set(0, h / 2 + 0.12, -d / 2);
    g.add(bun);
  } else if (style === 'bob') {
    cap();
    back(0.72);
    sides(0.62);
    add(w * 0.9, 0.16, 0.12, 0, h / 2 - 0.06, d / 2 + 0.02, 0.2);
  } else if (style === 'long') {
    cap();
    back(1.1);
    sides(0.95);
  } else if (style === 'pigtails') {
    cap();
    back(0.42);
    // Bangs
    for (const [x, rz] of [[-0.2, 0.18], [0.02, -0.05], [0.22, -0.2]]) {
      add(w * 0.36, 0.2, 0.12, x * w * 1.4, h / 2 - 0.05, d / 2 + 0.01, 0.15, 0, rz);
    }
    for (const s of [-1, 1]) {
      const tie = add(0.12, 0.12, 0.12, s * (w / 2 + 0.05), h * 0.18, -0.12, 0, 0, 0, 0.04);
      tie.material = new THREE.MeshStandardMaterial({ color: '#e8507a', roughness: 0.5 });
      add(0.2, 0.62, 0.2, s * (w / 2 + 0.16), -0.1, -0.12, 0, 0, s * 0.18, 0.09);
    }
  } else if (style === 'curly') {
    for (const [x, y, z, r] of [
      [0, 0.46, 0, 0.26], [-0.26, 0.42, 0.12, 0.2], [0.26, 0.42, 0.12, 0.2],
      [-0.26, 0.4, -0.2, 0.22], [0.26, 0.4, -0.2, 0.22], [0, 0.4, -0.3, 0.24],
    ]) {
      const puff = mesh(new THREE.DodecahedronGeometry(r, 1), mat);
      puff.position.set(x * (w / 0.8), y * (h / 0.74), z);
      g.add(puff);
    }
  } else if (style === 'shards') {
    // Chunky faceted spikes over a solid cap shell (stylized Roblox-story look).
    add(w + 0.08, 0.16, d + 0.08, 0, h / 2 + 0.04, -0.01, 0, 0, 0, 0.06);
    back(0.55);
    sides(0.23, -0.06);
    // A swept fringe and a staggered crown, with the brow line clear.
    const tuft = new THREE.ConeGeometry(1, 1, 4);
    const highlight = new THREE.MeshStandardMaterial({ color: shade(color, 0.055), roughness: 0.7 });
    for (const [x, z, length, lean, pitch, light] of [
      [-0.34, 0.05, 0.26, 0.58, -0.3, false],
      [-0.12, 0.02, 0.34, 0.25, -0.4, true],
      [0.13, 0.04, 0.28, -0.38, -0.5, false],
      [0.35, 0.03, 0.22, -0.7, -0.3, true],
      [-0.32, 0.38, 0.24, 0.35, 0.85, true],
      [-0.10, 0.39, 0.29, -0.33, 0.82, false],
      [0.12, 0.38, 0.32, -0.65, 0.78, true],
      [0.33, 0.33, 0.24, -0.78, 0.64, false],
    ]) {
      const lock = mesh(tuft, light ? highlight : mat);
      lock.scale.set(w * 0.26, length, d * 0.28);
      lock.rotation.set(pitch, Math.PI / 4, lean, 'XZY');
      lock.position.set(x * w, h / 2 + 0.115, z * d);
      g.add(lock);
    }
  } else if (style === 'slab') {
    // Flat block hair with a squared front overhang.
    add(w + 0.1, 0.22, d + 0.1, 0, h / 2 + 0.06, -0.01, 0, 0, 0, 0.04);
    add(w + 0.12, 0.12, 0.2, 0, h / 2 - 0.02, d / 2 + 0.04, 0, 0, 0, 0.03);
    back(0.5);
    sides(0.3, -0.06);
  } else if (style === 'parted' || style === 'swoop') {
    cap();
    back(0.4);
    sides(0.28);
    add(w * 0.62, 0.18, 0.3, -w * 0.18, h / 2 + 0.02, d / 2 - 0.08, 0.35, 0, -0.18);
    add(w * 0.48, 0.15, 0.26, w * 0.22, h / 2 - 0.0, d / 2 - 0.06, 0.3, 0, 0.2);
  } else {
    // spiky
    cap();
    back(0.36);
    sides(0.22);
    for (const [x, z, rz] of [[-0.24, 0.24, 0.32], [0, 0.28, 0.05], [0.24, 0.24, -0.3], [-0.12, 0.0, 0.2], [0.14, -0.06, -0.2]]) {
      add(0.2, 0.26, 0.2, x * (w / 0.8), h / 2 + 0.14, z * (d / 0.74), 0.25, 0, rz, 0.05);
    }
  }
  return g;
}

// ---------------------------------------------------------------- avatar

// ---------------------------------------------------------------- classic R6 head

/** Classic Roblox head: a cylinder with rounded top and bottom edges (lathe), face wrapped on the front. */
function r6HeadGeometry(r, h, c, seg = 48) {
  const pts = [];
  const arc = (cx, cy, a0, a1, n) => {
    for (let i = 0; i <= n; i++) {
      const a = a0 + ((a1 - a0) * i) / n;
      pts.push(new THREE.Vector2(cx + Math.cos(a) * c, cy + Math.sin(a) * c));
    }
  };
  pts.push(new THREE.Vector2(0.0001, -h / 2));
  arc(r - c, -h / 2 + c, -Math.PI / 2, 0, 5);
  const sideStart = pts.length - 1;
  for (let i = 1; i < 8; i++) pts.push(new THREE.Vector2(r, -h / 2 + c + ((h - 2 * c) * i) / 8));
  arc(r - c, h / 2 - c, 0, Math.PI / 2, 5);
  const sideEnd = sideStart + 8;
  pts.push(new THREE.Vector2(0.0001, h / 2));
  // phiStart = PI puts u = 0.5 at the front (+Z), so the face sits in the middle of the texture.
  const geo = new THREE.LatheGeometry(pts, seg, Math.PI, Math.PI * 2);
  const n = pts.length - 1;
  return { geo, vBand: [sideStart / n, sideEnd / n] };
}

const WRAP_CACHE = new Map();
/** Wrap a 512x512 face onto the head's circumference: the face covers the front third of u. */
function wrapFace(mood, skin, vBand) {
  const key = `${mood}|${skin}|${vBand[0].toFixed(3)}`;
  if (WRAP_CACHE.has(key)) return WRAP_CACHE.get(key);
  const src = drawFaceCanvas(mood, skin).image;
  const [c, g] = canvas(1536, 512);
  g.fillStyle = skin;
  g.fillRect(0, 0, 1536, 512);
  const y0 = (1 - vBand[1]) * 512;
  const y1 = (1 - vBand[0]) * 512;
  // Crop the face art to its features so eyes and mouth read at classic Roblox size.
  g.drawImage(src, 72, 112, 368, 320, 512, y0 - 6, 512, y1 - y0 + 12);
  const t = tex(c);
  WRAP_CACHE.set(key, t);
  return t;
}

const TOON_CACHE = new Map();
/** Face for the cube head: the face art cropped to its features and enlarged to fill the front. */
function toonFace(mood, skin) {
  const key = `${mood}|${skin}`;
  if (TOON_CACHE.has(key)) return TOON_CACHE.get(key);
  const src = drawFaceCanvas(mood, skin).image;
  const [c, g] = canvas(512, 512);
  g.fillStyle = skin;
  g.fillRect(0, 0, 512, 512);
  g.drawImage(src, 72, 112, 368, 320, 0, 40, 512, 445);
  const t = tex(c);
  TOON_CACHE.set(key, t);
  return t;
}

/**
 * R6 body: 2x2x1 torso, 1x2x1 arms and legs (one stud = 0.52 units). headShape 'classic' is the
 * rounded cylinder head with a wrapped face; 'cube' is a large soft cube head with an enlarged
 * cartoon face and softer body bevels.
 */
function buildR6(opts, shirt, pants, sleeve) {
  const { skin = '#f2c9a0', shoes = '#2b2b33', hair = '#241a16', hairStyle = 'parted', face = 'neutral', scale = 1.0, headShape = 'classic' } = opts;
  const cube = headShape === 'cube';
  const U = 0.52;
  const root = new THREE.Group();
  root.scale.setScalar(scale);
  const skinMat = new THREE.MeshStandardMaterial({ color: skin, roughness: 0.5 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: shoes, roughness: 0.6 });
  const torsoMats = [
    clothMat(shirt, 'side', 0.7), clothMat(shirt, 'side', 0.7),
    clothMat(shirt, 'top', 0.7), clothMat(shirt, 'top', 0.7),
    clothMat(shirt, 'front', 0.7), clothMat(shirt, 'back', 0.7),
  ];
  const sleeveMat = clothMat(sleeve, 'sleeve', 0.7);
  const legMats = [
    clothMat(pants, 'leg', 0.78), clothMat(pants, 'leg', 0.78),
    clothMat(pants, 'top', 0.78), clothMat(pants, 'top', 0.78),
    clothMat(pants, 'legFront', 0.78), clothMat(pants, 'leg', 0.78),
  ];
  const bev = cube ? 0.07 : 0.025;
  const HIP = 2 * U;

  const torso = new THREE.Group();
  torso.position.set(0, HIP, 0);
  root.add(torso);
  const torsoMesh = mesh(roundedBox(2 * U, 2 * U, U, bev, 3), torsoMats);
  torsoMesh.position.set(0, U, 0);
  torso.add(torsoMesh);

  const head = new THREE.Group();
  head.position.set(0, 2 * U, 0);
  torso.add(head);
  let headMesh, faceMat, faceFor, hw, hh, hd, vBand = null;
  if (cube) {
    hw = 1.56 * U; hh = 1.42 * U; hd = 1.46 * U;
    faceFor = (mood) => toonFace(mood, skin);
    faceMat = new THREE.MeshPhysicalMaterial({ map: faceFor(face), roughness: 0.55, specularIntensity: 0.15 });
    headMesh = mesh(new RoundedBoxGeometry(hw, hh, hd, 4, 0.2 * U), [skinMat, skinMat, skinMat, skinMat, faceMat, skinMat]);
  } else {
    const hr = 0.62 * U;
    hh = 1.2 * U; hw = hd = hr * 2;
    const lathe = r6HeadGeometry(hr, hh, 0.26 * U);
    vBand = lathe.vBand;
    faceFor = (mood) => wrapFace(mood, skin, vBand);
    faceMat = new THREE.MeshPhysicalMaterial({ map: faceFor(face), roughness: 0.55, specularIntensity: 0.15 });
    headMesh = mesh(lathe.geo, faceMat);
  }
  headMesh.position.set(0, hh / 2 + 0.01, 0);
  head.add(headMesh);
  const hairGroup = buildHair(hairStyle, hair, { w: hw, h: hh, d: hd });
  hairGroup.position.copy(headMesh.position);
  head.add(hairGroup);

  // Arms: one rigid 1x2x1 block from the shoulder; sleeve plus skin-colored hand section.
  const makeArm = (side) => {
    const shoulder = new THREE.Group();
    shoulder.position.set(side * 1.5 * U, 1.5 * U, 0);
    const sl = mesh(roundedBox(U, 1.5 * U, U, bev, 3), sleeveMat);
    sl.position.set(0, -0.25 * U, 0);
    shoulder.add(sl);
    const hand = mesh(roundedBox(U, 0.5 * U, U, bev, 3), skinMat);
    hand.position.set(0, -1.25 * U, 0);
    shoulder.add(hand);
    const tip = new THREE.Object3D();
    tip.position.set(0, -1.25 * U, 0);
    shoulder.add(tip);
    torso.add(shoulder);
    return { shoulder, hand: tip };
  };
  const L = makeArm(-1);
  const R = makeArm(1);

  // Legs: rigid 1x2x1 blocks from the hip with a shoe block at the bottom.
  const makeLeg = (side) => {
    const hip = new THREE.Group();
    hip.position.set(side * 0.5 * U, HIP, 0);
    const leg = mesh(roundedBox(U, 1.72 * U, U, bev, 3), legMats);
    leg.position.set(0, -0.86 * U, 0);
    hip.add(leg);
    const shoe = mesh(roundedBox(U * 1.02, 0.28 * U, U * 1.04, bev, 3), shoeMat);
    shoe.position.set(0, -1.86 * U, 0.01);
    hip.add(shoe);
    root.add(hip);
    return { hip };
  };
  const LL = makeLeg(-1);
  const RL = makeLeg(1);
  const dummy = () => new THREE.Object3D();

  return {
    rig: 'r6',
    hipBase: HIP,
    root, torso, head, headMesh, hairGroup,
    leftArm: L.shoulder, rightArm: R.shoulder,
    leftElbow: dummy(), rightElbow: dummy(),
    leftHand: L.hand, rightHand: R.hand,
    leftLeg: LL.hip, rightLeg: RL.hip,
    leftKnee: dummy(), rightKnee: dummy(),
    faceMat, faceFor, skin, currentFace: face,
    // Mouth point in headMesh space (front surface, below centre), for contact planning.
    mouthLocal: new THREE.Vector3(0, -0.18 * hh, hd / 2),
    height: HIP + 2 * U + hh,
  };
}

/**
 * opts: rig ('r6' classic Roblox body, default; 'r15' blocky body with elbows and knees),
 * skin, shirt (color or cloth spec), pants (color or cloth spec), shoes, hair, hairStyle,
 * face, scale, head ([w, h, d], r15 only).
 */
export function createAvatar(opts = {}) {
  if ((opts.rig || 'r6') === 'r6') {
    const shirtR6 = asCloth(opts.shirt, '#b8252a');
    return buildR6(opts, shirtR6, asCloth(opts.pants, '#1f2636'), opts.sleeve ? asCloth(opts.sleeve) : shirtR6);
  }
  const {
    skin = '#f2c9a0',
    shoes = '#e7e9ee',
    hair = '#241a16',
    hairStyle = 'parted',
    face = 'neutral',
    scale = 1.0,
    head: headDims = [0.82, 0.74, 0.74],
  } = opts;
  const shirt = asCloth(opts.shirt, '#b8252a');
  const pants = asCloth(opts.pants, '#1f2636');
  const sleeve = asCloth(opts.sleeve, null).color ? asCloth(opts.sleeve) : shirt;

  const root = new THREE.Group();
  root.scale.setScalar(scale);

  const skinMat = new THREE.MeshStandardMaterial({ color: skin, roughness: 0.55 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: shoes, roughness: 0.6 });
  const soleMat = new THREE.MeshStandardMaterial({ color: '#2a2a30', roughness: 0.8 });
  const torsoMats = [
    clothMat(shirt, 'side', 0.74), clothMat(shirt, 'side', 0.74),
    clothMat(shirt, 'top', 0.74), clothMat(shirt, 'top', 0.74),
    clothMat(shirt, 'front', 0.74), clothMat(shirt, 'back', 0.74),
  ];
  const sleeveMat = clothMat(sleeve, 'sleeve', 0.74);
  const legMats = [
    clothMat(pants, 'leg', 0.8), clothMat(pants, 'leg', 0.8),
    clothMat(pants, 'top', 0.8), clothMat(pants, 'top', 0.8),
    clothMat(pants, 'legFront', 0.8), clothMat(pants, 'leg', 0.8),
  ];

  const HIP = 0.92;
  const torso = new THREE.Group();
  torso.position.set(0, HIP, 0);
  root.add(torso);
  const torsoMesh = mesh(roundedBox(0.94, 0.98, 0.5, 0.06), torsoMats);
  torsoMesh.position.set(0, 0.49, 0);
  torso.add(torsoMesh);

  const [hw, hh, hd] = headDims;
  const head = new THREE.Group();
  head.position.set(0, 0.98, 0);
  torso.add(head);
  const neck = mesh(roundedBox(0.34, 0.12, 0.3, 0.04), skinMat);
  neck.position.set(0, 0.03, 0);
  head.add(neck);
  // No specular on the face so black eyes stay black instead of picking up a grey sheen.
  const faceMat = new THREE.MeshPhysicalMaterial({ map: drawFaceCanvas(face, skin), roughness: 0.6, specularIntensity: 0.0 });
  const headMesh = mesh(roundedBox(hw, hh, hd, 0.07, 6), [skinMat, skinMat, skinMat, skinMat, faceMat, skinMat]);
  headMesh.position.set(0, hh / 2 + 0.06, 0);
  head.add(headMesh);
  const hairGroup = buildHair(hairStyle, hair, { w: hw, h: hh, d: hd });
  hairGroup.position.set(0, hh / 2 + 0.06, 0);
  head.add(hairGroup);

  // Arms: shoulder pivot -> upper arm -> elbow pivot -> forearm + hand
  const makeArm = (side) => {
    const shoulder = new THREE.Group();
    shoulder.position.set(side * 0.66, 0.9, 0);
    const upper = mesh(roundedBox(0.36, 0.44, 0.38, 0.06), sleeveMat);
    upper.position.set(0, -0.2, 0);
    shoulder.add(upper);
    const elbow = new THREE.Group();
    elbow.position.set(0, -0.42, 0);
    shoulder.add(elbow);
    const fore = mesh(roundedBox(0.35, 0.34, 0.37, 0.06), sleeveMat);
    fore.position.set(0, -0.15, 0);
    elbow.add(fore);
    const hand = mesh(roundedBox(0.33, 0.24, 0.35, 0.07), skinMat);
    hand.position.set(0, -0.42, 0);
    elbow.add(hand);
    torso.add(shoulder);
    return { shoulder, elbow, hand };
  };
  const L = makeArm(-1);
  const R = makeArm(1);

  // Legs: hip pivot -> thigh -> knee pivot -> shin + shoe
  const makeLeg = (side) => {
    const hip = new THREE.Group();
    hip.position.set(side * 0.235, HIP, 0);
    const thigh = mesh(roundedBox(0.44, 0.44, 0.46, 0.06), legMats);
    thigh.position.set(0, -0.21, 0);
    hip.add(thigh);
    const knee = new THREE.Group();
    knee.position.set(0, -0.42, 0);
    hip.add(knee);
    const shin = mesh(roundedBox(0.43, 0.38, 0.45, 0.06), legMats);
    shin.position.set(0, -0.17, 0);
    knee.add(shin);
    const shoe = mesh(roundedBox(0.44, 0.13, 0.54, 0.05), shoeMat);
    shoe.position.set(0, -0.435, 0.04);
    knee.add(shoe);
    const sole = mesh(roundedBox(0.45, 0.04, 0.55, 0.015), soleMat);
    sole.position.set(0, -0.49, 0.04);
    knee.add(sole);
    root.add(hip);
    return { hip, knee };
  };
  const LL = makeLeg(-1);
  const RL = makeLeg(1);

  return {
    rig: 'r15',
    hipBase: 0.92,
    mouthLocal: new THREE.Vector3(0, -0.22 * hh, hd / 2),
    root,
    torso,
    head,
    headMesh,
    hairGroup,
    leftArm: L.shoulder,
    rightArm: R.shoulder,
    leftElbow: L.elbow,
    rightElbow: R.elbow,
    leftHand: L.hand,
    rightHand: R.hand,
    leftLeg: LL.hip,
    rightLeg: RL.hip,
    leftKnee: LL.knee,
    rightKnee: RL.knee,
    faceMat,
    skin,
    currentFace: face,
    height: 0.92 + 0.98 + 0.06 + hh,
  };
}

export function setFace(avatar, mood) {
  if (avatar.currentFace === mood) return;
  avatar.faceMat.map = avatar.faceFor ? avatar.faceFor(mood) : drawFaceCanvas(mood, avatar.skin);
  avatar.faceMat.needsUpdate = true;
  avatar.currentFace = mood;
}

const DEG = Math.PI / 180;
function applyRot(obj, angles) {
  obj.rotation.set((angles?.[0] || 0) * DEG, (angles?.[1] || 0) * DEG, (angles?.[2] || 0) * DEG, 'YXZ');
}

/**
 * Apply a pose: root_pos, root_rot, hip_y, torso, head, l_arm, r_arm, l_elbow, r_elbow,
 * l_leg, r_leg, l_knee, r_knee, face. Elbow and knee use [x] (negative bends the elbow forward,
 * positive bends the knee backward). R6 limbs are rigid: half of an elbow bend is folded into
 * the shoulder so a knock or reach still reads, and knees are ignored.
 */
export function poseAvatar(avatar, pose = {}) {
  if (pose.root_pos) avatar.root.position.set(pose.root_pos[0], pose.root_pos[1], pose.root_pos[2]);
  if (pose.root_rot) applyRot(avatar.root, pose.root_rot);
  if (avatar.rig === 'r6') {
    const fold = (arm, elbow) => {
      const a = arm || [0, 0, 0];
      return [(a[0] || 0) + ((elbow && elbow[0]) || 0) * 0.5, a[1] || 0, a[2] || 0];
    };
    pose = { ...pose, l_arm: fold(pose.l_arm || [0, 0, -3], pose.l_elbow), r_arm: fold(pose.r_arm || [0, 0, 3], pose.r_elbow) };
  }
  const hipY = avatar.hipBase + (pose.hip_y || 0);
  avatar.torso.position.y = hipY;
  avatar.leftLeg.position.y = hipY;
  avatar.rightLeg.position.y = hipY;
  applyRot(avatar.torso, pose.torso);
  applyRot(avatar.head, pose.head);
  applyRot(avatar.leftArm, pose.l_arm || [0, 0, -6]);
  applyRot(avatar.rightArm, pose.r_arm || [0, 0, 6]);
  applyRot(avatar.leftElbow, pose.l_elbow);
  applyRot(avatar.rightElbow, pose.r_elbow);
  applyRot(avatar.leftLeg, pose.l_leg);
  applyRot(avatar.rightLeg, pose.r_leg);
  applyRot(avatar.leftKnee, pose.l_knee);
  applyRot(avatar.rightKnee, pose.r_knee);
  if (pose.face) setFace(avatar, pose.face);
}

/** World position of a hand (useful for contact planning: knocks, taps, covering a mouth). */
export function handWorld(avatar, side = 'right', target = new THREE.Vector3()) {
  avatar.root.updateMatrixWorld(true);
  const h = side === 'right' ? avatar.rightHand : avatar.leftHand;
  return h.getWorldPosition(target);
}
