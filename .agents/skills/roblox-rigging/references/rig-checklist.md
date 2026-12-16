# Rig Capability Checklist & Conversion Rules

Run `Rig.inspect(model)` from `src/roblox_motion.luau` on every human character, creature, and articulated prop (doors, crates, cabinets) before writing scene choreography.

## 1. Acceptance Criteria (All Must Pass)

- [ ] **Zero Embedded Scripts:** `Rig.sanitize(model)` returned clean or stripped all `Script`, `LocalScript`, and `ModuleScript` descendants immediately after `insert_asset`.
- [ ] **Articulation Verified:** `jointCount > 0` (`Motor6D` or `Bone`). Static single-mesh models with zero joints are **REJECTED** for acting (allow only for static background furniture).
- [ ] **Valid Root & Anchoring:** Model has `HumanoidRootPart` (or `PrimaryPart` for custom rigs) anchored, and child limbs unanchored with intact `Part0`/`Part1` links.
- [ ] **Proportion & Scale Lock:** Height and limb scale match target scene (`4.5-5.5` studs for Roblox R6/R15 teen/adult; scaled intentionally for creatures) with feet bottom resting flush on `floor_y`.
- [ ] **R6 / AJU Check:** `StarterPlayer.AvatarJointUpgrade == Disabled` confirmed whenever animating R6 `Motor6D` rigs.
- [ ] **Accessory / Hair Fit:** Hair and clothes (`Accessory` / `Shirt` / `Pants`) do not cover the face decal or clip through torso shoulders; face card uses `Weld` (not `WeldConstraint`).
- [ ] **Zero Sculpted Fingers:** Hands stay solid Roblox-style block geometry matching house rules.

## 2. Converting or Replacing a Static Creator Store Creature

When `search_asset` / `insert_asset` returns a great-looking monster with `jointCount == 0` (`RigidStatic`):

1. **Test if clean parts exist:** Inspect `model:GetChildren()`.
   - If the creature is a **single baked `MeshPart`** with arms fused to the body -> **Reject and replace** with either a multi-part model, segmented Studio mesh (`segment_mesh` MCP tool when available), or custom multi-part `CustomMotor6D` build using clean Roblox-aesthetic parts.
   - If the creature already has **distinct sub-parts / sub-models** (torso, head, upper/lower left & right arms, legs/hips, horns/jaw) glued together with `Weld` or anchored:
     1. Unanchor all sub-parts except `RootPart`.
     2. Delete static welds joining movable limbs to torso.
     3. Position each pivot cleanly at the anatomical socket (shoulder socket, neck base, hip socket, elbow/knee hinge).
     4. Create named `Motor6D` joints (`RootJoint`, `Neck`, `LeftShoulder`, `LeftElbow`, `RightShoulder`, `RightElbow`, `LeftHip`, `RightHip`) with explicit `C0` and `C1` offsets pointing outward from parent socket -> limb pivot.
     5. Run `Rig.bind(model)` and test a `+45 deg` sweep on every joint before saving the rigged `.rbxm`/instance in `ServerStorage`.
