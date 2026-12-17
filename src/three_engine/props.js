/**
 * Reusable Three.js procedural PBR textures, architectural sets, horror props,
 * and deterministic GLB + AnimationMixer monster loader.
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { roundedBox } from './avatars.js';

const loader = new GLTFLoader();
const TEX_CACHE = new Map();

function seededRand(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

export function makeWoodTexture(base = '#4a3324', grain = '#2b1c12', repeatX = 3, repeatY = 3) {
  const key = `wood|${base}|${grain}|${repeatX}|${repeatY}`;
  if (TEX_CACHE.has(key)) return TEX_CACHE.get(key);

  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const g = c.getContext('2d');
  const rng = seededRand(42);

  g.fillStyle = base;
  g.fillRect(0, 0, 512, 512);

  const planks = 6;
  const ph = 512 / planks;
  for (let i = 0; i < planks; i++) {
    const y0 = i * ph;
    const shade = (rng() - 0.5) * 26;
    g.fillStyle = shade > 0 ? `rgba(255,235,210,${shade / 255})` : `rgba(0,0,0,${-shade / 255})`;
    g.fillRect(0, y0, 512, ph);

    g.strokeStyle = grain;
    g.lineWidth = 2;
    for (let k = 0; k < 14; k++) {
      g.globalAlpha = 0.14 + rng() * 0.16;
      const gy = y0 + rng() * ph;
      g.beginPath();
      g.moveTo(0, gy);
      g.bezierCurveTo(170, gy + (rng() - 0.5) * 8, 340, gy + (rng() - 0.5) * 8, 512, gy);
      g.stroke();
    }
    g.globalAlpha = 0.65;
    g.fillStyle = '#140c08';
    g.fillRect(0, y0, 512, 3);
    const seamX = Math.floor(rng() * 380) + 60;
    g.fillRect(seamX, y0, 3, ph);
  }
  g.globalAlpha = 1;

  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(repeatX, repeatY);
  map.anisotropy = 4;

  const bump = new THREE.CanvasTexture(c);
  bump.wrapS = bump.wrapT = THREE.RepeatWrapping;
  bump.repeat.set(repeatX, repeatY);

  const out = { map, bumpMap: bump, bumpScale: 0.03 };
  TEX_CACHE.set(key, out);
  return out;
}

export function makeTileTexture(a = '#242934', b = '#151922', grout = '#0d1016', repeatX = 4, repeatY = 4) {
  const key = `tile|${a}|${b}|${repeatX}|${repeatY}`;
  if (TEX_CACHE.has(key)) return TEX_CACHE.get(key);

  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const g = c.getContext('2d');
  const rng = seededRand(99);
  const cells = 4;
  const sz = 512 / cells;

  for (let r = 0; r < cells; r++) {
    for (let col = 0; col < cells; col++) {
      g.fillStyle = (r + col) % 2 === 0 ? a : b;
      g.fillRect(col * sz, r * sz, sz, sz);
      g.fillStyle = `rgba(255,255,255,${0.02 + rng() * 0.04})`;
      g.fillRect(col * sz + 4, r * sz + 4, sz - 8, sz - 8);
    }
  }
  g.strokeStyle = grout;
  g.lineWidth = 6;
  for (let i = 0; i <= cells; i++) {
    g.beginPath();
    g.moveTo(i * sz, 0); g.lineTo(i * sz, 512);
    g.moveTo(0, i * sz); g.lineTo(512, i * sz);
    g.stroke();
  }

  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(repeatX, repeatY);
  map.anisotropy = 4;
  const out = { map, bumpMap: map, bumpScale: 0.02 };
  TEX_CACHE.set(key, out);
  return out;
}

export function loadGLB(url) {
  return new Promise((resolve, reject) => {
    loader.load(
      url,
      (gltf) => {
        gltf.scene.traverse((obj) => {
          if (obj.isMesh) {
            obj.castShadow = true;
            obj.receiveShadow = true;
          }
        });
        const mixer = new THREE.AnimationMixer(gltf.scene);
        const actions = new Map();
        for (const clip of gltf.animations || []) {
          actions.set(clip.name, mixer.clipAction(clip));
        }
        let activeAction = null;
        const playClip = (nameOrIndex = 0) => {
          const clip = typeof nameOrIndex === 'number'
            ? (gltf.animations || [])[nameOrIndex]
            : (gltf.animations || []).find((c) => c.name === nameOrIndex);
          if (!clip) return null;
          if (activeAction) activeAction.stop();
          activeAction = mixer.clipAction(clip);
          activeAction.play();
          return activeAction;
        };
        if ((gltf.animations || []).length > 0) {
          playClip(0);
        }
        const setAnimationTime = (t) => {
          mixer.setTime(Math.max(0, Number(t)));
        };
        resolve({ ...gltf, mixer, actions, playClip, setAnimationTime });
      },
      undefined,
      reject,
    );
  });
}

export function createRoom(opts = {}) {
  const {
    width = 8,
    height = 4.2,
    depth = 8,
    wallColor = '#4b3526',
    floorColor = '#382519',
    ceilingColor = '#332820',
    floorStyle = 'wood',
  } = opts;

  const group = new THREE.Group();
  const floorTex = floorStyle === 'tile'
    ? makeTileTexture('#2b313e', '#181c26', '#0e1118', Math.round(width / 2), Math.round(depth / 2))
    : makeWoodTexture(floorColor, '#1f120a', Math.round(width / 2), Math.round(depth / 2));

  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth),
    new THREE.MeshStandardMaterial({ ...floorTex, roughness: floorStyle === 'tile' ? 0.55 : 0.78 }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  group.add(floor);

  const ceilTex = makeWoodTexture(ceilingColor, '#1b140e', Math.round(width / 2), Math.round(depth / 2));
  const ceiling = new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth),
    new THREE.MeshStandardMaterial({ ...ceilTex, roughness: 0.90 }),
  );
  ceiling.rotation.x = Math.PI / 2;
  ceiling.position.y = height;
  ceiling.receiveShadow = true;
  group.add(ceiling);

  const wallTex = makeWoodTexture(wallColor, '#22150d', Math.round(width / 2.2), 2);
  const wallMat = new THREE.MeshStandardMaterial({ ...wallTex, roughness: 0.84 });

  const back = new THREE.Mesh(new THREE.PlaneGeometry(width, height), wallMat);
  back.position.set(0, height / 2, -depth / 2);
  back.receiveShadow = true;
  group.add(back);

  const left = new THREE.Mesh(new THREE.PlaneGeometry(depth, height), wallMat);
  left.rotation.y = Math.PI / 2;
  left.position.set(-width / 2, height / 2, 0);
  left.receiveShadow = true;
  group.add(left);

  const right = new THREE.Mesh(new THREE.PlaneGeometry(depth, height), wallMat);
  right.rotation.y = -Math.PI / 2;
  right.position.set(width / 2, height / 2, 0);
  right.receiveShadow = true;
  group.add(right);

  // Baseboards along walls for grounded interior depth
  const baseMat = new THREE.MeshStandardMaterial({ color: '#241710', roughness: 0.75 });
  const backBase = new THREE.Mesh(new THREE.BoxGeometry(width, 0.22, 0.08), baseMat);
  backBase.position.set(0, 0.11, -depth / 2 + 0.04);
  group.add(backBase);

  return group;
}

export function createCrate(opts = {}) {
  const { size = 1.2, color = '#6e472b', trim = '#4a2e1a' } = opts;
  const g = new THREE.Group();
  const wood = makeWoodTexture(color, '#2e1b0e', 1, 1);
  const body = new THREE.Mesh(
    new RoundedBoxGeometry(size, size, size, 2, 0.03),
    new THREE.MeshStandardMaterial({ ...wood, roughness: 0.86 }),
  );
  body.position.y = size / 2;
  body.castShadow = true;
  body.receiveShadow = true;
  g.add(body);

  const trimMat = new THREE.MeshStandardMaterial({ color: trim, roughness: 0.88 });
  for (const y of [0.09, size - 0.09]) {
    const band = new THREE.Mesh(new RoundedBoxGeometry(size + 0.06, 0.11, size + 0.06, 2, 0.02), trimMat);
    band.position.y = y;
    g.add(band);
  }
  return g;
}

export function createStreetLamp(opts = {}) {
  const { height = 4.6, color = '#ffcf7d', intensity = 7.5 } = opts;
  const g = new THREE.Group();
  const poleMat = new THREE.MeshStandardMaterial({ color: '#1b2028', roughness: 0.45, metalness: 0.6 });
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.10, height, 12), poleMat);
  pole.position.y = height / 2;
  pole.castShadow = true;
  g.add(pole);

  const arm = new THREE.Mesh(new RoundedBoxGeometry(0.9, 0.08, 0.08, 2, 0.02), poleMat);
  arm.position.set(0.42, height - 0.06, 0);
  g.add(arm);

  const bulb = new THREE.Mesh(
    new THREE.SphereGeometry(0.14, 14, 12),
    new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 3.6 }),
  );
  bulb.position.set(0.82, height - 0.18, 0);
  g.add(bulb);

  const light = new THREE.PointLight(color, intensity, 14, 1.5);
  light.position.set(0.82, height - 0.25, 0);
  light.castShadow = true;
  g.add(light);
  return g;
}

export function createCrtTv(opts = {}) {
  const { text = 'CHANNEL 4', subtext = 'DO NOT ANSWER' } = opts;
  const g = new THREE.Group();
  const shell = new THREE.Mesh(
    new RoundedBoxGeometry(1.15, 0.92, 0.82, 3, 0.06),
    new THREE.MeshStandardMaterial({ color: '#22262e', roughness: 0.68 }),
  );
  shell.position.y = 0.46;
  shell.castShadow = true;
  g.add(shell);

  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 384;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#08121f';
  ctx.fillRect(0, 0, 512, 384);
  ctx.fillStyle = '#e8f1ff';
  ctx.font = '900 44px sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText(text, 256, 168);
  ctx.fillStyle = '#ffdf7a';
  ctx.font = '800 30px sans-serif';
  ctx.fillText(subtext, 256, 232);
  ctx.fillStyle = 'rgba(255,255,255,0.08)';
  for (let y = 0; y < 384; y += 6) ctx.fillRect(0, y, 512, 2);

  const screenTex = new THREE.CanvasTexture(c);
  screenTex.colorSpace = THREE.SRGBColorSpace;
  const screen = new THREE.Mesh(
    new THREE.PlaneGeometry(0.92, 0.68),
    new THREE.MeshStandardMaterial({ map: screenTex, emissive: '#7db4ff', emissiveMap: screenTex, emissiveIntensity: 1.9 }),
  );
  screen.position.set(0, 0.48, 0.415);
  g.add(screen);
  return g;
}

// ------------------------------------------------------------------ house props (horror interiors)

function rbox(w, h, d, r, mat) {
  const m = new THREE.Mesh(roundedBox(w, h, d, Math.min(r, w / 2.1, h / 2.1, d / 2.1), 3), mat);
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
}

function canvasTexture(w, h, paint, repeat = [1, 1]) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  paint(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = THREE.RepeatWrapping;
  t.wrapT = THREE.RepeatWrapping;
  t.repeat.set(repeat[0], repeat[1]);
  t.anisotropy = 8;
  return t;
}

function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Plank wood: boards with seams, grain streaks and per-board tone shifts. */
export function woodTexture({ color = '#6b4428', boards = 6, repeat = [1, 1], seed = 3 } = {}) {
  return canvasTexture(512, 512, (g, W, H) => {
    const r = rng(seed);
    const base = new THREE.Color(color);
    for (let i = 0; i < boards; i++) {
      const c = base.clone().offsetHSL(0, 0, (r() - 0.5) * 0.08);
      g.fillStyle = `#${c.getHexString()}`;
      g.fillRect(0, (i * H) / boards, W, H / boards);
      g.strokeStyle = 'rgba(0,0,0,0.12)';
      g.lineWidth = 2;
      for (let k = 0; k < 9; k++) {
        const y = (i + r()) * (H / boards);
        g.beginPath();
        g.moveTo(0, y);
        g.bezierCurveTo(W * 0.3, y + (r() - 0.5) * 8, W * 0.7, y + (r() - 0.5) * 8, W, y);
        g.stroke();
      }
      g.fillStyle = 'rgba(0,0,0,0.45)';
      g.fillRect(0, ((i + 1) * H) / boards - 3, W, 3);
      const joint = r() * W;
      g.fillRect(joint, (i * H) / boards, 3, H / boards);
    }
  }, repeat);
}

