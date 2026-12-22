// The 'analog' look: PS1 ordered dithering on the chunky picture, then a CRT tube at output resolution.
// Every knob is live. Set them in setup() or per frame, for example `ctx.crt.curve = 0`.
import * as THREE from 'three';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';

export const CRT_DEFAULTS = {
  dither: 1, // 4x4 Bayer strength; 0 turns it off
  levels: 32, // colour steps per channel; 32 is the PS1's 15-bit colour
  curve: 0.045, // barrel bend at the edges
  corner: 0.075, // rounded corner radius, as a share of the frame width
  edge: 0.012, // softness of the glass edge
  vignette: 0.34, // darkening toward the corners
  scan: 0.2, // scanline depth in the darks; bright rows keep about half of it
  glow: 0.34, // phosphor halo around whites
  threshold: 0.62, // brightness where the halo starts
  fringe: 0.18, // red and blue drift, in chunky pixels
  gain: 1.06, // makes up for the light the scanlines take
};

const VERTEX = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';

// Runs at the chunky resolution, one Bayer cell per 4x4 block of game pixels.
const DITHER = `
uniform sampler2D tDiffuse; uniform vec2 rows; uniform float dither, levels; varying vec2 vUv;
float bayer2(vec2 a){ a = floor(a); return fract(a.x / 2.0 + a.y * a.y * 0.75); }
float bayer4(vec2 a){ return bayer2(0.5 * a) * 0.25 + bayer2(a); }
void main(){
  vec4 c = texture2D(tDiffuse, vUv);
  float d = (bayer4(floor(vUv * rows)) - 0.46875) * dither, n = levels - 1.0;
  gl_FragColor = vec4(clamp(floor(c.rgb * n + 0.5 + d) / n, 0.0, 1.0), 1.0);
}`;

// Runs at the output resolution, so the curve, the scanlines and the glass edge stay smooth.
const TUBE = `
uniform sampler2D map; uniform vec2 rows, size;
uniform float curve, corner, edge, vignette, scan, glow, threshold, fringe, gain; varying vec2 vUv;
// Hard pixels with one output pixel of blending at the seams, so a bent grid does not shimmer.
vec3 pick(vec2 uv){
  vec2 p = uv * rows, seam = floor(p + 0.5), f = clamp((p - seam) / max(fwidth(p), 1e-5), -0.5, 0.5);
  return texture2D(map, (seam + f) / rows).rgb;
}
float hot(vec3 c){ return smoothstep(threshold, 1.0, max(c.r, max(c.g, c.b))); }
void main(){
  vec2 c = vUv * 2.0 - 1.0;
  c *= (1.0 + curve * c.yx * c.yx) / (1.0 + 0.35 * curve);
  vec2 uv = c * 0.5 + 0.5, px = 1.0 / rows;
  vec3 col = pick(uv);
  if (fringe > 0.0) { col.r = pick(uv + vec2(px.x * fringe, 0.0)).r; col.b = pick(uv - vec2(px.x * fringe, 0.0)).b; }
  vec3 halo = vec3(0.0); float total = 0.0;
  if (glow > 0.0) {
    for (int i = 0; i < 16; i++) {
      float a = float(i) * 2.39996, r = 0.9 + 0.62 * float(i) * 0.5, w = exp(-r * r / 14.0);
      vec3 s = texture2D(map, uv + vec2(cos(a), sin(a)) * r * px).rgb;
      halo += s * hot(s) * w; total += w;
    }
    halo /= total;
  }
  float luma = dot(col, vec3(0.299, 0.587, 0.114)), wave = abs(fract(uv.y * rows.y) * 2.0 - 1.0);
  col *= 1.0 - scan * wave * wave * (1.0 - 0.5 * luma);
  col = col * gain + halo * glow * (1.0 - col);
  col *= 1.0 - vignette * smoothstep(0.35, 1.5, dot(c, c) * 0.72);
  // Rounded glass
  vec2 half_ = vec2(1.0, size.y / size.x), q = abs(c * half_) - half_ + corner * 2.0;
  float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - corner * 2.0;
  col *= 1.0 - smoothstep(-edge, edge * 0.35, d);
  gl_FragColor = vec4(col, 1.0);
}`;

const pick = (names, knobs) => Object.fromEntries(names.map((k) => [k, { value: knobs[k] }]));

// Adds the dither pass to `composer` and returns { knobs, render }: render() puts the composed picture on the canvas.
export function createCrt(renderer, composer, { cols, rows, width, height }, overrides = {}) {
  const knobs = { ...CRT_DEFAULTS, ...overrides };
  const grid = new THREE.Vector2(cols, rows);
  const dither = new ShaderPass({ uniforms: { tDiffuse: { value: null }, rows: { value: grid }, ...pick(['dither', 'levels'], knobs) }, vertexShader: VERTEX, fragmentShader: DITHER });
  composer.addPass(dither);
  composer.renderToScreen = false;
  const names = ['curve', 'corner', 'edge', 'vignette', 'scan', 'glow', 'threshold', 'fringe', 'gain'];
  const tube = new THREE.ShaderMaterial({
    uniforms: { map: { value: null }, rows: { value: grid }, size: { value: new THREE.Vector2(width, height) }, ...pick(names, knobs) },
    vertexShader: VERTEX, fragmentShader: TUBE, depthTest: false, depthWrite: false, toneMapped: false,
  });
  const scene = new THREE.Scene();
  scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), tube));
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  return {
    knobs,
    render() {
      for (const k of ['dither', 'levels']) dither.uniforms[k].value = knobs[k];
      for (const k of names) tube.uniforms[k].value = knobs[k];
      composer.render();
      tube.uniforms.map.value = composer.readBuffer.texture;
      renderer.setRenderTarget(null);
      renderer.render(scene, camera);
    },
  };
}
