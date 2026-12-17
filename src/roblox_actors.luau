--!strict
-- Clip-driven Roblox actors for scripted Studio shots.
--
-- Spawns R15 avatars from HumanoidDescriptions (real catalog hair and clothing),
-- swaps the head for a flush block head with a SurfaceGui cartoon face, and
-- poses every frame deterministically by scrubbing real AnimationTracks:
-- TimePosition is set per layer, weights are applied, then Animator:StepAnimations(0)
-- writes the joints. No hand-set joint angles, so motion is exactly the authored clip.
--
--   local A = require(module)
--   local lily = A.spawn({name = "Lily", parent = workspace, desc = {...}, height = 0.8})
--   A.pose(lily, {{clip = A.CLIP.walk, time = t, weight = 1}})
--   A.face(lily, "sleepy")
--   A.place(lily, CFrame.new(0, 0, 0))   -- feet on the given floor CFrame

local Players = game:GetService("Players")

local A = {}

-- Default R15 clips shipped in every avatar's Animate script.
A.CLIP = {
	idle = 507766388,
	idleLook = 507766666,
	walk = 913402848,
	run = 913376220,
	jump = 507765000,
	fall = 507767968,
	climb = 507765644,
	sit = 2506281703,
	wave = 507770239,
	point = 507770453,
	cheer = 507770677,
	laugh = 507770818,
}

export type Actor = {
	model: Model,
	root: BasePart,
	animator: Animator,
	tracks: { [number]: AnimationTrack },
	hipHeight: number,
	face: SurfaceGui,
	expression: string,
}

local function blockHead(model: Model, size: Vector3, skin: Color3): BasePart
	local old = model:FindFirstChild("Head") :: BasePart
	local head = Instance.new("Part")
	head.Name = "Head"
	head.Size = size
	head.Color = skin
	head.Material = Enum.Material.SmoothPlastic
	head.TopSurface = Enum.SurfaceType.Smooth
	head.BottomSurface = Enum.SurfaceType.Smooth
	head.CFrame = old.CFrame
	head.CanCollide = false
	head.Anchored = false
	head.Massless = true
	-- Move rig/accessory attachments and joint constraints across, scaled to the new block.
	local k = Vector3.new(size.X / old.Size.X, size.Y / old.Size.Y, size.Z / old.Size.Z)
	for _, child in old:GetChildren() do
		if child:IsA("Attachment") then
			child.Position = child.Position * k
			child.Parent = head
		elseif child:IsA("Constraint") or child:IsA("NoCollisionConstraint") then
			child.Parent = head
		end
	end
	for _, d in model:GetDescendants() do
		if d:IsA("JointInstance") then
			if d.Part0 == old then d.Part0 = head end
			if d.Part1 == old then d.Part1 = head end
		elseif d:IsA("WeldConstraint") then
			if d.Part0 == old then d.Part0 = head end
			if d.Part1 == old then d.Part1 = head end
		elseif d:IsA("NoCollisionConstraint") then
			if d.Part0 == old then d.Part0 = head end
			if d.Part1 == old then d.Part1 = head end
		end
	end
	head.Parent = model
	old:Destroy()
	-- Grow head accessories (hair, hats) with the head so they still fit it.
	local grow = math.max(k.X, k.Y, k.Z)
	for _, acc in model:GetChildren() do
		local h = acc:IsA("Accessory") and acc:FindFirstChild("Handle")
		if h and h:IsA("BasePart") then
			local att = h:FindFirstChildOfClass("Attachment")
			if att and head:FindFirstChild(att.Name) then
				local mesh = h:FindFirstChildOfClass("SpecialMesh")
				if mesh then
					mesh.Scale *= grow
				else
					h.Size *= grow
				end
				att.Position *= grow
			end
		end
	end
	return head
end

