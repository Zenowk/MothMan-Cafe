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

	local aju = game:GetService("StarterPlayer").AvatarJointUpgrade
	if hum and aju ~= Enum.AvatarJointUpgrade.Disabled and rigType == "R6" then
		table.insert(issues, "StarterPlayer.AvatarJointUpgrade should be Disabled for R6 Motor6D posing")
	end

	return {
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
	local motors: { [string]: { joint: Motor6D, baseC0: CFrame } } = {}
	local bones: { [string]: { bone: Bone, baseCFrame: CFrame } } = {}

	for _, d in ipairs(model:GetDescendants()) do
		if d:IsA("BasePart") then
			d.Anchored = (d == rootPart)
		elseif d:IsA("Motor6D") then
			local existing = model:FindFirstChild(d.Name, true)
			motors[d.Name] = { joint = d, baseC0 = d.C0 }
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

-- Map friendly canonical pose keys to R6 Motor6D names as well as custom rig overrides.
local R6_MAP = {
	torso = "RootJoint",
	head = "Neck",
	l_arm = "Left Shoulder",
	r_arm = "Right Shoulder",
	l_leg = "Left Hip",
	r_leg = "Right Hip",
}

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

function M.Rig.sampleTelemetry(handle, t: number, flags: { cut: boolean?, hold: boolean?, impact: boolean? }?, pose: { [string]: any }?)
	local pos = handle.root.Position
	local _, ry, _ = handle.root.CFrame:ToOrientation()
	local joints = {}
	for name, entry in pairs(handle.motors) do
		local rel = entry.baseC0:Inverse() * entry.joint.C0
		local rx, ryJ, rz = rel:ToOrientation()
		joints[name] = { math.deg(rx), math.deg(ryJ), math.deg(rz) }
	end

	local contacts = {}
	local p = pose or {}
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