/** Striped damask-ish wallpaper. */
export function wallpaperTexture({ base = '#3f4c58', stripe = '#4a5866', motif = 'rgba(255,255,255,0.05)', repeat = [4, 1] } = {}) {
  return canvasTexture(256, 512, (g, W, H) => {
    g.fillStyle = base;
    g.fillRect(0, 0, W, H);
    g.fillStyle = stripe;
    g.fillRect(W * 0.38, 0, W * 0.24, H);
    g.fillStyle = motif;
    for (let y = 40; y < H; y += 96) {
      g.beginPath();
      g.ellipse(W * 0.13, y, 14, 22, 0, 0, Math.PI * 2);
      g.ellipse(W * 0.87, y + 48, 14, 22, 0, 0, Math.PI * 2);
      g.fill();
    }
  }, repeat);
}

/**
 * Front door with a four-pane window, hinge on the left (local x = -width/2), swinging toward +Z.
 * `frosted: true` makes the panes blurred transmissive glass: anything behind reads as a soft
 * silhouette. Returns { group, leaf, glass, setOpen(radians), setBolt(radians) }.
 */
export function createDoor(opts = {}) {
  const { width = 1.9, height = 3.9, depth = 0.14, color = '#7a2f22', trim = '#d8cbb4', glassColor = '#9fb6d0', frosted = false } = opts;
  const g = new THREE.Group();
  const wood = new THREE.MeshStandardMaterial({ color, roughness: 0.55 });
  const panel = new THREE.MeshStandardMaterial({ color: new THREE.Color(color).offsetHSL(0, 0, -0.06), roughness: 0.6 });
  const trimMat = new THREE.MeshStandardMaterial({ color: trim, roughness: 0.6 });
  const brass = new THREE.MeshStandardMaterial({ color: '#c9a04a', roughness: 0.3, metalness: 0.85 });

  // Casing
  for (const s of [-1, 1]) {
    const post = rbox(0.18, height + 0.18, 0.12, 0.03, trimMat);
    post.position.set(s * (width / 2 + 0.09), (height + 0.18) / 2, 0.06);
    g.add(post);
  }
  const head = rbox(width + 0.56, 0.24, 0.16, 0.03, trimMat);
  head.position.set(0, height + 0.2, 0.07);
  g.add(head);

  const leaf = new THREE.Group();
  leaf.position.set(-width / 2, 0, 0);
  g.add(leaf);
  const W = width - 0.04;
  const add = (w, h, x, y, mat = wood, d = depth) => {
    const m = rbox(w, h, d, 0.02, mat);
    m.position.set(x, y, 0);
    leaf.add(m);
    return m;
  };
  const lowH = height * 0.42;
  add(W, lowH, W / 2, lowH / 2);
  add(W * 0.36, lowH * 0.62, W * 0.27, lowH * 0.5, panel, depth + 0.04);
  add(W * 0.36, lowH * 0.62, W * 0.73, lowH * 0.5, panel, depth + 0.04);
  add(W, 0.2, W / 2, height - 0.1);
  add(0.2, height - lowH, 0.1, lowH + (height - lowH) / 2);
  add(0.2, height - lowH, W - 0.1, lowH + (height - lowH) / 2);
  add(0.07, height - lowH - 0.2, W / 2, lowH + (height - lowH - 0.2) / 2, wood, depth + 0.01);
  add(W - 0.4, 0.07, W / 2, lowH + (height - lowH - 0.2) * 0.5, wood, depth + 0.01);
  const glassMat = frosted
    ? new THREE.MeshPhysicalMaterial({ color: '#dfe7f0', roughness: 0.62, transmission: 1.0, thickness: 0.12, ior: 1.45, metalness: 0.0 })
    : new THREE.MeshPhysicalMaterial({ color: glassColor, roughness: 0.08, transparent: true, opacity: 0.06, metalness: 0.0 });
  const glass = new THREE.Mesh(new THREE.BoxGeometry(W - 0.4, height - lowH - 0.2, 0.02), glassMat);
  glass.position.set(W / 2, lowH + (height - lowH - 0.2) / 2, 0);
  leaf.add(glass);
  const knob = new THREE.Mesh(new THREE.SphereGeometry(0.08, 16, 12), brass);
  knob.position.set(W - 0.2, height * 0.45, depth / 2 + 0.06);
  knob.castShadow = true;
  leaf.add(knob);
  const plate = rbox(0.14, 0.24, 0.03, 0.01, brass);
  plate.position.set(W - 0.2, height * 0.56, depth / 2 + 0.02);
  leaf.add(plate);
  const bolt = new THREE.Group();
  bolt.position.set(W - 0.2, height * 0.56, depth / 2 + 0.05);
  const turn = rbox(0.05, 0.16, 0.05, 0.015, brass);
  bolt.add(turn);
  leaf.add(bolt);

  return {
    group: g,
    leaf,
    glass,
    setOpen(a) { leaf.rotation.y = -a; },
    setBolt(a) { bolt.rotation.z = a; },
  };
}

