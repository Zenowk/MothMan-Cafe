/**
 * Public starter/sanity Three.js scene (zero private story IP).
 */
import { createAvatar, poseAvatar } from './avatars.js';
import { idleBreath, recoilFear } from './motion.js';
import { createCrate, createRoom, createStreetLamp } from './props.js';

export async function setup(THREE, ctx) {
  const { scene } = ctx;
  scene.background = new THREE.Color('#0b1020');
  scene.fog = new THREE.FogExp2('#0b1020', 0.045);

  const hemi = new THREE.HemisphereLight('#7898d4', '#221814', 0.65);
  scene.add(hemi);

  const key = new THREE.DirectionalLight('#ffdcb4', 1.4);
  key.position.set(3.2, 5.2, 4.4);
  key.castShadow = true;
  scene.add(key);

  const room = createRoom({ width: 9, height: 4.4, depth: 9 });
  scene.add(room);

  const crate = createCrate({ size: 1.1 });
  crate.position.set(-1.6, 0, -1.2);
  crate.rotation.y = 0.22;
  scene.add(crate);

  const lamp = createStreetLamp({ height: 3.4, intensity: 6.0 });
  lamp.position.set(2.3, 0, -2.0);
  scene.add(lamp);

  const hero = createAvatar({
    skin: '#f2c8a2',
    shirt: '#b8242a',
    pants: '#1d2432',
    hair: '#221814',
    hairStyle: 'parted',
    face: 'neutral',
  });
  hero.root.position.set(0.2, 0, -0.6);
  scene.add(hero.root);

  ctx.state.hero = hero;
}

export function direct(t, ctx) {
  const { camera, state } = ctx;
  const pose = t < 1.0 ? idleBreath(t, { face: 'neutral' }) : recoilFear(t, 1.0, 0.8);
  pose.root_pos = [0.2, 0, -0.6];
  pose.root_rot = [0, 12, 0];
  poseAvatar(state.hero, pose);

  const sway = Math.sin(t * 0.8) * 0.25;
  camera.position.set(0.4 + sway, 1.85, 3.6);
  camera.lookAt(0.1, 1.35, -0.6);
}