-- Accessories ship with RigidConstraints, which only the physics solver enforces, so in
-- Edit mode hair and hats would stay behind when the body animates. Swap them for classic
-- Welds, which the engine keeps rigid every frame without simulation.
local function weldAccessories(model: Model)
	for _, acc in model:GetChildren() do
		local h = acc:IsA("Accessory") and acc:FindFirstChild("Handle")
		if not (h and h:IsA("BasePart")) then continue end
		local att = h:FindFirstChildOfClass("Attachment")
		local target: Attachment? = nil
		if att then
			for _, d in model:GetDescendants() do
				if d:IsA("Attachment") and d.Name == att.Name and d.Parent ~= h and not d:IsDescendantOf(acc) then
					target = d
					break
				end
			end
		end
		for _, c in h:GetChildren() do
			if c:IsA("RigidConstraint") or c:IsA("JointInstance") or c:IsA("WeldConstraint") then c:Destroy() end
		end
		if att and target then
			local w = Instance.new("Weld")
			w.Name = "AccessoryWeld"
			w.Part0 = target.Parent :: BasePart
			w.Part1 = h
			w.C0 = target.CFrame
			w.C1 = att.CFrame
			w.Parent = h
		end
		h.Anchored = false
		h.CanCollide = false
		h.Massless = true
	end
end

-- Face artwork: plain Frames on the head's Front face, so it sits flush and takes room light.
local INK = Color3.fromRGB(28, 22, 24)

local function el(parent: Instance, props: { [string]: any }, round: number?): Frame
	local f = Instance.new("Frame")
	f.BorderSizePixel = 0
	f.AnchorPoint = Vector2.new(0.5, 0.5)
	f.BackgroundColor3 = INK
	for k, v in props do
		(f :: any)[k] = v
	end
	if round then
		local c = Instance.new("UICorner")
		c.CornerRadius = UDim.new(round, 0)
		c.Parent = f
	end
	f.Parent = parent
	return f
end

local function arc(parent: Instance, x: number, y: number, w: number, h: number, thick: number, up: boolean, fill: Color3?)
	-- Half an ellipse outline: a clipped ring. up=true draws the top half (frown / closed lid), false the bottom (smile).
	local clip = el(parent, {
		Position = UDim2.fromScale(x, y + (up and -h / 4 or h / 4)),
		Size = UDim2.fromScale(w + 0.02, h / 2),
		BackgroundTransparency = 1,
		ClipsDescendants = true,
	})
	local ring = el(clip, {
		Position = UDim2.fromScale(0.5, up and 1 or 0),
		Size = UDim2.fromScale(w / (w + 0.02), 2),
		BackgroundColor3 = fill or INK,
		BackgroundTransparency = fill and 0 or 1,
	}, 1)
	local s = Instance.new("UIStroke")
	s.Thickness = thick
	s.Color = INK
	s.Parent = ring
end

local function eyes(g: Instance, kind: string)
	for _, x in { 0.33, 0.67 } do
		if kind == "dot" then
			el(g, { Position = UDim2.fromScale(x, 0.43), Size = UDim2.fromScale(0.1, 0.17) }, 1)
			el(g, { Position = UDim2.fromScale(x + 0.018, 0.39), Size = UDim2.fromScale(0.035, 0.05), BackgroundColor3 = Color3.new(1, 1, 1) }, 1)
		elseif kind == "wide" or kind == "terror" then
			local white = el(g, { Position = UDim2.fromScale(x, 0.42), Size = UDim2.fromScale(0.2, 0.26), BackgroundColor3 = Color3.fromRGB(250, 248, 244) }, 1)
			local s = Instance.new("UIStroke")
			s.Thickness = 3
			s.Color = INK
			s.Parent = white
			local p = kind == "terror" and 0.28 or 0.42
			el(white, { Position = UDim2.fromScale(0.5, 0.5), Size = UDim2.fromScale(p, p * 0.8) }, 1)
		elseif kind == "closed" then
			arc(g, x, 0.46, 0.15, 0.1, 3, false)
		elseif kind == "void" then
			el(g, { Position = UDim2.fromScale(x, 0.42), Size = UDim2.fromScale(0.26, 0.34), BackgroundColor3 = Color3.fromRGB(4, 3, 6) }, 1)
			el(g, { Position = UDim2.fromScale(x + 0.04, 0.38), Size = UDim2.fromScale(0.03, 0.035), BackgroundColor3 = Color3.fromRGB(170, 180, 200) }, 1)
		end
	end
end

local function brows(g: Instance, tilt: number, y: number)
	for i, x in { 0.33, 0.67 } do
		local f = el(g, { Position = UDim2.fromScale(x, y), Size = UDim2.fromScale(0.15, 0.035) }, 1)
		-- tilt < 0 lifts the inner ends (worry), tilt > 0 drops them (anger).
		f.Rotation = (i == 1 and tilt or -tilt)
	end
end