/**
 * Straight staircase rising along -Z from its front edge at local z = 0. Open side at +X gets
 * balusters and a sloped handrail. Returns { group, heightAt(localZ), topY, length }.
 */
export function createStaircase(opts = {}) {
  const { steps = 11, rise = 0.36, run = 0.5, width = 1.6, color = '#5e3a24', riser = '#d8cdb8', rail = '#4a2c1a' } = opts;
  const g = new THREE.Group();
  const tread = new THREE.MeshStandardMaterial({ map: woodTexture({ color, boards: 2, repeat: [1, 1] }), roughness: 0.55 });
  const riserMat = new THREE.MeshStandardMaterial({ color: riser, roughness: 0.7 });
  const railMat = new THREE.MeshStandardMaterial({ color: rail, roughness: 0.5 });
  const fillMat = new THREE.MeshStandardMaterial({ color: '#3a281e', roughness: 0.8 });
  for (let i = 1; i <= steps; i++) {
    const y = i * rise;
    const z = -(i - 1) * run;
    const r = rbox(width, rise, 0.04, 0.005, riserMat);
    r.position.set(0, y - rise / 2, z);
    g.add(r);
    const t = rbox(width + 0.06, 0.06, run + 0.06, 0.02, tread);
    t.position.set(0.03, y - 0.03, z - run / 2 + 0.03);
    g.add(t);
  }
  // Solid stringer fill under the flight
  const len = Math.hypot(steps * run, steps * rise);
  const ang = Math.atan2(steps * rise, steps * run);
  const stringer = rbox(0.14, 0.36, len, 0.03, fillMat);
  stringer.position.set(width / 2 + 0.04, (steps * rise) / 2 - 0.15, -(steps * run) / 2);
  stringer.rotation.x = ang;
  g.add(stringer);
  const under = new THREE.Mesh(new THREE.BoxGeometry(width, 0.1, len), fillMat);
  under.position.set(0, (steps * rise) / 2 - 0.3, -(steps * run) / 2);
  under.rotation.x = ang;
  g.add(under);
  // Balusters + rail + newels
  const balH = 1.3;
  const bal = new THREE.MeshStandardMaterial({ color: '#efe6d4', roughness: 0.55 });
  for (let i = 1; i <= steps; i++) {
    const b = rbox(0.06, balH, 0.06, 0.02, bal);
    b.position.set(width / 2 - 0.06, i * rise + balH / 2, -(i - 1) * run - run / 2);
    g.add(b);
  }
  const a = new THREE.Vector3(width / 2 - 0.06, rise + balH, 0.1);
  const b = new THREE.Vector3(width / 2 - 0.06, steps * rise + balH, -(steps - 1) * run - run / 2);
  const hr = rbox(0.12, 0.09, a.distanceTo(b), 0.03, railMat);
  hr.position.copy(a.clone().add(b).multiplyScalar(0.5));
  hr.lookAt(b);
  g.add(hr);
  for (const [y, z, h] of [[0, 0.1, rise + balH + 0.15], [steps * rise, -(steps - 1) * run - run / 2, balH + 0.15]]) {
    const post = rbox(0.18, h, 0.18, 0.03, railMat);
    post.position.set(width / 2 - 0.06, y + h / 2, z);
    g.add(post);
    const capM = rbox(0.24, 0.08, 0.24, 0.03, railMat);
    capM.position.set(width / 2 - 0.06, y + h + 0.04, z);
    g.add(capM);
  }
  return {
    group: g,
    topY: steps * rise,
    length: steps * run,
    heightAt(z) {
      // z is local (negative going up); returns the tread top under that point.
      const i = Math.floor(-z / run) + 1;
      if (i < 1) return 0;
      return Math.min(steps, i) * rise;
    },
    slopeAt(z) {
      return Math.max(0, Math.min(steps * rise, (-z / run + 0.5) * rise));
    },
  };
}

