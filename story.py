import json
import re

from groq import AsyncGroq

from config import MAX_TOKENS_STORY, MODEL
from templates import get_template_prompt_hint, validate_template

STORY_SYSTEM = (
    "You are a Roblox game designer. Output ONLY valid JSON, no markdown, no "
    "backticks, no explanation. All positions must fit a flat 200x200 stud "
    "baseplate. NPCs must be 20+ studs apart."
)

STORY_USER_TEMPLATE = (
    "Generate a Roblox story game JSON for this premise: {premise}\n"
    "Genre: {genre}\n"
    "Game mode hint: {hint}\n\n"
    "Return ONLY valid JSON with this exact schema:\n"
    "{{\n"
    '  "world_name": "string",\n'
    '  "setting": "string",\n'
    '  "music_mood": "string",\n'
    '  "spawn_point": {{"x": 0, "y": 5, "z": 0}},\n'
    '  "map_size": {{"x": 200, "y": 50, "z": 200}},\n'
    '  "ambient_light": "one of: bright daylight | golden sunset | blue moonlight | dim foggy | red dusk | white overcast",\n'
    '  "quests": [\n'
    '    {{"id":"q1","title":"...","objective":"...","order":1,"trigger_type":"proximity","trigger_target":"npc id","trigger_radius":10,"reward_message":"...","unlocks_quest":"q2"}},\n'
    '    {{"id":"q2","title":"...","objective":"...","order":2,"trigger_type":"collect","trigger_target":"item id","trigger_radius":5,"reward_message":"...","unlocks_quest":null}}\n'
    "  ],\n"
    '  "npcs": [\n'
    '    {{"id":"npc1","name":"...","role":"...","personality":"...","position":{{"x":-30,"y":3,"z":-30}},"quest_giver":"q1","color":"Bright red","dialogue_fallback":["line referencing the story","line 2","line 3","line 4","line 5"]}},\n'
    '    {{"id":"npc2","name":"...","role":"...","personality":"...","position":{{"x":40,"y":3,"z":10}},"quest_giver":null,"color":"Bright blue","dialogue_fallback":["...","...","...","...","..."]}},\n'
    '    {{"id":"npc3","name":"...","role":"...","personality":"...","position":{{"x":0,"y":3,"z":50}},"quest_giver":null,"color":"Bright yellow","dialogue_fallback":["...","...","...","...","..."]}}\n'
    "  ],\n"
    '  "items": [\n'
    '    {{"id":"item1","name":"...","position":{{"x":20,"y":1,"z":-40}},"quest_id":"q2","collectible":true,"color":"Neon orange"}},\n'
    '    {{"id":"item2","name":"...","position":{{"x":-50,"y":1,"z":30}},"quest_id":"q2","collectible":true,"color":"Lime green"}}\n'
    "  ],\n"
    '  "zones": [\n'
    '    {{"id":"zone1","name":"...","position":{{"x":-40,"y":0,"z":-40}},"size":{{"x":60,"y":20,"z":60}}}},\n'
    '    {{"id":"zone2","name":"...","position":{{"x":40,"y":0,"z":40}},"size":{{"x":60,"y":20,"z":60}}}}\n'
    "  ],\n"
    '  "max_players": 1,\n'
    '  "win_condition": "string shown when player wins",\n'
    '  "win_trigger_quest": "q2",\n'
    '  "audio": {{"mood":"...","duration":30,"loop":true,"volume":0.6}}\n'
    "}}\n"
    "Each NPC dialogue_fallback MUST contain exactly 5 lines that reference the story premise."
)


def strip_code_blocks(text: str) -> str:
    """Remove ```lua / ``` fences if the model wrapped its output."""
    text = re.sub(r"^\s*```(?:lua|luau)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    return text.strip()


def _extract_and_parse(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"no JSON object found: {text[:200]}")
    return json.loads(match.group())


async def _call(groq_client: AsyncGroq, messages):
    res = await groq_client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS_STORY,
        temperature=0.4,
        messages=messages,
    )
    return res.choices[0].message.content


async def generate_story(groq_client: AsyncGroq, req) -> dict:
    """Generate the game-design JSON for the requested premise."""
    template_type = getattr(req, "template", "adventure")
    validate_template(template_type)
    hint = get_template_prompt_hint(template_type)

    user_msg = STORY_USER_TEMPLATE.format(
        premise=req.prompt,
        genre=req.genre,
        hint=hint,
    )
    messages = [
        {"role": "system", "content": STORY_SYSTEM},
        {"role": "user", "content": user_msg},
    ]

    text = await _call(groq_client, messages)
    try:
        return _extract_and_parse(text)
    except (json.JSONDecodeError, ValueError):
        repair = [
            {"role": "system", "content": "You output ONLY valid JSON. No markdown, no explanation."},
            {"role": "user", "content": (
                "The following JSON is malformed (likely a missing bracket or "
                "wrong closer). Return the SAME content as valid JSON, fixing "
                "any structural errors. Output ONLY the corrected JSON.\n\n"
                f"{text}"
            )},
        ]
        fixed = await _call(groq_client, repair)
        return _extract_and_parse(fixed)
