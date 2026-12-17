/**
 * Reusable Three.js procedural PBR textures, architectural sets, horror props,
 * and deterministic GLB + AnimationMixer monster loader.
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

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