local FACES: { [string]: (Instance) -> () } = {
	neutral = function(g)
		eyes(g, "dot")
		brows(g, 0, 0.25)
		el(g, { Position = UDim2.fromScale(0.5, 0.72), Size = UDim2.fromScale(0.16, 0.035) }, 1)
	end,
	smile = function(g)
		eyes(g, "dot")
		brows(g, -6, 0.24)
		arc(g, 0.5, 0.66, 0.26, 0.16, 3, false)
	end,
	worried = function(g)
		eyes(g, "dot")
		brows(g, -16, 0.25)
		arc(g, 0.5, 0.77, 0.18, 0.09, 3, true)
	end,
	scared = function(g)
		eyes(g, "wide")
		brows(g, -18, 0.2)
		el(g, { Position = UDim2.fromScale(0.5, 0.76), Size = UDim2.fromScale(0.12, 0.13) }, 1)
	end,
	terror = function(g)
		eyes(g, "terror")
		brows(g, -22, 0.18)
		local m = el(g, { Position = UDim2.fromScale(0.5, 0.78), Size = UDim2.fromScale(0.2, 0.16) }, 0.5)
		el(m, { Position = UDim2.fromScale(0.5, 0.2), Size = UDim2.fromScale(0.8, 0.22), BackgroundColor3 = Color3.new(1, 1, 1) }, 0.3)
	end,
	sleepy = function(g)
		eyes(g, "closed")
		brows(g, 6, 0.3)
		el(g, { Position = UDim2.fromScale(0.5, 0.74), Size = UDim2.fromScale(0.07, 0.08) }, 1)
	end,
	whisper = function(g)
		eyes(g, "dot")
		brows(g, -12, 0.25)
		el(g, { Position = UDim2.fromScale(0.5, 0.74), Size = UDim2.fromScale(0.08, 0.07) }, 1)
	end,
	void = function(g)
		eyes(g, "void")
		el(g, { Position = UDim2.fromScale(0.5, 0.75), Size = UDim2.fromScale(0.1, 0.03) }, 1)
	end,
	voidSpeak = function(g)
		eyes(g, "void")
		el(g, { Position = UDim2.fromScale(0.5, 0.75), Size = UDim2.fromScale(0.09, 0.08), BackgroundColor3 = Color3.fromRGB(4, 3, 6) }, 1)
	end,
	voidGrin = function(g)
		eyes(g, "void")
		local m = el(g, { Position = UDim2.fromScale(0.5, 0.74), Size = UDim2.fromScale(0.5, 0.12), BackgroundColor3 = Color3.fromRGB(4, 3, 6) }, 0.5)
		for i = 0, 6 do
			el(m, { Position = UDim2.fromScale(0.14 + i * 0.12, 0.5), Size = UDim2.fromScale(0.07, 0.6), BackgroundColor3 = Color3.fromRGB(236, 232, 220) }, 0.2)
		end
	end,
}
A.FACES = FACES

function A.face(actor: Actor, expression: string)
	if actor.expression == expression then return end
	actor.face:ClearAllChildren()
	local paint = FACES[expression]
	assert(paint, "unknown expression " .. expression)
	paint(actor.face)
	actor.expression = expression
end

export type Spec = {
	name: string,
	parent: Instance,
	desc: { [string]: any },
	skin: Color3?,
	height: number?, -- HeightScale
	width: number?,
	headScale: number?,
	headShape: Vector3?, -- block head size as a multiple of the avatar's own head (default slightly wide)
}

