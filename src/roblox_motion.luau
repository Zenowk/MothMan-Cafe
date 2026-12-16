--!strict
-- Reusable Roblox Studio rigging, sanitation, deterministic posing, and Motion QA telemetry library.
-- Keep scene-specific story choreography out of this module.

local M = {}

local function rad3(deg: { number }?): CFrame
	if not deg then
		return CFrame.identity
	end
	return CFrame.Angles(math.rad(deg[1] or 0), math.rad(deg[2] or 0), math.rad(deg[3] or 0))
end

local function clamp01(u: number): number
	if u <= 0 then
		return 0
	elseif u >= 1 then
		return 1
	end
	return u
end

M.Ease = {}

function M.Ease.linear(u: number): number
	return clamp01(u)
end

function M.Ease.smoothstep(u: number): number
	local t = clamp01(u)
	return t * t * (3 - 2 * t)
end

function M.Ease.inQuad(u: number): number
	local t = clamp01(u)
	return t * t
end

function M.Ease.outCubic(u: number): number
	local t = clamp01(u)
	return 1 - (1 - t) ^ 3
end

function M.Ease.outBack(u: number, overshoot: number?): number
	local t = clamp01(u) - 1
	local s = overshoot or 1.35
	return 1 + (s + 1) * t * t * t + s * t * t
end

function M.Ease.snapImpact(u: number): number
	local t = clamp01(u)
	return t == 0 and 0 or 2 ^ (10 * t - 10)
end

M.Rig = {}

