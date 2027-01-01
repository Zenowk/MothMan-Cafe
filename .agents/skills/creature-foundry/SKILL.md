---
name: creature-foundry
description: Create, validate, and reuse 3D monsters and non-human characters across the local Monster Vault (`src/monsters.py`), native Blender 5.x EEVEE/Cycles (headless `bpy` or optional `blender-mcp`), and opt-in Roblox Studio generators. Use whenever an episode needs a new or recurring creature instead of hand-coding primitive blocks or plushie-proportioned skulls.
---

# Creature Foundry & Reusable Monster Library

Never build a hero monster out of bare primitive cubes, stick limbs, or cute toy-proportioned skulls. Follow the routing order and the **Anti-Plushie / Uncanny Anatomy** standard below so every engine (and every model, including Claude) produces grounded, genuinely unsettling horror silhouettes.

## 1. Non-negotiable rules

- **Zero primitive stick or plushie monsters:** Never ship bare block assemblies, Funko/baby head-to-body ratios, oversized round puppy eyes, button noses, or teddy-bear fur collars.
- **Keep contrast readable in dark scenes:** Use dark charcoal, bone-ash, or weathered slate tones (`#1d212b` to `#282e3b`) with lighter horn, tendon, pinhole-eye, or chitin contrast instead of flat pitch-black `#000000`, so silhouettes read cleanly under dim sodium or rim light.
- **Verify every rig before animating:** Validate Blender `Armature` weight painting (or `Rig.sanitize()` + `Rig.inspect()` only when `roblox-rigging` is enabled). Moving an unrigged `0`-joint mesh with `:PivotTo()` alone is rejected.
- **No unauthorized Robux spend:** Roblox Studio's native generators run on a free daily allowance. Never enable paid Robux overage ("Get More Usage") or upload public Marketplace items without explicit creator approval.

## 2. Native Blender 5.x Horror Creature Standard ("Anti-Plushie / Uncanny Anatomy")

Read this before writing any Blender `bpy` creature script or running `blender-mcp`.

1. **Kill the Cute Schema (hard proportion bans):**
   - Never use round spherical heads, baby/Funko head-to-body ratios, oversized glossy round eyes (`eye_width > 18%` of head width), cute button noses, symmetrical bunny-ear antennae, or fluffy teddy-bear neck collars.
   - **Never patch a cute head with gore.** Adding teeth, cracks, or blood to a round doll skull still reads like a plushie. Fix the underlying bone structure first.
2. **Uncanny / Predatory Silhouette:**
   - Push wrong-human or predatory proportions: elongated, narrow, or asymmetrical cranium (`height > 1.4x width`), gaunt sunken cheekbones, disproportionately long or extra-jointed limbs, hunched asymmetrical clavicles, and sharp jagged silhouette breakups.
   - Prefer **faceless, occluded, recessed, or tiny pinhole eyes** deep inside dark sockets over big glossy cartoon eyeballs.
3. **Organic Geometry & Modifiers (no bare primitives or painted cracks):**
   - Build torsos, ribs, and limbs using Blender `Skin`, `Metaball`, `Subdivision Surface`, multi-scale `Displace` (`MUSGRAVE`/`NOISE`/`VORONOI`), and `Shrinkwrap` chitin plates or stretched tendons instead of bare spheres/cylinders.
   - Carve cracks, fissures, and bone seams into actual geometry/displacement rather than painting black lines onto a smooth dome.
   - **Retopology & baking (RAM + speed guard):** Decimate or QuadriFlow heavy sculpted or AI-generated meshes down to a clean triangle budget (`<= 40K-65K` tris) while preserving silhouette, and bake high-poly detail into Normal + Ambient Occlusion maps so Blender stays fast within 32 GB RAM.
   - **Geometry Nodes & SDFs for worlds/organic mass:** Use Blender Geometry Nodes for repeating set dressing (rocks, trees, floorboards, fences) and Metaballs/SDFs for organic forms with exposed parameters for fast retakes.
4. **Grounded Horror Shaders (zero uniform plastic):**
   - Combine `ShaderNodeAmbientOcclusion` (darkening crevices, eye sockets, and jaw hinges) into `Base Color` / crevice masks.
   - Drive **spatially varied `Roughness`**: `0.22-0.35` on wet mucous, corneal film, or chitin vs `0.78-0.92` on dry bone, ash, or matted fibers. Never leave uniform `0.45-0.55` plastic roughness across an entire creature.
   - Add multi-scale `Bump`/normal detail and subtle `Subsurface` on translucent skin or wings.
   - Apply **Life in the Eyes** (off-white sclera, wet clearcoat, single upper catchlight, upper-lid shadow), **Backlit SSS** (thin wings/ears/membranes glow warm while bones/veins stay dark), and **Blender Rigid Body + `cell_fracture`** for physical destruction beats; see [../directing-craft/references/lookdev-realism-20.md](../directing-craft/references/lookdev-realism-20.md).
5. **Mandatory 3-Pass Sculpt + Fresh-Context "Toy vs. Terror" Gate (before rigging or animating):**
   - **Pass 1 (Silhouette & proportions):** Block out the bare untextured mass and render a 3-angle turnaround (`front`, `3/4`, and `dim sodium/rim-lit`).
   - **Fresh-Context "Toy vs. Terror" Audit:** Inspect the turnaround with zero build rationale and ask bluntly: *"Does this read like a plushie, Funko Pop, Spirit Halloween mask, or cartoon doll? Are the eyes too large/round, the head too spherical, or the fur collar too cozy?"* If **YES**, redesign proportions/geometry from scratch before rigging.
   - **Pass 2-3 (Secondary dread & lighting stress-test):** Add sunken sockets, asymmetrical wear, frayed/matted irregular fibers, and re-render under **actual episode lighting** (dim sodium/flashlight rim light, never flat gray studio fill) plus `studio.cmd src/motion_qa.py --silhouette <png>`.