function A.spawn(spec: Spec): Actor
	local d = Instance.new("HumanoidDescription")
	local skin = spec.skin or Color3.fromRGB(234, 184, 146)
	for _, part in { "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg", "Torso" } do
		(d :: any)[part .. "Color"] = skin
	end
	d.HeightScale = spec.height or 1
	d.WidthScale = spec.width or 1
	d.HeadScale = spec.headScale or 1
	d.BodyTypeScale = 0
	d.ProportionScale = 0
	local layered = {}
	for k, v in spec.desc do
		if k == "Layered" then
			for i, item in v do
				local acc = Instance.new("AccessoryDescription") :: any
				acc.AssetId = item.id
				acc.AccessoryType = item.type
				acc.Order = i
				acc.IsLayered = true
				table.insert(layered, acc)
			end
		else
			(d :: any)[k] = v
		end
	end
	if #layered > 0 then
		d:SetAccessories(layered, true)
	end
	local model = Players:CreateHumanoidModelFromDescription(d, Enum.HumanoidRigType.R15)
	model.Name = spec.name
	-- Sanitize: actors are driven only by this module.
	for _, s in model:GetDescendants() do
		if s:IsA("LuaSourceContainer") then s:Destroy() end
	end
	local hum = model:FindFirstChildOfClass("Humanoid") :: Humanoid
	hum.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
	hum.HealthDisplayType = Enum.HumanoidHealthDisplayType.AlwaysOff
	local old = model:FindFirstChild("Head") :: BasePart
	local head = blockHead(model, old.Size * (spec.headShape or Vector3.new(1.12, 1.0, 1.0)), skin)
	local g = Instance.new("SurfaceGui")
	g.Name = "Face"
	g.Face = Enum.NormalId.Front
	g.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
	g.PixelsPerStud = 256
	g.LightInfluence = 1
	g.Brightness = 1
	g.Parent = head
	local root = model:FindFirstChild("HumanoidRootPart") :: BasePart
	root.Anchored = true
	model.PrimaryPart = root
	local animator = hum:FindFirstChildOfClass("Animator") or Instance.new("Animator", hum)
	model.Parent = spec.parent
	-- The Humanoid builds accessory joints on parenting; replace them afterwards.
	task.wait()
	weldAccessories(model)
	local actor: Actor = {
		model = model,
		root = root,
		animator = animator :: Animator,
		tracks = {},
		hipHeight = hum.HipHeight,
		face = g,
		expression = "",
	}
	A.face(actor, "neutral")
	return actor
end

function A.track(actor: Actor, id: number): AnimationTrack
	local tr = actor.tracks[id]
	if tr then return tr end
	local a = Instance.new("Animation")
	a.AnimationId = "rbxassetid://" .. id
	tr = actor.animator:LoadAnimation(a)
	local t0 = os.clock()
	while tr.Length == 0 and os.clock() - t0 < 10 do
		task.wait(0.05)
	end
	assert(tr.Length > 0, "clip failed to load " .. id)
	tr.Looped = false
	tr.Priority = Enum.AnimationPriority.Core
	actor.tracks[id] = tr
	return tr
end

export type Layer = { clip: number, time: number, weight: number?, loop: boolean? }

-- Pose an actor from clip layers; times are clip-local seconds.
function A.pose(actor: Actor, layers: { Layer })
	local used = {}
	for i, l in layers do
		local tr = A.track(actor, l.clip)
		used[tr] = true
		if not tr.IsPlaying then
			tr:Play(0, 1, 0)
		end
		tr.Priority = (i == 1) and Enum.AnimationPriority.Core or Enum.AnimationPriority.Action
		local len = tr.Length
		local t = l.time
		if l.loop ~= false then
			t = t % len
		else
			t = math.clamp(t, 0, len - 1 / 60)
		end
		tr.TimePosition = t
		tr:AdjustWeight(math.max(l.weight or 1, 0.001), 0)
		tr:AdjustSpeed(0)
	end
	for _, tr in actor.tracks do
		if not used[tr] and tr.IsPlaying then
			tr:Stop(0)
		end
	end
	actor.animator:StepAnimations(0)
end

-- Re-seat a head accessory (hair, hood) on the block head: scale it and set its centre
-- offset from the head centre, in head space. Use when a catalog mesh was cut for round heads.
function A.fit(actor: Actor, pattern: string, scale: number, offset: Vector3, rot: Vector3?)
	local head = actor.model:FindFirstChild("Head") :: BasePart
	for _, acc in actor.model:GetChildren() do
		if acc:IsA("Accessory") and acc.Name:lower():find(pattern:lower()) then
			local h = acc:FindFirstChild("Handle") :: BasePart
			local mesh = h:FindFirstChildOfClass("SpecialMesh")
			if mesh then
				mesh.Scale *= scale
			else
				h.Size *= scale
			end
			local w = h:FindFirstChild("AccessoryWeld") :: Weld
			w.Part0 = head
			local r = rot or Vector3.zero
			w.C0 = CFrame.new(offset) * CFrame.Angles(math.rad(r.X), math.rad(r.Y), math.rad(r.Z))
			w.C1 = CFrame.identity
		end
	end
end

-- Place the actor so its feet stand on `floor` (a CFrame on the ground, facing its LookVector).
function A.place(actor: Actor, floor: CFrame, lift: number?)
	local up = actor.hipHeight + actor.root.Size.Y / 2 + (lift or 0)
	actor.model:PivotTo(floor * CFrame.new(0, up, 0))
end

return A
