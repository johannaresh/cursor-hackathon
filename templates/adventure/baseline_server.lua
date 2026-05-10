-- baseline_server.lua (adventure)
-- Scaffolding template for non-LLM server logic. Filled by
-- builder.apply_story_to_template() before being injected into the .rbxlx.
-- Active pipeline currently uses LLM-generated Lua via builder.generate_server_script.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local HttpService = game:GetService("HttpService")

local STORY = HttpService:JSONDecode([[ {{STORY_JSON}} ]])
local WIN_CONDITION = "{{WIN_CONDITION}}"

local QuestUpdate = ReplicatedStorage:WaitForChild("QuestUpdate")
local DialogueUpdate = ReplicatedStorage:WaitForChild("DialogueUpdate")
local GameWon = ReplicatedStorage:WaitForChild("GameWon")

local quests = {}

Players.PlayerAdded:Connect(function(player)
    local first = STORY.quests and STORY.quests[1]
    quests[player.UserId] = { current = first and first.id, completed = {} }
    if first then
        QuestUpdate:FireClient(player, first.objective)
    end
end)
