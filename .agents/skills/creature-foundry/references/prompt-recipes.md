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

## Recipe B: Hulking broad-shouldered horror guardian (`generate_avatar`)

- **Tool:** `generate_avatar`
- **Arguments:** `pipelineName="npc"`, `r15Plus=false`, `dynamicHead=false`
- **Text prompt:**

> Stylized Roblox horror monster guardian, hulking broad-shouldered build with massive hunched upper torso tapering to heavy bent legs and thick clawed arms, dark charcoal matted fur with lighter slate-gray chest shading for contrast, two thick curved pale-gray horns, heavy brow ridge, bright glowing white pinhole eyes, eerie closed-jaw fang hint, standing upright in neutral A-pose facing forward, clean game-ready Roblox creature proportions

Pose the crouched emergence, heavy shoulder hunch, or timid recoil afterward using `Motor6D` offsets.

---

## Recipe C: Gaunt four-legged or multi-limbed crawler (`generate_mesh`)

- **Tool:** `generate_mesh`
- **Arguments:** `segmentation="explicit"`, `partNames=["torso", "head", "front_left_leg", "front_right_leg", "back_left_leg", "back_right_leg"]`, `maxTriangles=12000`
- **Text prompt:**

> Stylized Roblox horror four-legged shadow crawler monster, gaunt dark slate-gray ribbed torso, pale skull-like horned head with bright white pinhole eyes, four long bony clawed limbs splayed outward with clear joint gaps, matte rough surface contrast, clean game-ready 3D creature mesh

After generation, attach `Motor6D` joints at each shoulder, hip, and neck seam (`src/roblox_motion.luau`) and validate with `Rig.inspect()`.

---

## Recipe D: Tall gaunt hallway stalker (`generate_avatar`)

- **Tool:** `generate_avatar`
- **Arguments:** `pipelineName="npc"`, `r15Plus=false`, `dynamicHead=true` (when subtle jaw/head facial rigging helps) or `false`
- **Text prompt:**

> Stylized Roblox horror tall gaunt stalker creature, elongated narrow torso, abnormally long slender arms reaching past knees, dark weathered charcoal coat and skin contrast, hollow shadowed eye sockets with tiny pale staring pupils, subtle eerie elongated grin, standing upright in clean neutral A-pose facing forward, game-ready stylized proportions

---

## Recipe E: PS1 / low-poly analog horror entity (Blender MCP + Three.js)

- **Pipeline:** Blender 3.0+/5.x via `blender-mcp` -> export `.glb` / `.obj` (or procedural Three.js geometry in the scene module)
- **Design brief for agent:**

> Build a faceted PS1-era low-poly horror entity (`400-1,200` triangles total, flat shading, crisp silhouette). Proportions: asymmetrical hunched shoulders, elongated forearm silhouette, sharp angular jaw, and two stark pale eyes (`#e6ecff`) set in deep dark charcoal (`#1a1d24`) facial planes. Rig to a clean minimal bone hierarchy (`Root`, `Spine`, `Head`, `Arm.L/R`, `Leg.L/R`) and verify weight separation before exporting.
