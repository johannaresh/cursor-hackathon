-- baseline_client.lua (adventure)
-- Scaffolding template for non-LLM client UI. Filled by
-- builder.apply_story_to_template() before being injected into the .rbxlx.
-- Active pipeline currently uses LLM-generated Lua via builder.generate_local_script.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local TweenService = game:GetService("TweenService")

local player = Players.LocalPlayer
local PlayerGui = player:WaitForChild("PlayerGui")

local WORLD_NAME = "{{WORLD_NAME}}"
local FIRST_OBJECTIVE = "{{FIRST_OBJECTIVE}}"
local WIN_CONDITION = "{{WIN_CONDITION}}"

local screen = Instance.new("ScreenGui")
screen.Name = "GameUI"
screen.Parent = PlayerGui

local title = Instance.new("TextLabel")
title.Text = WORLD_NAME
title.Font = Enum.Font.GothamBold
title.TextScaled = true
title.Size = UDim2.new(0.6, 0, 0.08, 0)
title.Position = UDim2.new(0.2, 0, 0.02, 0)
title.BackgroundTransparency = 0.4
title.BackgroundColor3 = Color3.new(0, 0, 0)
title.TextColor3 = Color3.new(1, 1, 1)
title.Parent = screen
