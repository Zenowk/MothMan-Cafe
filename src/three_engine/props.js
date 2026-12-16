/**
 * Reusable Three.js architectural sets, horror props, and GLB monster loader.
 */
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const loader = new GLTFLoader();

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
        resolve(gltf);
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
    wallColor = '#3a2b22',
    floorColor = '#2b1e16',
    ceilingColor = '#2a221c',
  } = opts;

  const group = new THREE.Group();
  const floor = new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth),
    new THREE.MeshStandardMaterial({ color: floorColor, roughness: 0.85 }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  group.add(floor);

  const ceiling = new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth),
    new THREE.MeshStandardMaterial({ color: ceilingColor, roughness: 0.92 }),
  );
  ceiling.rotation.x = Math.PI / 2;
  ceiling.position.y = height;
  ceiling.receiveShadow = true;
  group.add(ceiling);

  const wallMat = new THREE.MeshStandardMaterial({ color: wallColor, roughness: 0.86 });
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

  return group;
}

export function createCrate(opts = {}) {
  const { size = 1.2, color = '#6e472b', trim = '#4c301c' } = opts;
  const g = new THREE.Group();
  const body = new THREE.Mesh(
    new THREE.BoxGeometry(size, size, size),
    new THREE.MeshStandardMaterial({ color, roughness: 0.88 }),
  );
  body.position.y = size / 2;
  body.castShadow = true;
  body.receiveShadow = true;
  g.add(body);

  const trimMat = new THREE.MeshStandardMaterial({ color: trim, roughness: 0.9 });
  for (const y of [0.08, size - 0.08]) {
    const band = new THREE.Mesh(new THREE.BoxGeometry(size + 0.05, 0.10, size + 0.05), trimMat);
    band.position.y = y;
    g.add(band);
  }
  return g;
}

export function createStreetLamp(opts = {}) {
  const { height = 4.6, color = '#ffcf7d', intensity = 7.5 } = opts;
  const g = new THREE.Group();
  const poleMat = new THREE.MeshStandardMaterial({ color: '#1b2028', roughness: 0.55, metalness: 0.5 });
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.10, height, 10), poleMat);
  pole.position.y = height / 2;
  pole.castShadow = true;
  g.add(pole);

  const arm = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.08, 0.08), poleMat);
  arm.position.set(0.42, height - 0.06, 0);
  g.add(arm);

  const bulb = new THREE.Mesh(
    new THREE.SphereGeometry(0.14, 12, 10),
    new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 3.0 }),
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
    new THREE.BoxGeometry(1.15, 0.92, 0.82),
    new THREE.MeshStandardMaterial({ color: '#22262e', roughness: 0.72 }),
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
    new THREE.MeshStandardMaterial({ map: screenTex, emissive: '#6aa4ff', emissiveMap: screenTex, emissiveIntensity: 1.4 }),
  );
  screen.position.set(0, 0.48, 0.415);
  g.add(screen);
  return g;
}
