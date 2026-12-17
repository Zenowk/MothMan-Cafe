/**
 * Public starter/sanity Three.js scene showcasing beveled avatars, painted flannel outfit,
 * procedural PBR wood room, warm-vs-cool horror rim lighting, and UnrealBloomPass glow.
 */
import { createAvatar, poseAvatar } from './avatars.js';
import { idleBreath, recoilFear } from './motion.js';
import { createCrate, createRoom, createStreetLamp } from './props.js';

export async function setup(THREE, ctx) {
  const { scene } = ctx;
  scene.background = new THREE.Color('#090e1c');
  scene.fog = new THREE.FogExp2('#090e1c', 0.055);

  // Cool moonlight ambient + rim separation
  scene.add(new THREE.HemisphereLight('#5c82c8', '#1b130f', 0.48));

  const rim = new THREE.DirectionalLight('#6fa0ff', 1.15);
  rim.position.set(-3.4, 3.8, -2.5);
  scene.add(rim);

  const key = new THREE.DirectionalLight('#ffddb2', 1.1);
  key.position.set(2.8, 4.8, 3.8);
  key.castShadow = true;
  scene.add(key);

  const room = createRoom({ width: 9, height: 4.4, depth: 9 });
  scene.add(room);

  const crate = createCrate({ size: 1.15 });
  crate.position.set(-1.5, 0, -1.3);
  crate.rotation.y = 0.28;
  scene.add(crate);

  const lamp = createStreetLamp({ height: 3.3, color: '#ffcb74', intensity: 6.5 });
  lamp.position.set(2.2, 0, -2.1);
  scene.add(lamp);

  // Two subtle glowing eyes in the dark back corner (blooms via UnrealBloomPass)
  const eyeMat = new THREE.MeshStandardMaterial({ color: '#ffffff', emissive: '#dbeeff', emissiveIntensity: 4.2 });
  for (const dx of [-0.14, 0.14]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.055, 10, 10), eyeMat);
    eye.position.set(-1.5 + dx, 1.52, -2.5);
    scene.add(eye);
  }

  const hero = createAvatar({
    skin: '#f2c8a2',
    shirt: '#b8242a',
    accent: '#eef1f6',
    outfitStyle: 'flannel',
    pants: '#1d2432',
    hair: '#221814',
    hairStyle: 'parted',
    face: 'scared',
  });
  hero.root.position.set(0.25, 0, -0.55);
  scene.add(hero.root);

  ctx.state.hero = hero;
}

export function direct(t, ctx) {
  const { camera, state } = ctx;
  const pose = t < 1.0 ? idleBreath(t, { face: 'scared' }) : recoilFear(t, 1.0, 0.8);
  pose.root_pos = [0.25, 0, -0.55];
  pose.root_rot = [0, 14, 0];
  poseAvatar(state.hero, pose);

  const sway = Math.sin(t * 0.8) * 0.22;
  camera.position.set(0.35 + sway, 1.82, 3.45);
  camera.lookAt(0.05, 1.38, -0.6);
}