/** Brass bell on a bracket. Returns { group, swing(radians) }; the bell hangs at local origin. */
export function createBell(opts = {}) {
  const { size = 0.32 } = opts;
  const g = new THREE.Group();
  const brass = new THREE.MeshStandardMaterial({ color: '#c99a3c', roughness: 0.28, metalness: 0.9 });
  const iron = new THREE.MeshStandardMaterial({ color: '#2a2420', roughness: 0.5, metalness: 0.6 });
  const arm = rbox(0.05, 0.05, size * 1.6, 0.015, iron);
  arm.position.set(0, 0.04, -size * 0.8);
  g.add(arm);
  const pivot = new THREE.Group();
  g.add(pivot);
  const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, size * 0.4, 8), iron);
  cord.position.y = -size * 0.2;
  pivot.add(cord);
  const pts = [];
  for (let i = 0; i <= 12; i++) {
    const u = i / 12;
    pts.push(new THREE.Vector2(size * (0.18 + 0.32 * u ** 1.6 + (u > 0.9 ? 0.06 : 0)), -size * 0.35 - size * 0.7 * u));
  }
  const body = new THREE.Mesh(new THREE.LatheGeometry(pts, 32), brass);
  body.castShadow = true;
  pivot.add(body);
  const top = new THREE.Mesh(new THREE.SphereGeometry(size * 0.19, 16, 10), brass);
  top.position.y = -size * 0.36;
  pivot.add(top);
  const clapper = new THREE.Mesh(new THREE.SphereGeometry(size * 0.1, 12, 8), iron);
  clapper.position.y = -size * 1.05;
  pivot.add(clapper);
  return { group: g, swing(a) { pivot.rotation.x = a; } };
}