## 3. Creature routing workflow

### Tier 0: Reusable Monster Vault check (`src/monsters.py`)

Check the local vault first so returning series reuse their exact approved creature:

```bat
studio.cmd src/monsters.py list
```

- Local vault files live in `work/monsters/catalog.json` and `studio/Roblox Studio/monsters/<slug>.md` (kept private and Git-ignored).
- Per `Welcome.md`, skip this step for creature-free stories. When a story requires a creature, make a **new rigged creature** (new silhouette, body plan, and rig). Reuse a vault monster only when its own series returns.

### Tier 1: Optional 2D Concept-First Gate (recommended for new hero monsters)

Lock the scary silhouette in 2D in 15 seconds before spending minutes building 3D geometry:

1. Generate a clean **front-facing neutral A-pose 2D character sheet** on a plain light-gray studio background (see [references/prompt-recipes.md](references/prompt-recipes.md)).
2. Verify it passes the **Toy vs. Terror** check (no round cute head, no giant glossy eyes, predatory proportions).
3. Use the approved image as the Blender reference target (or pass into opt-in Roblox Studio via `store_image`).

### Tier 2: Native Blender 5.x (primary pipeline: headless `bpy` or optional `blender-mcp`)

This is the default creation tier for creatures:

1. Check readiness (when using interactive `blender-mcp`) via:
   ```bat
   studio.cmd src/blender_mcp.py --check
   ```
   Use `--print-config` (or opt-in `--write-omp` / `--write-antigravity`) to wire the MCP entry, then click **Connect to MCP server** inside Blender's addon panel.
2. Follow **Section 2 (Anti-Plushie / Uncanny Anatomy)** and **Recipe F** in [references/prompt-recipes.md](references/prompt-recipes.md) to build grounded geometry with `Skin`, `Metaball`, `Subsurf`, `Displace`, and AO/roughness-varied shaders.
3. Build a clean non-humanoid `Armature` (root, spine, neck, head, jaw, shoulder/limb chains, wing/tail bones as needed), test weight deformation at extremes, and export `.glb` for Three.js (`loadGLB`) when needed or keep native `.blend` for EEVEE/Cycles.
4. Keep concurrent Blender processes capped at **2 max (1 for heavy EEVEE/MPFB scenes)** per `AGENTS.md`.

### Tier 3: Opt-in Roblox Studio Native Generators (only when `roblox-studio-engine` is enabled)

Check your free daily allowance inside Studio via **Assistant > `...` > Usage**, then match the tool to the creature's body plan:

| Creature type | MCP tool & key arguments | Why |
| --- | --- | --- |
| **Bulky / humanoid / tall horror beast** | `generate_avatar` (`pipelineName="npc"`, `r15Plus=false`, `dynamicHead=false`, optional `attachedImageUri` from `store_image`) | Outputs a real textured, pre-rigged R15 monster (~3-5 min) ready for `Rig.inspect()` and `Motor6D` posing. |
| **Quadruped / spider / multi-limbed crawler** | `generate_mesh` (`segmentation="explicit"`, `partNames=["torso","head","front_left_leg","front_right_leg","back_left_leg","back_right_leg"]`, optional `hintImage` from `store_image`) | Outputs a textured multi-part `MeshPart` hierarchy separated into named limbs ready to bind with `Motor6D` joints. |
| **Existing single-piece static mesh** | `segment_mesh` (up to 5 named `parts`) or `auto_setup_avatar` (humanoid shapes only) | Splits rigid static props into articulated sub-parts or converts static humanoid meshes into R15 rigs. |
| **Instant fallback / quota-cap path** | `search_asset` + `insert_asset` -> immediate `Rig.sanitize()` | Finds Creator Store rigged monsters cleanly at zero generation wait (strip every script immediately). |

**Prompt hygiene for Studio generators:** Put anatomy, silhouette, surface material, and color contrast in the prompt; keep room lighting, fog, and camera notes out. Always ask for an upright, front-facing neutral A-pose on `generate_avatar` so limbs stay cleanly separated for rigging, then pose crouches or crawls later with `Motor6D` joints.

## 4. Post-generation verification and banking

Once a monster passes the **Toy vs. Terror** check:

1. **Sanitize & inspect:** Confirm clean Blender `Armature` + weight paint (or `Rig.sanitize(model)` and `Rig.inspect(model)` in opt-in Roblox Studio).
2. **Reference scale & silhouette check:** Place the monster beside a standard human actor under active episode lighting, inspect the 3-angle turnaround (`front`, `3/4`, `dim rim-lit`), and pass `studio.cmd src/motion_qa.py --silhouette <png>`.
3. **Register into the local Monster Vault:** Per `Welcome.md`, save new monsters with `--status approved` automatically once model, 3-angle silhouette, Toy vs. Terror, and motion gates pass (episode cuts still require owner approval):

```bat
studio.cmd src/monsters.py add <slug> --name "Creature Name" --engine blender-eevee --rig armature --scale 1.25 --tags "horror,predatory" --status approved
```

Copy or adapt [templates/monster.md](../../../templates/monster.md) inside `studio/Roblox Studio/monsters/<slug>.md` (created automatically by `monsters.py add`) for joint contracts and appearance notes.
