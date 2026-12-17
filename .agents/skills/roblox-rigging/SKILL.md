---
name: roblox-rigging
description: Technical rigging and asset validation guide for R6, R15, custom Motor6D creature rigs, Bone skinned meshes, SurfaceGui faces, and script sanitation in Roblox Studio and Three.js (`.glb`). Always validate or bind rigs before blocking animation.
---

# Roblox Rigging & Asset Validation

A model that looks good in a screenshot is **not** animation-ready until its skeleton, joints, scripts, and constraints pass inspection (`src/roblox_motion.luau`). Moving an entire rigid model with `Model:PivotTo()` or `:ScaleTo()` is **never** a substitute for articulated joint animation.

## 1. House rules (non-negotiable)

- **Real Roblox humanoids in Studio:** Human characters in Roblox Studio must be proper **R6** (preferred for authentic classic style) or **R15** humanoid models, never handmade box characters glued together out of loose Parts.
- **Never assemble hero monsters out of bare primitive sticks or cubes:** Follow `.agents/skills/creature-foundry/SKILL.md` and `studio.cmd src/monsters.py list` first. Source hero monsters from the local Monster Vault, Roblox Studio's native free generators (`generate_avatar`, `generate_mesh`, `segment_mesh`), rigged Creator Store assets, or optional Blender MCP, then inspect joints here.
- **Solid block arms and hands:** Keep human arms and hands strictly solid block geometry on character builds (avoid `r15Plus` articulated digits/knuckles when calling `generate_avatar`).
- **Disable `AvatarJointUpgrade` for R6:** Confirm `StarterPlayer.AvatarJointUpgrade = Enum.AvatarJointUpgrade.Disabled` before posing R6 `Motor6D` joints (`Roblox_Studio` MCP scripts check this automatically via `Rig.inspect`).
- **Zero unauthorized uploads / free-model scripts:** Always run `Rig.sanitize(model)` immediately after `insert_asset` to strip every embedded `Script`, `LocalScript`, and `ModuleScript`. Never upload assets without explicit owner approval.
- **Sharp faces with `Weld`, never `WeldConstraint`:** Attach a thin transparent front decal card (`Transparency=1`, `CanCollide=false`, `Massless=true`, `SurfaceGui` `PixelsPerStud=400`, `ImageLabel`) to `Head` using a classic `Weld` (`C0 = CFrame.new(0, 0, -Head.Size.Z * 0.5 - 0.02)`). `WeldConstraint` shows green viewport selection boxes.

## 2. Rig selection and compatibility matrix

| Rig type | Joints | `IKControl` support | MCP `generate_animation` / `auto_setup_avatar` | Best use |
| --- | --- | --- | --- | --- |
| **R6 Humanoid** | `RootJoint`, `Neck`, `Left/Right Shoulder`, `Left/Right Hip` (`Motor6D`) | Limited (single-segment limbs look stiff with IK) | **No** (both MCP tools output/target R15/R15+ only!) | Classic boxy Roblox narrative cast (paired with `src/roblox_motion.luau` procedural clips). |
| **R15 Humanoid** | 15 parts + `Motor6D` (with `AvatarJointUpgrade=Disabled`) | **Full** (`BaseParts` as `EndEffector` + `ChainRoot`) | **Yes** (`generate_avatar(pipelineName="npc", r15Plus=false)`, `generate_animation`, `auto_setup_avatar`) | Characters needing elbows/knees or bulky humanoid/tall monsters generated with `generate_avatar`. |
| **Custom `Motor6D` Creature** | Hierarchical `Motor6D` tree under `HumanoidRootPart`/`Root` | Optional on multi-segment chains | `generate_mesh(segmentation="explicit", partNames=...)` / `segment_mesh` -> manual `Motor6D` joints | Quadrupeds, multi-limbed crawlers, winged/horned creatures split into up to 8 named movable parts (`partNames`). |
| **Skinned Mesh (`Bone`)** | `MeshPart` with internal `Bone` hierarchy | **No direct `Bone` IK** unless bound to R15 BaseParts | Partial (depends on R15 naming) | Drive `Bone.CFrame` / `WorldCFrame` procedurally (`Rig.applyPose` supports `bones`). |
| **RigidStatic (`0` joints)** | None (`MeshPart` / grouped `Parts` only) | None | Convert ONLY if `auto_setup_avatar` fits humanoid shape | **Reject** for creature/hero animation; rebuild into a `CustomMotor6D` hierarchy or replace asset. |

**Avatar Joint Upgrade + `IKControl` warning:** When AJU is enabled on R15, Roblox injects `BallSocketConstraint` physics limits that clamp or snap `IKControl` targets; disable AJU or disable `LimitsEnabled` on conflicting constraints when using IK.

## 3. Root motion vs joint articulation + deterministic Edit posing

1. **Always separate root transform from local joint pose:**
   - Root placement (`PivotTo`) handles floor travel (`XZ`), height transitions (`Y`), and whole-body facing (`yaw`).
   - Local joint transforms (`baseC0 * CFrame.Angles(...)` in Edit mode, or `Motor6D.Transform` in Play/Run mode when driving an `Animator`) articulate spine, neck, shoulders, hips, and limbs cleanly.
2. **Deterministic anchoring for Edit-mode capture:** Bind models with `Rig.bind(model)` (`src/roblox_motion.luau`), which caches every `Motor6D.C0` rest offset, anchors ONLY the `HumanoidRootPart`/`PrimaryPart`, and unanchors child limb `BasePart`s so `Motor6D` updates propagate cleanly without limb detachment.
3. **Never write `Motor6D.Transform` while an `Animator` overwrites it unless layered inside `RunService.Stepped`.** In deterministic Edit-mode capture (`frame(t)`), `baseC0 * offset` is stateless, frame-accurate, and survives Studio crashes (`_G` loss).

## 4. Mandatory Rig Pre-Production Gate

Read and satisfy [references/rig-checklist.md](references/rig-checklist.md) (`Rig.inspect(model)` in Studio) before starting any animation blocking or capture. Reject rigid static props masquerading as characters/creatures.