/** Runner rug with border and diamond motif. */
export function createRug(opts = {}) {
  const { width = 1.6, length = 5, color = '#7c2430', border = '#c99a52' } = opts;
  const map = canvasTexture(256, 768, (g, W, H) => {
    g.fillStyle = border;
    g.fillRect(0, 0, W, H);
    g.fillStyle = color;
    g.fillRect(18, 18, W - 36, H - 36);
    g.strokeStyle = border;
    g.lineWidth = 4;
    g.strokeRect(30, 30, W - 60, H - 60);
    g.fillStyle = border;
    for (let y = 90; y < H - 60; y += 110) {
      g.beginPath();
      g.moveTo(W / 2, y - 30);
      g.lineTo(W / 2 + 34, y);
      g.lineTo(W / 2, y + 30);
      g.lineTo(W / 2 - 34, y);
      g.closePath();
      g.fill();
    }
  });
  const m = new THREE.Mesh(new THREE.BoxGeometry(width, 0.02, length), new THREE.MeshStandardMaterial({ map, roughness: 0.95 }));
  m.position.y = 0.011;
  m.receiveShadow = true;
  return m;
}

/** Console table; returns group with `topY`. */
export function createConsoleTable(opts = {}) {
  const { width = 1.8, depth = 0.6, height = 1.3, color = '#5b3820' } = opts;
  const g = new THREE.Group();
  const wood = new THREE.MeshStandardMaterial({ map: woodTexture({ color, boards: 3 }), roughness: 0.5 });
  const top = rbox(width, 0.08, depth, 0.02, wood);
  top.position.y = height;
  g.add(top);
  const shelf = rbox(width - 0.1, 0.06, depth - 0.08, 0.02, wood);
  shelf.position.y = 0.35;
  g.add(shelf);
  const drawer = rbox(width - 0.2, 0.22, depth - 0.04, 0.02, wood);
  drawer.position.y = height - 0.17;
  g.add(drawer);
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    const leg = rbox(0.08, height, 0.08, 0.02, wood);
    leg.position.set(sx * (width / 2 - 0.08), height / 2, sz * (depth / 2 - 0.06));
    g.add(leg);
  }
  g.userData.topY = height + 0.04;
  return g;
}

