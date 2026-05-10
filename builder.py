import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from groq import AsyncGroq

from config import MAX_TOKENS_SCRIPT, MODEL, TEMPLATES_DIR
from story import strip_code_blocks
from templates import TEMPLATE_PLACEHOLDERS, validate_template

# ---------------------------------------------------------------------------
# Server / client Lua generation (LLM-driven)
# ---------------------------------------------------------------------------

SERVER_SYSTEM = (
    "You are an expert Roblox Lua developer writing a ServerScript. Only use "
    "standard Roblox APIs: game.Workspace, game.Players, game.ReplicatedStorage, "
    "game:GetService(), Instance.new(), RemoteEvents, ProximityPrompts, Touched "
    "events. Never use require() or HttpService. Output ONLY raw Lua, no "
    "backticks, no explanation."
)

LOCAL_SYSTEM = (
    "You are an expert Roblox Lua developer writing a LocalScript for "
    "StarterPlayerScripts. Only use LocalPlayer, ReplicatedStorage RemoteEvents, "
    "and ScreenGui. Output ONLY raw Lua, no backticks, no explanation."
)


async def generate_server_script(groq_client: AsyncGroq, story: dict) -> str:
    npcs = [
        {"id": n["id"], "name": n["name"], "quest_giver": n.get("quest_giver"),
         "dialogue_fallback": n.get("dialogue_fallback", [])}
        for n in story.get("npcs", [])
    ]
    items = [
        {"id": i["id"], "name": i["name"], "quest_id": i.get("quest_id")}
        for i in story.get("items", [])
    ]
    quests = story.get("quests", [])
    win_quest = story.get("win_trigger_quest")
    win_condition = story.get("win_condition", "You won!")

    user_prompt = (
        "Write a complete Roblox server-side ServerScript that implements the "
        "following game logic. The script will live in ServerScriptService.\n\n"
        f"NPCs: {json.dumps(npcs)}\n"
        f"Items: {json.dumps(items)}\n"
        f"Quests: {json.dumps(quests)}\n"
        f"win_trigger_quest: {json.dumps(win_quest)}\n"
        f"win_condition: {json.dumps(win_condition)}\n\n"
        "Implement ALL of the following:\n"
        "1. A quest tracking table keyed by player.UserId, tracking currentQuest "
        "and a completed quests set. Initialize on PlayerAdded with the first "
        "quest as currentQuest.\n"
        "2. On PlayerAdded fire the QuestUpdate RemoteEvent in ReplicatedStorage "
        "with the first quest's objective so the UI shows it immediately.\n"
        "3. For each NPC in the list, locate the matching Model in workspace "
        "using WaitForChild wrapped in pcall, find HumanoidRootPart, add a "
        "ProximityPrompt with ActionText='Talk' and ObjectText set to the NPC "
        "name. On Triggered, pick a random line from dialogue_fallback and fire "
        "the DialogueUpdate RemoteEvent with (player, npcName, line). If this "
        "NPC is a quest_giver and the player's currentQuest matches, fire "
        "QuestUpdate with the next objective.\n"
        "4. For each collectible item, WaitForChild wrapped in pcall, connect a "
        "Touched event. When a player's character touches it, mark the matching "
        "quest progress, Destroy the item, and fire QuestUpdate with the next "
        "objective.\n"
        f"5. When quest {json.dumps(win_quest)} completes, fire the GameWon "
        "RemoteEvent to all players with the win_condition message.\n"
        "6. Find the BackgroundMusic Sound under workspace using WaitForChild "
        "with pcall, and call :Play() when the first player joins.\n"
        "7. Use task.wait() instead of wait(). Wrap every WaitForChild call in "
        "pcall to avoid hard crashes if an Instance is missing.\n\n"
        "The QuestUpdate, DialogueUpdate, and GameWon RemoteEvents already exist "
        "in ReplicatedStorage. Output raw Lua only."
    )

    res = await groq_client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS_SCRIPT,
        temperature=0.2,
        messages=[
            {"role": "system", "content": SERVER_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
    )
    return strip_code_blocks(res.choices[0].message.content)


async def generate_local_script(groq_client: AsyncGroq, story: dict) -> str:
    world_name = story.get("world_name", "World")
    quests = story.get("quests", [])
    first_objective = quests[0].get("objective", "") if quests else ""
    win_condition = story.get("win_condition", "You won!")

    user_prompt = (
        "Write a complete Roblox LocalScript for StarterPlayerScripts that "
        "builds a player UI.\n\n"
        "REQUIRED: Always get PlayerGui using player:WaitForChild('PlayerGui') "
        "never access it directly. First lines must be:\n"
        "local Players = game:GetService('Players')\n"
        "local player = Players.LocalPlayer\n"
        "local PlayerGui = player:WaitForChild('PlayerGui')\n\n"
        "Implement ALL of the following:\n\n"
        f"world_name: {json.dumps(world_name)}\n"
        f"first quest objective: {json.dumps(first_objective)}\n"
        f"win_condition: {json.dumps(win_condition)}\n\n"
        "1. Create a ScreenGui in PlayerGui. At the top of the screen add a "
        "Frame containing a TextLabel showing world_name as a large centered "
        "title with semi-transparent dark background.\n"
        "2. Below the title, a quest objective TextLabel showing the current "
        "objective, initialized to first_objective.\n"
        "3. A dialogue box Frame at the bottom of the screen, hidden by default "
        "(Visible = false). Inside it: an NPC name TextLabel (bold, smaller) "
        "and a dialogue line TextLabel.\n"
        "4. Listen to game.ReplicatedStorage.QuestUpdate.OnClientEvent: update "
        "the objective label text, then briefly flash the frame BackgroundColor3 "
        "to white and tween it back using game:GetService('TweenService').\n"
        "5. Listen to game.ReplicatedStorage.DialogueUpdate.OnClientEvent: set "
        "the NPC name label and dialogue line label, set the dialogue frame "
        "Visible = true, then use task.delay(4, function() ... end) to hide it "
        "after 4 seconds.\n"
        "6. Listen to game.ReplicatedStorage.GameWon.OnClientEvent: replace the "
        "entire UI with a large centered win screen TextLabel showing "
        "win_condition in large text on a bright background.\n"
        "7. Use only standard Font enum values: GothamBold, Gotham, Arial. "
        "Use TweenService for smooth transitions.\n\n"
        "Output raw Lua only."
    )

    res = await groq_client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS_SCRIPT,
        temperature=0.2,
        messages=[
            {"role": "system", "content": LOCAL_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
    )
    return strip_code_blocks(res.choices[0].message.content)


# ---------------------------------------------------------------------------
# Static-template helpers (scaffolding for non-LLM script paths)
# ---------------------------------------------------------------------------

def load_template(template_type: str, script_type: str) -> str:
    """Load a Lua template file from templates/<template_type>/baseline_<script_type>.lua."""
    validate_template(template_type)
    if script_type not in ("server", "client"):
        raise ValueError(f"script_type must be 'server' or 'client', got {script_type!r}")
    path = Path(TEMPLATES_DIR) / template_type / f"baseline_{script_type}.lua"
    if not path.exists():
        raise FileNotFoundError(f"template not found: {path}")
    return path.read_text(encoding="utf-8")


def apply_story_to_template(template: str, story: dict, template_type: str = "adventure") -> str:
    """Substitute {{TOKEN}} placeholders in a template using values from the story dict."""
    validate_template(template_type)
    placeholders = TEMPLATE_PLACEHOLDERS.get(template_type, [])

    quests = story.get("quests", [])
    first_objective = quests[0].get("objective", "") if quests else ""

    values = {
        "WORLD_NAME":       story.get("world_name", "World"),
        "FIRST_OBJECTIVE":  first_objective,
        "WIN_CONDITION":    story.get("win_condition", ""),
        "STORY_JSON":       json.dumps(story),
        "TEAM_A_NAME":      story.get("team_a", "Red"),
        "TEAM_B_NAME":      story.get("team_b", "Blue"),
        "WAVE_COUNT":       str(story.get("wave_count", 10)),
    }

    out = template
    for token in placeholders:
        out = out.replace("{{" + token + "}}", str(values.get(token, "")))
    return out


# ---------------------------------------------------------------------------
# .rbxlx XML
# ---------------------------------------------------------------------------

def _add_string(props, name, value):
    ET.SubElement(props, "string", {"name": name}).text = str(value)

def _add_bool(props, name, value: bool):
    ET.SubElement(props, "bool", {"name": name}).text = "true" if value else "false"

def _add_float(props, name, value: float):
    ET.SubElement(props, "float", {"name": name}).text = str(value)

def _add_token(props, name, value: int):
    ET.SubElement(props, "token", {"name": name}).text = str(value)

def _add_vector3(props, name, x, y, z):
    v = ET.SubElement(props, "Vector3", {"name": name})
    ET.SubElement(v, "X").text = str(x)
    ET.SubElement(v, "Y").text = str(y)
    ET.SubElement(v, "Z").text = str(z)

def _add_cframe(props, name, x, y, z):
    c = ET.SubElement(props, "CoordinateFrame", {"name": name})
    ET.SubElement(c, "X").text = str(x)
    ET.SubElement(c, "Y").text = str(y)
    ET.SubElement(c, "Z").text = str(z)
    for r, v in zip(
        ("R00", "R01", "R02", "R10", "R11", "R12", "R20", "R21", "R22"),
        (1, 0, 0, 0, 1, 0, 0, 0, 1),
    ):
        ET.SubElement(c, r).text = str(v)

def _add_brickcolor(props, name, color: str):
    palette = {
        "medium stone grey": 194, "bright red": 21, "bright blue": 23,
        "bright yellow": 24, "bright green": 37, "bright orange": 105,
        "neon orange": 105, "lime green": 1020, "really black": 1003,
        "white": 1, "black": 26,
    }
    code = palette.get(str(color).lower(), 194)
    ET.SubElement(props, "int", {"name": name}).text = str(code)

def _add_content(props, name, url):
    c = ET.SubElement(props, "Content", {"name": name})
    ET.SubElement(c, "url").text = url

def _add_udim2(props, name, xs, xo, ys, yo):
    u = ET.SubElement(props, "UDim2", {"name": name})
    ET.SubElement(u, "XS").text = str(xs)
    ET.SubElement(u, "XO").text = str(xo)
    ET.SubElement(u, "YS").text = str(ys)
    ET.SubElement(u, "YO").text = str(yo)


_referent_counter = 0
def _next_ref():
    global _referent_counter
    _referent_counter += 1
    return f"RBX{_referent_counter:08d}"


def _make_part(parent, name, sx, sy, sz, px, py, pz, color, anchored=True, material=256):
    part = ET.SubElement(parent, "Item", {"class": "Part", "referent": _next_ref()})
    props = ET.SubElement(part, "Properties")
    _add_string(props, "Name", name)
    _add_bool(props, "Anchored", anchored)
    _add_brickcolor(props, "BrickColor", color)
    _add_token(props, "Material", material)
    _add_vector3(props, "size", sx, sy, sz)
    _add_cframe(props, "CFrame", px, py, pz)
    return part


def build_rbxl(story: dict, server_script: str, local_script: str, audio_id: str) -> bytes:
    root = ET.Element("roblox", attrib={
        "xmlns:xmime": "http://www.w3.org/2005/05/xmlmime",
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:noNamespaceSchemaLocation": "http://www.roblox.com/roblox.xsd",
        "version": "4",
    })

    workspace = ET.SubElement(root, "Item", {"class": "Workspace", "referent": _next_ref()})
    ws_props = ET.SubElement(workspace, "Properties")
    _add_string(ws_props, "Name", "Workspace")

    map_size = story.get("map_size", {"x": 200, "y": 50, "z": 200})
    _make_part(
        workspace, "Baseplate",
        sx=map_size.get("x", 200), sy=1, sz=map_size.get("z", 200),
        px=0, py=-0.5, pz=0,
        color="Medium stone grey", material=272,
    )

    for npc in story.get("npcs", []):
        name = npc.get("name", "NPC")
        pos = npc.get("position", {"x": 0, "y": 3, "z": 0})
        color = npc.get("color", "Bright blue")

        model = ET.SubElement(workspace, "Item", {"class": "Model", "referent": _next_ref()})
        m_props = ET.SubElement(model, "Properties")
        _add_string(m_props, "Name", name)

        part = _make_part(
            model, "HumanoidRootPart",
            sx=2, sy=5, sz=2,
            px=pos.get("x", 0), py=pos.get("y", 3), pz=pos.get("z", 0),
            color=color, material=272,
        )

        prompt = ET.SubElement(part, "Item", {"class": "ProximityPrompt", "referent": _next_ref()})
        pp_props = ET.SubElement(prompt, "Properties")
        _add_string(pp_props, "Name", "Prompt")
        _add_string(pp_props, "ActionText", "Talk")
        _add_string(pp_props, "ObjectText", name)
        _add_float(pp_props, "MaxActivationDistance", 10.0)
        _add_float(pp_props, "HoldDuration", 0.0)

        billboard = ET.SubElement(part, "Item", {"class": "BillboardGui", "referent": _next_ref()})
        b_props = ET.SubElement(billboard, "Properties")
        _add_string(b_props, "Name", "NameTag")
        _add_udim2(b_props, "Size", 0, 100, 0, 30)
        _add_vector3(b_props, "StudsOffset", 0, 3, 0)
        _add_bool(b_props, "AlwaysOnTop", True)

        label = ET.SubElement(billboard, "Item", {"class": "TextLabel", "referent": _next_ref()})
        l_props = ET.SubElement(label, "Properties")
        _add_string(l_props, "Name", "NameLabel")
        _add_string(l_props, "Text", name)
        _add_udim2(l_props, "Size", 1, 0, 1, 0)
        _add_float(l_props, "BackgroundTransparency", 1.0)
        _add_bool(l_props, "TextScaled", True)
        _add_token(l_props, "Font", 8)

    for item in story.get("items", []):
        name = item.get("name", "Item")
        pos = item.get("position", {"x": 0, "y": 1, "z": 0})
        color = item.get("color", "Neon orange")
        _make_part(
            workspace, name,
            sx=2, sy=2, sz=2,
            px=pos.get("x", 0), py=pos.get("y", 1), pz=pos.get("z", 0),
            color=color, anchored=False, material=288,
        )

    sound = ET.SubElement(workspace, "Item", {"class": "Sound", "referent": _next_ref()})
    s_props = ET.SubElement(sound, "Properties")
    _add_string(s_props, "Name", "BackgroundMusic")
    _add_content(s_props, "SoundId", f"rbxassetid://{audio_id}")
    _add_bool(s_props, "Looped", True)
    _add_float(s_props, "Volume", float(story.get("audio", {}).get("volume", 0.6)))
    _add_bool(s_props, "PlayOnRemove", False)

    sss = ET.SubElement(root, "Item", {"class": "ServerScriptService", "referent": _next_ref()})
    sss_props = ET.SubElement(sss, "Properties")
    _add_string(sss_props, "Name", "ServerScriptService")

    server = ET.SubElement(sss, "Item", {"class": "Script", "referent": _next_ref()})
    sv_props = ET.SubElement(server, "Properties")
    _add_string(sv_props, "Name", "GameServer")
    _add_bool(sv_props, "Disabled", False)
    ET.SubElement(sv_props, "ProtectedString", {"name": "Source"}).text = server_script

    starter_player = ET.SubElement(root, "Item", {"class": "StarterPlayer", "referent": _next_ref()})
    sp_props = ET.SubElement(starter_player, "Properties")
    _add_string(sp_props, "Name", "StarterPlayer")

    sps = ET.SubElement(starter_player, "Item", {"class": "StarterPlayerScripts", "referent": _next_ref()})
    sps_props = ET.SubElement(sps, "Properties")
    _add_string(sps_props, "Name", "StarterPlayerScripts")

    local = ET.SubElement(sps, "Item", {"class": "LocalScript", "referent": _next_ref()})
    lc_props = ET.SubElement(local, "Properties")
    _add_string(lc_props, "Name", "GameClient")
    _add_bool(lc_props, "Disabled", False)
    ET.SubElement(lc_props, "ProtectedString", {"name": "Source"}).text = local_script

    rs = ET.SubElement(root, "Item", {"class": "ReplicatedStorage", "referent": _next_ref()})
    rs_props = ET.SubElement(rs, "Properties")
    _add_string(rs_props, "Name", "ReplicatedStorage")
    for ev_name in ("QuestUpdate", "DialogueUpdate", "GameWon"):
        ev = ET.SubElement(rs, "Item", {"class": "RemoteEvent", "referent": _next_ref()})
        ev_props = ET.SubElement(ev, "Properties")
        _add_string(ev_props, "Name", ev_name)

    tree = ET.ElementTree(root)
    buf = io.BytesIO()
    tree.write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


def build_zip(rbxl_bytes: bytes, server_script: str, local_script: str, game_name: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{game_name}.rbxlx", rbxl_bytes)
        zf.writestr("GameServer.lua", server_script)
        zf.writestr("GameClient.lua", local_script)
        zf.writestr("README.txt", (
            f"{game_name} - Roblox story game\n\n"
            "Files:\n"
            f"  {game_name}.rbxlx   - Open in Roblox Studio (File > Open File...)\n"
            "  GameServer.lua    - Server-side game logic (also embedded in rbxlx)\n"
            "  GameClient.lua    - Client-side UI script (also embedded in rbxlx)\n\n"
            "To play:\n"
            "  1. Open Roblox Studio\n"
            f"  2. File > Open File > select {game_name}.rbxlx\n"
            "  3. Press F5 (Play) to test\n"
        ))
    return buf.getvalue()
