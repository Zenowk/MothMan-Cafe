/**
 * Reusable solid block-arm Roblox-style avatar builder for Three.js.
 * Faces render via CanvasTexture directly on the front face material of Head
 * so expressions sit flush on the model and inherit real scene lighting.
 */
import * as THREE from 'three';

const FACE_CACHE = new Map();

function drawFaceCanvas(mood = 'neutral', skin = '#f2c9a0') {
  const key = `${mood}|${skin}`;
  if (FACE_CACHE.has(key)) return FACE_CACHE.get(key);

  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const g = c.getContext('2d');

  // Base skin fill
  g.fillStyle = skin;
  g.fillRect(0, 0, 512, 512);

  // Subtle top/bottom shading for depth
  const grad = g.createLinearGradient(0, 0, 0, 512);
  grad.addColorStop(0, 'rgba(0,0,0,0.06)');
  grad.addColorStop(0.5, 'rgba(0,0,0,0)');
  grad.addColorStop(1, 'rgba(0,0,0,0.12)');
  g.fillStyle = grad;
  g.fillRect(0, 0, 512, 512);

  const eyeY = 220;
  const lx = 178;
  const rx = 334;

  const drawScleraEye = (cx, cy, rX, rY, pupilR, pupilDx = 0, pupilDy = 0) => {
    g.fillStyle = '#18141c';
    g.beginPath();
    g.ellipse(cx, cy, rX + 6, rY + 6, 0, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = '#f6f3ee';
    g.beginPath();
    g.ellipse(cx, cy, rX, rY, 0, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = '#110d16';
    g.beginPath();
    g.arc(cx + pupilDx, cy + pupilDy, pupilR, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = '#ffffff';
    g.beginPath();
    g.arc(cx + pupilDx - pupilR * 0.35, cy + pupilDy - pupilR * 0.35, Math.max(3, pupilR * 0.28), 0, Math.PI * 2);
    g.fill();
  };

  if (mood === 'dread') {
    // Sunken hollow dark eye sockets with tiny pale staring pupils + wide stitched grin
    for (const cx of [lx, rx]) {
      const rg = g.createRadialGradient(cx, eyeY, 12, cx, eyeY, 72);
      rg.addColorStop(0, 'rgba(8,6,12,0.98)');
      rg.addColorStop(0.65, 'rgba(18,12,20,0.85)');
      rg.addColorStop(1, 'rgba(18,12,20,0)');
      g.fillStyle = rg;
      g.beginPath();
      g.arc(cx, eyeY, 72, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = '#07060a';
      g.beginPath();
      g.ellipse(cx, eyeY, 44, 52, 0, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = '#fff9e6';
      g.beginPath();
      g.arc(cx, eyeY, 7, 0, Math.PI * 2);
      g.fill();
    }
    // Wide menacing ear-to-ear grin
    g.strokeStyle = '#14090e';
    g.lineWidth = 14;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(92, 315);
    g.quadraticCurveTo(256, 425, 420, 315);
    g.stroke();
    g.fillStyle = '#e7d7b8';
    g.beginPath();
    g.moveTo(104, 322);
    g.quadraticCurveTo(256, 410, 408, 322);
    g.quadraticCurveTo(256, 365, 104, 322);
    g.fill();
    g.strokeStyle = '#1d1216';
    g.lineWidth = 4;
    for (let i = -5; i <= 5; i++) {
      const tx = 256 + i * 26;
      g.beginPath();
      g.moveTo(tx, 336);
      g.lineTo(tx, 378);
      g.stroke();
    }
  } else if (mood === 'blink') {
    g.strokeStyle = '#18141c';
    g.lineWidth = 12;
    g.lineCap = 'round';
    for (const cx of [lx, rx]) {
      g.beginPath();
      g.moveTo(cx - 32, eyeY);
      g.lineTo(cx + 32, eyeY);
      g.stroke();
    }
    g.beginPath();
    g.moveTo(212, 342);
    g.lineTo(300, 342);
    g.stroke();
  } else if (mood === 'scared' || mood === 'shock') {
    drawScleraEye(lx, eyeY, 34, 42, mood === 'shock' ? 10 : 14);
    drawScleraEye(rx, eyeY, 34, 42, mood === 'shock' ? 10 : 14);
    // Raised worried brows
    g.strokeStyle = '#201822';
    g.lineWidth = 12;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(132, 158);
    g.lineTo(206, 138);
    g.moveTo(380, 158);
    g.lineTo(306, 138);
    g.stroke();
    // Open tense mouth
    g.fillStyle = '#1c0f18';
    g.beginPath();
    g.roundRect(204, 324, 104, mood === 'shock' ? 54 : 34, 16);
    g.fill();
    g.fillStyle = '#efe6da';
    g.fillRect(220, 330, 72, 10);
  } else if (mood === 'angry') {
    drawScleraEye(lx, eyeY, 30, 32, 14);
    drawScleraEye(rx, eyeY, 30, 32, 14);
    g.strokeStyle = '#1a121c';
    g.lineWidth = 14;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(132, 152);
    g.lineTo(212, 178);
    g.moveTo(380, 152);
    g.lineTo(300, 178);
    g.stroke();
    g.beginPath();
    g.moveTo(202, 348);
    g.quadraticCurveTo(256, 326, 310, 348);
    g.stroke();
  } else if (mood === 'smile' || mood === 'wide_smile') {
    drawScleraEye(lx, eyeY, 28, 34, 15);
    drawScleraEye(rx, eyeY, 28, 34, 15);
    g.strokeStyle = '#18141c';
    g.lineWidth = 12;
    g.lineCap = 'round';
    g.beginPath();
    if (mood === 'wide_smile') {
      g.moveTo(140, 320);
      g.quadraticCurveTo(256, 405, 372, 320);
    } else {
      g.moveTo(192, 326);
      g.quadraticCurveTo(256, 372, 320, 326);
    }
    g.stroke();
  } else {
    // neutral
    drawScleraEye(lx, eyeY, 26, 32, 15);
    drawScleraEye(rx, eyeY, 26, 32, 15);
    g.strokeStyle = '#241c26';
    g.lineWidth = 10;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(142, 162);
    g.lineTo(208, 156);
    g.moveTo(370, 162);
    g.lineTo(304, 156);
    g.stroke();
    g.beginPath();
    g.moveTo(214, 344);
    g.lineTo(298, 344);
    g.stroke();
  }

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  FACE_CACHE.set(key, tex);
  return tex;
}

function buildHair(style, color) {
  const g = new THREE.Group();
  const mat = new THREE.MeshStandardMaterial({ color, roughness: 0.78, metalness: 0.04 });
  const add = (w, h, d, x, y, z, rx = 0, ry = 0, rz = 0) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
    m.position.set(x, y, z);
    m.rotation.set(rx, ry, rz);
    m.castShadow = true;
    g.add(m);
  };

  // Top cap shared across most styles (keeps temples clean so ears stay clear)
  if (style === 'buzz') {
    add(0.70, 0.12, 0.70, 0, 0.36, 0);
  } else if (style === 'bun') {
    add(0.72, 0.16, 0.72, 0, 0.37, -0.02);
    add(0.72, 0.50, 0.16, 0, 0.12, -0.34);
    const bun = new THREE.Mesh(new THREE.SphereGeometry(0.20, 12, 10), mat);
    bun.position.set(0, 0.44, -0.34);
    bun.castShadow = true;
    g.add(bun);
  } else if (style === 'bob') {
    add(0.74, 0.16, 0.74, 0, 0.37, -0.02);
    add(0.74, 0.62, 0.16, 0, 0.06, -0.34);
    add(0.12, 0.52, 0.40, -0.36, 0.08, -0.16);
    add(0.12, 0.52, 0.40, 0.36, 0.08, -0.16);
  } else if (style === 'long') {
    add(0.74, 0.16, 0.74, 0, 0.37, -0.02);
    add(0.74, 1.05, 0.18, 0, -0.14, -0.36);
    add(0.12, 0.85, 0.24, -0.34, -0.04, -0.24);
    add(0.12, 0.85, 0.24, 0.34, -0.04, -0.24);
  } else if (style === 'pigtails') {
    add(0.72, 0.16, 0.72, 0, 0.37, -0.02);
    add(0.16, 0.60, 0.16, -0.44, 0.06, -0.12, 0, 0, 0.14);
    add(0.16, 0.60, 0.16, 0.44, 0.06, -0.12, 0, 0, -0.14);
  } else if (style === 'curly') {
    for (const [x, y, z, r] of [
      [0, 0.42, 0, 0.24], [-0.24, 0.39, 0.12, 0.19], [0.24, 0.39, 0.12, 0.19],
      [-0.22, 0.39, -0.18, 0.20], [0.22, 0.39, -0.18, 0.20], [0, 0.38, -0.28, 0.21],
    ]) {
      const puff = new THREE.Mesh(new THREE.DodecahedronGeometry(r, 0), mat);
      puff.position.set(x, y, z);
      puff.castShadow = true;
      g.add(puff);
    }
  } else if (style === 'parted') {
    add(0.73, 0.17, 0.73, 0, 0.38, -0.01);
    add(0.42, 0.12, 0.24, -0.14, 0.33, 0.26, 0.15, 0, -0.12);
    add(0.32, 0.10, 0.22, 0.20, 0.32, 0.26, 0.15, 0, 0.14);
    add(0.72, 0.36, 0.14, 0, 0.18, -0.34);
  } else {
    // spiky (default)
    add(0.72, 0.16, 0.72, 0, 0.37, -0.02);
    add(0.70, 0.36, 0.14, 0, 0.18, -0.34);
    for (const [x, z, rz] of [[-0.20, 0.24, 0.28], [0, 0.27, 0.05], [0.20, 0.24, -0.26]]) {
      add(0.18, 0.22, 0.18, x, 0.46, z, 0.22, 0, rz);
    }
  }
  return g;
}

export function createAvatar(opts = {}) {
  const {
    skin = '#f2c9a0',
    shirt = '#b8252a',
    pants = '#1f2636',
    hair = '#241a16',
    hairStyle = 'parted',
    face = 'neutral',
    scale = 1.0,
    shoes = '#d8dde6',
  } = opts;

  const root = new THREE.Group();
  root.scale.setScalar(scale);

  const skinMat = new THREE.MeshStandardMaterial({ color: skin, roughness: 0.62 });
  const shirtMat = new THREE.MeshStandardMaterial({ color: shirt, roughness: 0.72 });
  const pantsMat = new THREE.MeshStandardMaterial({ color: pants, roughness: 0.78 });
  const shoeMat = new THREE.MeshStandardMaterial({ color: shoes, roughness: 0.65 });

  // Pelvis / torso pivot at hip height (y = 0.92)
  const torso = new THREE.Group();
  torso.position.set(0, 0.92, 0);
  root.add(torso);

  const torsoMesh = new THREE.Mesh(new THREE.BoxGeometry(0.92, 0.96, 0.48), shirtMat);
  torsoMesh.position.set(0, 0.48, 0);
  torsoMesh.castShadow = true;
  torsoMesh.receiveShadow = true;
  torso.add(torsoMesh);

  // Head pivot at top of torso; front face (+Z) gets flush CanvasTexture
  const head = new THREE.Group();
  head.position.set(0, 0.98, 0);
  torso.add(head);

  const faceMat = new THREE.MeshStandardMaterial({
    map: drawFaceCanvas(face, skin),
    roughness: 0.58,
  });
  const headMaterials = [skinMat, skinMat, skinMat, skinMat, faceMat, skinMat];
  const headMesh = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.68, 0.68), headMaterials);
  headMesh.position.set(0, 0.34, 0);
  headMesh.castShadow = true;
  headMesh.receiveShadow = true;
  head.add(headMesh);

  // Small blocky ears so hair clears temples cleanly
  for (const s of [-1, 1]) {
    const ear = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.16, 0.12), skinMat);
    ear.position.set(s * 0.36, 0.34, -0.02);
    head.add(ear);
  }

  const hairGroup = buildHair(hairStyle, hair);
  hairGroup.position.set(0, 0.34, 0);
  head.add(hairGroup);

  // Solid block arms (zero sculpted fingers)
  const makeArm = (side) => {
    const pivot = new THREE.Group();
    pivot.position.set(side * 0.66, 0.90, 0);
    const sleeve = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.74, 0.38), shirtMat);
    sleeve.position.set(0, -0.37, 0);
    sleeve.castShadow = true;
    pivot.add(sleeve);
    const hand = new THREE.Mesh(new THREE.BoxGeometry(0.34, 0.22, 0.36), skinMat);
    hand.position.set(0, -0.84, 0);
    hand.castShadow = true;
    pivot.add(hand);
    torso.add(pivot);
    return pivot;
  };
  const leftArm = makeArm(-1);
  const rightArm = makeArm(1);

  // Solid block legs pivoted at hips
  const makeLeg = (side) => {
    const pivot = new THREE.Group();
    pivot.position.set(side * 0.23, 0.92, 0);
    const leg = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.78, 0.44), pantsMat);
    leg.position.set(0, -0.39, 0);
    leg.castShadow = true;
    pivot.add(leg);
    const foot = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.14, 0.48), shoeMat);
    foot.position.set(0, -0.85, 0.02);
    foot.castShadow = true;
    pivot.add(foot);
    root.add(pivot);
    return pivot;
  };
  const leftLeg = makeLeg(-1);
  const rightLeg = makeLeg(1);

  return {
    root,
    torso,
    head,
    leftArm,
    rightArm,
    leftLeg,
    rightLeg,
    faceMat,
    skin,
    currentFace: face,
  };
}