/** Table lamp with a glowing shade and a shadow-casting warm point light. */
export function createTableLamp(opts = {}) {
  const { color = '#ffcf9a', intensity = 2.2, distance = 9, shade = '#efd9b4' } = opts;
  const g = new THREE.Group();
  const brass = new THREE.MeshStandardMaterial({ color: '#b48a3e', roughness: 0.35, metalness: 0.8 });
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.2, 0.06, 20), brass);
  base.position.y = 0.03;
  g.add(base);
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.5, 10), brass);
  stem.position.y = 0.3;
  g.add(stem);
  const shadeMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(0.18, 0.3, 0.34, 24, 1, true),
    new THREE.MeshStandardMaterial({ color: shade, emissive: color, emissiveIntensity: 0.9, side: THREE.DoubleSide, roughness: 0.9 }),
  );
  shadeMesh.position.y = 0.62;
  g.add(shadeMesh);
  const light = new THREE.PointLight(color, intensity, distance, 1.6);
  light.position.y = 0.56;
  light.castShadow = true;
  light.shadow.mapSize.set(1024, 1024);
  light.shadow.bias = -0.002;
  g.add(light);
  g.userData.light = light;
  return g;
}

/** Framed picture with simple painted art (landscape or portrait silhouette). */
export function createPictureFrame(opts = {}) {
  const { width = 0.8, height = 1.0, frame = '#3c2616', art = 'landscape', seed = 1 } = opts;
  const g = new THREE.Group();
  const frameMat = new THREE.MeshStandardMaterial({ color: frame, roughness: 0.5 });
  const f = rbox(width, height, 0.06, 0.02, frameMat);
  g.add(f);
  const map = canvasTexture(256, 320, (c, W, H) => {
    const r = rng(seed);
    if (art === 'portrait') {
      c.fillStyle = '#5a4a3a';
      c.fillRect(0, 0, W, H);
      c.fillStyle = '#2a2018';
      c.beginPath();
      c.ellipse(W / 2, H * 0.42, W * 0.18, H * 0.16, 0, 0, Math.PI * 2);
      c.fill();
      c.fillRect(W * 0.26, H * 0.56, W * 0.48, H * 0.5);
    } else {
      const sky = c.createLinearGradient(0, 0, 0, H);
      sky.addColorStop(0, '#6f8aa6');
      sky.addColorStop(1, '#c9b48a');
      c.fillStyle = sky;
      c.fillRect(0, 0, W, H);
      c.fillStyle = '#4b5f43';
      c.beginPath();
      c.moveTo(0, H * 0.7);
      for (let x = 0; x <= W; x += 16) c.lineTo(x, H * (0.6 + r() * 0.08));
      c.lineTo(W, H);
      c.lineTo(0, H);
      c.fill();
    }
  });
  const artM = new THREE.Mesh(new THREE.PlaneGeometry(width * 0.8, height * 0.82), new THREE.MeshStandardMaterial({ map, roughness: 0.7 }));
  artM.position.z = 0.032;
  g.add(artM);
  return g;
}