function M.Rig.inspect(model: Model)
	local motors = {}
	local bones = {}
	local constraints = {}
	local scripts = {}
	local baseParts = {}
	for _, d in ipairs(model:GetDescendants()) do
		if d:IsA("Motor6D") then
			table.insert(motors, d.Name)
		elseif d:IsA("Bone") then
			table.insert(bones, d.Name)
		elseif d:IsA("AnimationConstraint") or d:IsA("BallSocketConstraint") then
			table.insert(constraints, d.ClassName .. ":" .. d.Name)
		elseif d:IsA("LuaSourceContainer") then
			table.insert(scripts, d:GetFullName())
		elseif d:IsA("BasePart") then
			table.insert(baseParts, d)
		end
	end

	local hum = model:FindFirstChildOfClass("Humanoid")
	local rigType = "RigidStatic"
	if hum and hum.RigType == Enum.HumanoidRigType.R6 then
		rigType = "R6"
	elseif hum and hum.RigType == Enum.HumanoidRigType.R15 then
		rigType = "R15"
	elseif #motors > 0 then
		rigType = "CustomMotor6D"
	elseif #bones > 0 then
		rigType = "SkinnedBone"
	end

	local issues = {}
	if #scripts > 0 then
		table.insert(issues, string.format("%d embedded script(s) must be stripped", #scripts))
	end
	if #motors == 0 and #bones == 0 then
		table.insert(issues, "No Motor6D joints or Bones found; cannot articulate beyond PivotTo")
	end
	if not model.PrimaryPart and not model:FindFirstChild("HumanoidRootPart") then
		table.insert(issues, "Missing HumanoidRootPart or PrimaryPart anchor root")
	end

	-- AvatarJointUpgrade is a RolloutState, and scripts cannot read it (RobloxScript capability).
	-- Read it when the host allows it; otherwise confirm it in the Properties panel or the saved file.
	local ajuReadable, aju = pcall(function()
		return (game:GetService("StarterPlayer") :: any).AvatarJointUpgrade
	end)
	if ajuReadable and hum and aju ~= Enum.RolloutState.Disabled and rigType == "R6" then
		table.insert(issues, "StarterPlayer.AvatarJointUpgrade should be Disabled for R6 Motor6D posing")
	end

	return {
		ajuChecked = ajuReadable,
		name = model.Name,
		rigType = rigType,
		animatable = (#motors > 0 or #bones > 0) and #scripts == 0,
		jointCount = #motors + #bones,
		motorNames = motors,
		boneCount = #bones,
		constraintCount = #constraints,
		scriptCount = #scripts,
		partCount = #baseParts,
		issues = issues,
	}
end

function M.Rig.sanitize(model: Model): { string }
	local removed = {}
	for _, d in ipairs(model:GetDescendants()) do
		if d:IsA("LuaSourceContainer") then
			table.insert(removed, d:GetFullName())
			d:Destroy()
		end
	end
	return removed
end

function M.Rig.bind(model: Model)
	local rootPart = model:FindFirstChild("HumanoidRootPart") or model.PrimaryPart
	assert(rootPart and rootPart:IsA("BasePart"), "Model needs HumanoidRootPart or PrimaryPart to bind")
	-- Model:PivotTo must move the root, not whichever part the asset happened to mark as primary.
	model.PrimaryPart = rootPart :: BasePart
	local motors: { [string]: { joint: Motor6D, baseC0: CFrame } } = {}
	local bones: { [string]: { bone: Bone, baseCFrame: CFrame } } = {}

	for _, d in ipairs(model:GetDescendants()) do
		if d:IsA("BasePart") then
			d.Anchored = (d == rootPart)
		elseif d:IsA("Motor6D") then
			assert(motors[d.Name] == nil, "Duplicate Motor6D name: " .. d.Name)
			-- The first bind records the rest C0 on the joint, so a rig left posed by an earlier run never becomes the new rest.
			local rest = d:GetAttribute("RestC0") or d.C0
			d:SetAttribute("RestC0", rest)
			d.C0 = rest
			motors[d.Name] = { joint = d, baseC0 = rest }
		elseif d:IsA("Bone") then
			bones[d.Name] = { bone = d, baseCFrame = d.CFrame }
		end
	end

	return {
		model = model,
		root = rootPart :: BasePart,
		motors = motors,
		bones = bones,
	}
end

-- Restore rest joints and anchor every part so the rig is static again (Play mode must not drop a posed rig).
function M.Rig.unbind(handle)
	for _, entry in pairs(handle.motors) do
		entry.joint.C0 = entry.baseC0
	end
	for _, entry in pairs(handle.bones) do
		entry.bone.CFrame = entry.baseCFrame
	end
	for _, d in ipairs(handle.model:GetDescendants()) do
		if d:IsA("BasePart") then
			d.Anchored = true
		end
	end
end

-- Rotate one joint about its parent socket. The rotation is written in the parent part's axes, so
-- R6 hip and shoulder C0 axis swaps never change what "pitch" means. rot is a CFrame (rotation only).
-- offset (optional, parent axes) moves the socket itself, e.g. to seat R6 legs on a surface.
function M.Rig.setJoint(handle, name: string, rot: CFrame, offset: Vector3?)
	local entry = handle.motors[name]
	assert(entry, "Unknown joint: " .. name)
	entry.joint.C0 = CFrame.new(entry.baseC0.Position + (offset or Vector3.zero)) * rot.Rotation * entry.baseC0.Rotation
end

-- Rotate a joint's child about a point in the parent's space (for example a seated torso leaning about its hips).
-- Returns the transform applied to the child in parent space, so dependent joints can counter it.
function M.Rig.setJointAbout(handle, name: string, rot: CFrame, pivot: Vector3): CFrame
	local entry = handle.motors[name]
	assert(entry, "Unknown joint: " .. name)
	local turn = CFrame.new(pivot) * rot.Rotation * CFrame.new(-pivot)
	entry.joint.C0 = turn * entry.baseC0
	return turn
end

-- Rig checklist step: every joint must visibly move its child by +degrees about two axes, then return to rest.
-- Returns the names of joints that failed to move (disabled, anchored child, or broken Part0/Part1 link).
function M.Rig.sweepTest(handle, degrees: number): { string }
	local failed = {}
	local angle = math.rad(degrees)
	for name, entry in pairs(handle.motors) do
		local child = entry.joint.Part1
		local moved = true
		for _, axis in ipairs({ Vector3.xAxis, Vector3.yAxis }) do
			local before = child.CFrame
			M.Rig.setJoint(handle, name, CFrame.fromAxisAngle(axis, angle))
			local turn = select(2, (before:Inverse() * child.CFrame):ToAxisAngle())
			entry.joint.C0 = entry.baseC0
			if math.abs(math.deg(turn)) < degrees * 0.5 then
				moved = false
			end
		end
		if not moved then
			table.insert(failed, name)
		end
	end
	return failed
end

-- Shortest-arc rotation that carries direction a onto direction b.
function M.fromTo(a: Vector3, b: Vector3): CFrame
	local ua, ub = a.Unit, b.Unit
	local d = ua:Dot(ub)
	if d > 0.999999 then
		return CFrame.identity
	end
	if d < -0.999999 then
		local axis = ua:Cross(Vector3.xAxis)
		if axis.Magnitude < 1e-3 then
			axis = ua:Cross(Vector3.zAxis)
		end
		return CFrame.fromAxisAngle(axis.Unit, math.pi)
	end
	return CFrame.fromAxisAngle(ua:Cross(ub).Unit, math.acos(math.clamp(d, -1, 1)))
end

-- Point a child bone (a vector in the child part's own frame, e.g. socket to next socket) along a world direction.
function M.Rig.aimJoint(handle, name: string, boneLocal: Vector3, dirWorld: Vector3)
	local entry = handle.motors[name]
	assert(entry, "Unknown joint: " .. name)
	local j = entry.joint
	local rest = entry.baseC0.Rotation * j.C1.Rotation:Inverse()
	local want = j.Part0.CFrame.Rotation:Inverse() * dirWorld
	M.Rig.setJoint(handle, name, M.fromTo(rest * boneLocal, want))
end

-- Two-bone IK: elbow/knee position for a limb rooted at origin that must reach target.
-- pole picks the bend side. reach is clamped so the limb never over-extends or inverts.
function M.twoBone(origin: Vector3, target: Vector3, l1: number, l2: number, pole: Vector3): (Vector3, Vector3)
	local to = target - origin
	local dir = to.Unit
	local d = math.clamp(to.Magnitude, math.abs(l1 - l2) + 0.01, l1 + l2 - 0.005)
	local a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
	local h = math.sqrt(math.max(l1 * l1 - a * a, 0))
	local side = pole - dir * pole:Dot(dir)
	if side.Magnitude < 1e-4 then
		side = dir:Cross(Vector3.xAxis)
	end
	return origin + dir * a + side.Unit * h, origin + dir * d
end

-- Reach a world-space target with a three-joint limb (shoulder, elbow, wrist; or hip, knee, ankle).
-- The parent chain must already be posed. endRotation (optional) keeps the paw or foot flat on its surface.
-- Returns the wrist socket's remaining distance to target, so callers can flag an unreachable contact.
function M.Rig.reachLimb(handle, chain: { root: string, mid: string, tip: string }, target: Vector3, pole: Vector3, endRotation: CFrame?): number
	local top, mid, tip = handle.motors[chain.root], handle.motors[chain.mid], handle.motors[chain.tip]
	assert(top and mid and tip, "reachLimb needs root, mid and tip joints")
	local v1 = mid.baseC0.Position - top.joint.C1.Position
	local v2 = tip.baseC0.Position - mid.joint.C1.Position
	local origin = top.joint.Part0.CFrame:PointToWorldSpace(top.baseC0.Position)
	local elbow = M.twoBone(origin, target, v1.Magnitude, v2.Magnitude, pole)
	M.Rig.aimJoint(handle, chain.root, v1, elbow - origin)
	local elbowWorld = mid.joint.Part0.CFrame:PointToWorldSpace(mid.baseC0.Position)
	M.Rig.aimJoint(handle, chain.mid, v2, target - elbowWorld)
	local wrist = tip.joint.Part0.CFrame:PointToWorldSpace(tip.baseC0.Position)
	if endRotation then
		local parent = tip.joint.Part0.CFrame.Rotation
		local rest = tip.baseC0.Rotation * tip.joint.C1.Rotation:Inverse()
		M.Rig.setJoint(handle, chain.tip, parent:Inverse() * endRotation.Rotation * rest:Inverse())
	end
	return (wrist - target).Magnitude
end

-- Map friendly canonical pose keys to R6 Motor6D names as well as custom rig overrides.
local R6_MAP = {
	torso = "RootJoint",
	head = "Neck",
	l_arm = "Left Shoulder",
	r_arm = "Right Shoulder",
	l_leg = "Left Hip",
	r_leg = "Right Hip",
}

-- Writes pose angles around each joint's rest C0 (C0 axes). Use setJoint for parent-axis rotations.
function M.Rig.applyPose(handle, pose: { [string]: any }, origin: CFrame?, useTransform: boolean?)
	local baseOrigin = origin or CFrame.identity
	local rpos = pose.root_pos or { 0, 0, 0 }
	local rrot = pose.root_rot or { 0, 0, 0 }
	local hipY = pose.hip_y or 0
	handle.model:PivotTo(baseOrigin * CFrame.new(rpos[1] or 0, (rpos[2] or 0) + hipY, rpos[3] or 0) * rad3(rrot))

	local joints = pose.joints or pose
	for key, val in pairs(joints) do
		if typeof(val) == "table" then
			local motorName = R6_MAP[key] or key
			local entry = handle.motors[motorName]
			if entry then
				local offset = rad3(val)
				if useTransform then
					entry.joint.Transform = offset
				else
					entry.joint.C0 = entry.baseC0 * offset
				end
			else
				local b = handle.bones[motorName]
				if b then
					b.bone.CFrame = b.baseCFrame * rad3(val)
				end
			end
		end
	end
end

-- contactDefs (optional) names world contacts: { paw_l = { part = BasePart, offset = Vector3 (part space), planted = true, surfaceY = world Y of the support }}.
-- surfaceY lets a planted contact rest on a bed or ledge instead of the floor; it is the height QA judges floating or sinking against.
-- Without it, R6 leg parts are reported using the pose's left_planted/right_planted flags.
function M.Rig.sampleTelemetry(handle, t: number, flags: { cut: boolean?, hold: boolean?, impact: boolean? }?, pose: { [string]: any }?, contactDefs: { [string]: { part: BasePart, offset: Vector3?, planted: boolean, surfaceY: number? } }?)
	local pos = handle.root.Position
	local _, ry, _ = handle.root.CFrame:ToOrientation()
	local joints = {}
	for name, entry in pairs(handle.motors) do
		-- Rotation vector (axis * angle, degrees): continuous, unlike Euler angles near gimbal poses.
		local rel = entry.baseC0:Inverse() * entry.joint.C0
		local axis, angle = rel:ToAxisAngle()
		local v = axis * math.deg(angle)
		joints[name] = { v.X, v.Y, v.Z }
	end

	local contacts = {}
	local p = pose or {}
	if contactDefs then
		for name, def in pairs(contactDefs) do
			local w = def.part.CFrame:PointToWorldSpace(def.offset or Vector3.zero)
			contacts[name] = { planted = def.planted == true, pos = { w.X, w.Y, w.Z }, surface_y = def.surfaceY }
		end
	else
		local leftPart = handle.model:FindFirstChild("Left Leg") or handle.model:FindFirstChild("LeftFoot")
		local rightPart = handle.model:FindFirstChild("Right Leg") or handle.model:FindFirstChild("RightFoot")
		if leftPart and leftPart:IsA("BasePart") then
			contacts.left_foot = {
				planted = p.left_planted == true,
				pos = { leftPart.Position.X, leftPart.Position.Y - leftPart.Size.Y * 0.5, leftPart.Position.Z },
			}
		end
		if rightPart and rightPart:IsA("BasePart") then
			contacts.right_foot = {
				planted = p.right_planted == true,
				pos = { rightPart.Position.X, rightPart.Position.Y - rightPart.Size.Y * 0.5, rightPart.Position.Z },
			}
		end
	end

	return {
		t = t,
		cut = (flags and flags.cut) == true,
		hold = (flags and flags.hold) == true,
		impact = (flags and flags.impact) == true,
		root_pos = { pos.X, pos.Y, pos.Z },
		root_rot = { 0, math.deg(ry), 0 },
		joints = joints,
		contacts = contacts,
	}
end

M.Clips = {}

function M.Clips.walkCycle(u: number, speed: number?, intensity: number?)
	local s = (speed or 1) * 2 * math.pi
	local amp = intensity or 1
	local swing = math.sin(u * s)
	local bob = (math.abs(swing) * 0.08 - 0.02) * amp
	return {
		hip_y = bob,
		torso = { 4 * amp, -5 * swing * amp, 0 },
		head = { -2 * amp, 3 * swing * amp, 0 },
		l_arm = { -22 * swing * amp, 0, 8 },
		r_arm = { 22 * swing * amp, 0, -8 },
		l_leg = { 28 * swing * amp, 0, 0 },
		r_leg = { -28 * swing * amp, 0, 0 },
		left_planted = swing <= 0.15,
		right_planted = swing >= -0.15,
	}
end

function M.Clips.idleBreath(u: number, intensity: number?)
	local amp = intensity or 1
	local breath = math.sin(u * 2 * math.pi)
	return {
		hip_y = 0.02 * (0.5 + 0.5 * breath) * amp,
		torso = { 1.2 * breath * amp, 1.5 * math.sin(u * math.pi), 0 },
		l_arm = { 4 * amp, 0, 6 + 2 * breath * amp },
		r_arm = { 4 * amp, 0, -6 - 2 * breath * amp },
		left_planted = true,
		right_planted = true,
	}
end

return M