export function setFace(avatar, mood) {
  if (avatar.currentFace === mood) return;
  avatar.faceMat.map = drawFaceCanvas(mood, avatar.skin);
  avatar.faceMat.needsUpdate = true;
  avatar.currentFace = mood;
}

const DEG = Math.PI / 180;
function applyRot(obj, angles) {
  if (!angles) return;
  obj.rotation.set(
    (angles[0] || 0) * DEG,
    (angles[1] || 0) * DEG,
    (angles[2] || 0) * DEG,
  );
}

export function poseAvatar(avatar, pose = {}) {
  if (pose.root_pos) {
    avatar.root.position.set(pose.root_pos[0], pose.root_pos[1], pose.root_pos[2]);
  }
  if (pose.root_rot) {
    applyRot(avatar.root, pose.root_rot);
  }
  const hipY = 0.92 + (pose.hip_y || 0);
  avatar.torso.position.y = hipY;
  avatar.leftLeg.position.y = hipY;
  avatar.rightLeg.position.y = hipY;

  applyRot(avatar.torso, pose.torso || [0, 0, 0]);
  applyRot(avatar.head, pose.head || [0, 0, 0]);
  applyRot(avatar.leftArm, pose.l_arm || [0, 0, -6]);
  applyRot(avatar.rightArm, pose.r_arm || [0, 0, 6]);
  applyRot(avatar.leftLeg, pose.l_leg || [0, 0, 0]);
  applyRot(avatar.rightLeg, pose.r_leg || [0, 0, 0]);

  if (pose.face) setFace(avatar, pose.face);
}