/** Curled sleeping dog on a round bed (block style). Returns { group, breathe(t) }. */
export function createSleepingDog(opts = {}) {
  const { fur = '#a86a3a', belly = '#e2c39c', bed = '#7c3a3a', cushion = '#e9dcc4' } = opts;
  const g = new THREE.Group();
  const bedMat = new THREE.MeshStandardMaterial({ color: bed, roughness: 0.95 });
  const rim = new THREE.Mesh(new THREE.TorusGeometry(0.62, 0.17, 12, 32), bedMat);
  rim.rotation.x = Math.PI / 2;
  rim.position.y = 0.16;
  rim.castShadow = true;
  rim.receiveShadow = true;
  g.add(rim);
  const pad = new THREE.Mesh(new THREE.CylinderGeometry(0.62, 0.62, 0.12, 32), new THREE.MeshStandardMaterial({ color: cushion, roughness: 1 }));
  pad.position.y = 0.07;
  pad.receiveShadow = true;
  g.add(pad);
  const furMat = new THREE.MeshStandardMaterial({ color: fur, roughness: 0.8 });
  const bellyMat = new THREE.MeshStandardMaterial({ color: belly, roughness: 0.85 });
  const dark = new THREE.MeshStandardMaterial({ color: '#1a1412', roughness: 0.5 });
  const body = new THREE.Group();
  body.position.y = 0.13;
  g.add(body);
  const torso = rbox(0.62, 0.34, 0.42, 0.12, furMat);
  torso.position.set(0, 0.17, 0);
  body.add(torso);
  const head = rbox(0.3, 0.26, 0.3, 0.08, furMat);
  head.position.set(0.32, 0.14, 0.2);
  head.rotation.y = -0.5;
  body.add(head);
  const snout = rbox(0.14, 0.12, 0.16, 0.04, bellyMat);
  snout.position.set(0.42, 0.1, 0.34);
  snout.rotation.y = -0.5;
  body.add(snout);
  const nose = rbox(0.05, 0.04, 0.04, 0.015, dark);
  nose.position.set(0.46, 0.13, 0.42);
  body.add(nose);
  for (const s of [-1, 1]) {
    const ear = rbox(0.1, 0.16, 0.05, 0.03, dark);
    ear.position.set(0.3 + s * 0.09, 0.3, 0.16 + s * 0.05);
    ear.rotation.set(0.4, -0.5, s * 0.3);
    body.add(ear);
  }
  for (const s of [-1, 1]) {
    const eye = rbox(0.06, 0.012, 0.01, 0.004, dark);
    eye.position.set(0.32 + s * 0.06, 0.19, 0.35 - s * 0.03);
    eye.rotation.y = -0.5;
    body.add(eye);
  }
  const tail = rbox(0.34, 0.1, 0.1, 0.04, furMat);
  tail.position.set(-0.2, 0.08, 0.28);
  tail.rotation.y = 0.6;
  body.add(tail);
  return {
    group: g,
    breathe(t) {
      const s = 1 + Math.sin(t * 2.1) * 0.025;
      torso.scale.set(1, s, s);
    },
  };
}
