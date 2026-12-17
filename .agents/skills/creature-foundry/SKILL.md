---
name: creature-foundry
description: Create, validate, and reuse 3D monsters and non-human characters across Roblox Studio native generators, optional Blender MCP, Creator Store assets, and the local Monster Vault (`src/monsters.py`). Use whenever an episode needs a new or recurring creature instead of hand-coding primitive blocks or stick limbs.
---

# Creature Foundry & Reusable Monster Library

Never build a hero monster or signature creature out of bare primitive Luau `Part` cubes or thin sticks. Follow the routing order below to reuse proven rigs or generate real textured, articulated 3D creatures with clear visual hierarchy.

## 1. Non-negotiable rules

- **Zero primitive stick monsters:** Never assemble a hero horror creature out of un-sculpted `Part` boxes and skinny cylinders when 3D generators, rigged assets, or Blender kits are available.
- **Keep contrast readable in dark scenes:** Use dark charcoal or slate tones (`#1d212b` to `#282e3b`) with lighter horn, eye, tooth, or fur contrast instead of flat pitch-black `#000000`, so silhouettes read cleanly under moonlight or rim light.
- **Verify every rig before animating:** Run `Rig.sanitize()` and `Rig.inspect()` (`src/roblox_motion.luau`) on every imported or generated model. Moving an unrigged `0`-joint mesh with `:PivotTo()` alone is rejected.
- **No unauthorized Robux spend:** Roblox Studio's native generators run on a free daily allowance. Never enable paid Robux overage ("Get More Usage") or upload public Marketplace items without explicit creator approval.

## 2. Four-tier creature routing workflow

### Tier 0: Reusable Monster Vault first (`src/monsters.py`)

Before creating anything new, check whether a recurring monster or clean base rig already exists locally:

```bat
studio.cmd src/monsters.py list
```

- Local vault files live in `work/monsters/catalog.json` and `studio/Roblox Studio/monsters/<slug>.md` (kept private and Git-ignored).
- Reuse approved recurring creatures directly, or clone and re-dress/re-horn an existing base rig instead of regenerating from scratch.

### Tier 1: Optional 2D Concept-First Gate (recommended for new hero or recurring monsters)

Spend 15 seconds locking in the visual design in 2D before waiting 3-5 minutes on 3D generation:

1. Generate a clean **front-facing neutral A-pose 2D character sheet** on a plain light-gray studio background (see [references/prompt-recipes.md](references/prompt-recipes.md)).
2. Get quick owner sign-off on silhouette, bulk, horns, eyes, and horror read (or iterate 2D cleanly until it lands).
3. Pass the approved image straight into Roblox Studio (`store_image` -> `attachedImageUri` / `hintImage`) or use it as the reference target inside Blender.

### Tier 2A: Roblox Studio Free Native Generators (when using Roblox Studio)

Check your free daily allowance inside Studio via **Assistant > `...` > Usage**, then match the tool to the creature's body plan:

| Creature type | MCP tool & key arguments | Why |
| --- | --- | --- |
| **Bulky / humanoid / tall horror beast** | `generate_avatar` (`pipelineName="npc"`, `r15Plus=false`, `dynamicHead=false`, optional `attachedImageUri` from `store_image`) | Outputs a real textured, pre-rigged R15 monster (~3-5 min) ready for `Rig.inspect()` and `Motor6D` posing. |
| **Quadruped / spider / multi-limbed crawler** | `generate_mesh` (`segmentation="explicit"`, `partNames=["torso","head","front_left_leg","front_right_leg","back_left_leg","back_right_leg"]`, optional `hintImage` from `store_image`) | Outputs a textured multi-part `MeshPart` hierarchy separated into named limbs ready to bind with `Motor6D` joints. |
| **Existing single-piece static mesh** | `segment_mesh` (up to 5 named `parts`) or `auto_setup_avatar` (humanoid shapes only) | Splits rigid static props into articulated sub-parts or converts static humanoid meshes into R15 rigs. |
| **Instant fallback / quota-cap path** | `search_asset` + `insert_asset` -> immediate `Rig.sanitize()` | Finds Creator Store rigged monsters cleanly at zero generation wait (strip every script immediately). |

**Prompt hygiene for Studio generators:** Put anatomy, silhouette, surface material, and color contrast in the prompt; keep room lighting, fog, and camera notes out. Always ask for an upright, front-facing neutral A-pose on `generate_avatar` so limbs stay cleanly separated for rigging, then pose crouches or crawls later with `Motor6D` joints.

### Tier 2B: Optional Blender MCP (user opt-in, dual-engine workflow)

When the creator enables **Blender MCP** (`blender-mcp` running inside Blender 3.0+):

1. Check readiness via:
   ```bat
   studio.cmd src/blender_mcp.py --check
   ```
   Use `--print-config` (or opt-in `--write-omp` / `--write-antigravity`) to wire the MCP entry, then click **Connect to MCP server** inside Blender's addon panel.
2. **Use Blender MCP for its strengths:**
   - **PS1 / low-poly analog horror creatures** (`style='lowpoly'` or `'analog'`): sharp faceted silhouettes, vertex colors, and crisp nearest-neighbor pixel textures loaded into Three.js with `loadGLB` (`.glb`) or Roblox Studio (`.fbx`).
   - **Kitbashing & customizing recurring monsters:** Adjust shoulder bulk, swap horns/claws/jaws, widen menacing grins, or refine silhouette proportions on an existing base mesh.
   - **Custom non-humanoid `Armature` rigging:** Build clean multi-limbed or winged skeletons and test weight paint before exporting `.fbx` cleanly.
3. **What to avoid in Blender MCP:** Do not ask an LLM to script high-detail organic muscles from bare `bpy` code cubes/spheres from scratch. Start from sculpted/generated base meshes, low-poly block-outs, or modular horns/claws/heads.

## 3. Post-generation verification and banking

Once a monster enters the scene:

1. **Sanitize & inspect:** Run `Rig.sanitize(model)` and `Rig.inspect(model)` (`src/roblox_motion.luau`), confirming valid `Motor6D` or `Bone` chains and zero embedded scripts or `WeldConstraint` viewport boxes.
2. **Reference scale & visibility check:** Place the monster beside a standard human actor under active scene lighting, clear `Selection:Set({})` so no gizmos show, and capture **1 clean approval still**.
3. **Register into the local Monster Vault:** Save approved monsters so sequels and future episodes reuse them in one second:

```bat
studio.cmd src/monsters.py add <slug> --name "Creature Name" --engine roblox-studio --rig r15 --asset-id <id> --scale 1.25 --tags "horror,bulky,horned" --status approved
```

Copy or adapt [templates/monster.md](../../templates/monster.md) inside `studio/Roblox Studio/monsters/<slug>.md` (created automatically by `monsters.py add`) for joint contracts and appearance notes.
