// Stream rigid scene data, not WebGL pixels. Send geometry and canvas art once per session.
export function createSampler({ scene, camera, mod, ctx }) {
  const seen = new Set(), previous = new Map();
  return async t => {
    await mod.direct?.(t, ctx);
    scene.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);
    const extra = mod.eevee?.(t, ctx);
    const frame = { t, extra, camera: camera.matrixWorld.elements, fov: camera.fov,
      background: scene.background?.isColor ? scene.background.toArray() : [0,0,0],
      meshes: {}, images: {}, materials: {}, updates: {}, lights: [], fill: [0,0,0] };
    function changed(id, value) {
      const text = JSON.stringify(value);
      if (previous.get(id) === text) return false;
      previous.set(id, text);
      return true;
    }
    function material(m) {
      const map = m.map;
      if (map && !seen.has(map.uuid)) {
        let canvas = map.image;
        if (!canvas.toDataURL) {
          canvas = document.createElement('canvas');
          canvas.width = map.image.width; canvas.height = map.image.height;
          canvas.getContext('2d').drawImage(map.image, 0, 0);
        }
        frame.images[map.uuid] = canvas.toDataURL().split(',')[1];
        seen.add(map.uuid);
      }
      map?.updateMatrix();
      const data = {rgb:m.color.toArray(), alpha:m.transparent ? m.opacity : 1,
        rough:m.roughness ?? .6, metal:m.metalness ?? 0, frost:m.transmission > 0,
        emit:m.emissive?.clone().multiplyScalar(m.emissiveIntensity).toArray(),
        unlit:!!(m.isMeshBasicMaterial || m.isLineBasicMaterial), map:map?.uuid, uv:map?.matrix.elements};
      if (changed(m.uuid,data)) frame.materials[m.uuid] = data;
      return m.uuid;
    }
    scene.traverse(o => {
      if (o.isLight) {
        if (o.isAmbientLight || o.isHemisphereLight) {
          o.color.toArray().forEach((v,i)=>frame.fill[i]+=v*o.intensity);
        } else frame.lights.push({id:o.uuid, type:o.type, rgb:o.color.toArray(), power:o.intensity,
          position:o.matrixWorld.elements.slice(12,15), target:o.target?.matrixWorld.elements.slice(12,15),
          angle:o.angle, penumbra:o.penumbra, shadow:o.castShadow});
        return;
      }
      if (!o.isMesh && !o.isLineSegments) return;
      if (o.isSkinnedMesh || o.isInstancedMesh) throw Error('Bake skinned or instanced meshes into a .blend scene for EEVEE');
      let visible=true;
      for(let a=o;a;a=a.parent) if(!a.visible || a.userData.eeveeReplace) visible=false;
      if (!visible && !previous.has(o.uuid)) return;
      const g=o.geometry;
      const materials=[].concat(o.material).map(material);
      const record={matrix:o.matrixWorld.elements, materials, visible, geo:g.uuid, lines:o.isLineSegments};
      if (!seen.has(g.uuid)) {
        if (!o.isLineSegments) frame.meshes[g.uuid]={xyz:Array.from(g.attributes.position.array),
          uv:g.attributes.uv && Array.from(g.attributes.uv.array), index:g.index && Array.from(g.index.array), groups:g.groups};
        seen.add(g.uuid);
      }
      if (o.isLineSegments) record.points=Array.from(g.attributes.position.array);
      if (o.isLineSegments || changed(o.uuid,record)) frame.updates[o.uuid]=record;
    });
    return JSON.stringify(frame);
  };
}
