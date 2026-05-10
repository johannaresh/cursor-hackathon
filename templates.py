"""Template registry and per-template metadata.

Each entry in TEMPLATES is a game mode the generator supports. The metadata
controls two things:

  - prompt_hint: a short string injected into generate_story() so the LLM
    tailors the output to that mode (quests for adventure, capture mechanics
    for ctf, etc.).
  - placeholders: the {{TOKEN}} names that load_template / apply_story_to_template
    are expected to substitute when filling baseline Lua templates on disk.
"""

TEMPLATES: dict = {
    "adventure": {
        "prompt_hint": "focus on quests and NPCs",
        "description": "Single-player adventure with NPCs, quests, and collectible items.",
    },
    "ctf": {
        "prompt_hint": "focus on two teams, flags, and capture zones",
        "description": "Capture-the-flag with two teams and a flag per side.",
    },
    "survival": {
        "prompt_hint": "focus on waves of enemies and resource gathering",
        "description": "Survive escalating waves while gathering resources.",
    },
}

# Tokens each template's baseline_*.lua file expects to receive. Used by
# apply_story_to_template() when filling in a Lua template from a story dict.
TEMPLATE_PLACEHOLDERS: dict = {
    "adventure": [
        "WORLD_NAME",
        "FIRST_OBJECTIVE",
        "WIN_CONDITION",
        "STORY_JSON",
    ],
    "ctf": [
        "WORLD_NAME",
        "TEAM_A_NAME",
        "TEAM_B_NAME",
        "STORY_JSON",
    ],
    "survival": [
        "WORLD_NAME",
        "WAVE_COUNT",
        "STORY_JSON",
    ],
}


def validate_template(template_type: str) -> None:
    if template_type not in TEMPLATES:
        raise ValueError(
            f"Unknown template '{template_type}'. "
            f"Available: {sorted(TEMPLATES.keys())}"
        )


def get_template_prompt_hint(template_type: str) -> str:
    validate_template(template_type)
    return TEMPLATES[template_type]["prompt_hint"]
