# Creature Prompt Recipes & Reuse Blueprints

Use these clean, tested prompt structures with Roblox Studio's native generators (`generate_avatar`, `generate_mesh`, `store_image`), 2D concept tools, or Blender MCP kits. Keep every prompt focused strictly on anatomy, silhouette, material contrast, and neutral A-pose geometry.

## Universal 3D prompt rules

1. **Avoid pure black:** Describe surfaces as **dark charcoal, ash slate, weathered obsidian-gray, or shadowed indigo** with subtle chest/brow highlights so muscles, fur, and limb separation stay visible in dim horror shots.
2. **Zero scene or lighting words:** Omit "dark bedroom", "moonlight", "spooky fog", or camera angles from 3D asset prompts; those belong in your scene script.
3. **Neutral upright A-pose for rigged avatars:** Tell `generate_avatar` to stand upright, facing straight forward, arms slightly angled away from the torso so shoulders and torso weights separate cleanly.
4. **Match world aesthetic:** Specify *"stylized Roblox horror creature"* for Studio R6/R15 worlds or *"crisp PS1 low-poly horror creature, faceted geometry, minimal triangles"* for low-poly/analog worlds.

---

## Recipe A: 2D concept sheet first (`image-generator` -> `store_image`)

Generate and approve the silhouette in 15 seconds before calling 3D generation:

> Full-body front view 3D stylized Roblox horror character concept of `[CREATURE ROLE AND BUILD]`, `[COLOR CONTRAST AND SURFACE TEXTURE]`, `[HORNS / EYES / JAW / CLAW FEATURES]`, standing upright in a clean neutral A-pose on a plain light-gray studio background, even flat lighting, clear limb separation, no shadows, no text, no scenery.

Once approved, pass the saved PNG to Roblox Studio via `store_image` and supply its `IMAGEID_<id>` URI as `attachedImageUri` (`generate_avatar`) or `hintImage` (`generate_mesh`).

---

## Recipe B: Bulky humanoid (`generate_avatar`)

- **Tool:** `generate_avatar`
- **Arguments:** `pipelineName="npc"`, `r15Plus=false`, `dynamicHead=false`
- **Text prompt:**

> Stylized Roblox `[ROLE]`, bulky broad-shouldered build, `[TORSO / ARM / LEG SHAPE]`, `[SURFACE AND MAIN COLOR]` with `[LIGHTER CONTRAST AREA]`, `[HEAD FEATURES]`, `[EYES AND MOUTH]`, standing upright in neutral A-pose facing forward, clean game-ready Roblox creature proportions

Pose crouches, hunches and recoils afterward using `Motor6D` offsets.

---

## Recipe C: Four-legged or multi-limbed creature (`generate_mesh`)

- **Tool:** `generate_mesh`
- **Arguments:** `segmentation="explicit"`, `partNames=["torso", "head", "front_left_leg", "front_right_leg", "back_left_leg", "back_right_leg"]`, `maxTriangles=12000`
- **Text prompt:**

> Stylized Roblox four-legged `[ROLE]`, `[TORSO SHAPE AND COLOR]`, `[HEAD FEATURES]`, four `[LIMB SHAPE]` limbs splayed outward with clear joint gaps, `[SURFACE CONTRAST]`, clean game-ready 3D creature mesh

After generation, attach `Motor6D` joints at each shoulder, hip, and neck seam (`src/roblox_motion.luau`) and validate with `Rig.inspect()`.

---

## Recipe D: Tall thin humanoid (`generate_avatar`)

- **Tool:** `generate_avatar`
- **Arguments:** `pipelineName="npc"`, `r15Plus=false`, `dynamicHead=true` (when subtle jaw/head facial rigging helps) or `false`
- **Text prompt:**

> Stylized Roblox tall thin `[ROLE]`, elongated narrow torso, `[ARM LENGTH AND SHAPE]`, `[CLOTHING AND SKIN CONTRAST]`, `[EYES AND MOUTH]`, standing upright in clean neutral A-pose facing forward, game-ready stylized proportions

---

## Recipe E: PS1 / low-poly analog horror entity (Blender MCP + Three.js)

- **Pipeline:** Blender 3.0+/5.x via `blender-mcp` -> export `.glb` / `.obj` (or procedural Three.js geometry in the scene module)
- **Design brief for agent:**

> Build a faceted PS1-era low-poly horror entity (`400-1,200` triangles total, flat shading, crisp silhouette). Proportions: asymmetrical hunched shoulders, elongated forearm silhouette, sharp angular jaw, and two stark pale eyes (`#e6ecff`) set in deep dark charcoal (`#1a1d24`) facial planes. Rig to a clean minimal bone hierarchy (`Root`, `Spine`, `Head`, `Arm.L/R`, `Leg.L/R`) and verify weight separation before exporting.

---

## Recipe F: Grounded Native Blender 5.x Horror Creature (Anti-Plushie Blueprint)

Use this blueprint whenever building a hero horror monster in headless Blender `bpy` or `blender-mcp` so the result looks like a real nightmare instead of a round toy or plushie:

- **Proportions & cranium (kill the cute schema):**
  - Head ratio: narrow, elongated, or slightly skewed (`height >= 1.4x width`, never a round sphere or Funko/baby dome).
  - Eye rule: recessed hollow sockets (`eye_width <= 12%` of head width) with tiny pinhole pupils, veiled membranes, or completely faceless bone-slate crowns. Never glossy oversized oval/round eyes.
  - Nose/jaw: gaunt concave cheeks, pronounced zygomatic ridge, stretched or hinged lower mandible (no cute button nose).
  - Limbs & stance: hunched asymmetrical clavicles, long thin forearm-to-upper-arm ratio (`>= 1.25x`), crooked multi-segment fingers/claws or stilt appendages.
- **Modifier stack (no bare primitives):**
  1. `Skin` (or `Metaball` remeshed) over an organic spine/rib/limb wireframe.
  2. `Subdivision Surface` (level 1-2 viewport/render) for continuous tension across joints.
  3. Multi-scale `Displace` (`MUSGRAVE`/`NOISE` macro warp + fine `VORONOI` pore/crack relief) so cracks and ridges are real silhouette geometry, not flat painted black lines.
  4. Separate `Shrinkwrap`/extruded chitin plates, torn membrane wings, or sparse clumped matted hair cards (never a fluffy symmetrical teddy-bear collar).
- **Grounded shader graph (zero uniform plastic):**
  - `ShaderNodeAmbientOcclusion` (Distance `0.25-0.6`, Samples `16`) -> `ColorRamp` multiplying `Base Color` to darken sockets, ribs, and creases naturally.
  - **Wet-vs-dry `Roughness` map** driven by `Noise` + AO cavity mask: `0.22-0.35` on wet inner jaws, eyes, or chitin ridges vs `0.78-0.92` on dry ash, bone, and dusty membrane (never uniform `0.45-0.55`).
  - Subtle `Subsurface Weight` (`0.08-0.25`) only on translucent skin, ears or wing membranes.
- **Mandatory 3-angle turnaround stress-test:**
  - Render `front`, `3/4`, and **dim sodium/flashlight rim-lit** views (never trust flat gray studio lighting alone).
  - Run a fresh-context **Toy vs. Terror** check: if it resembles a plushie, mask, Funko Pop, or cartoon doll in ANY angle, scrap and rebuild the base proportions before rigging or animating.

