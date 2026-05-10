import asyncio
import io
import json
import os
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI()

CLOD_API_KEY = os.getenv("CLOD_API_KEY", "")
GREPTILE_API_KEY = os.getenv("GREPTILE_API_KEY", "")
HUGGINGFACE_API_KEY = os.getenv("HUGGINGFACE_API_KEY", "")


class GenerateRequest(BaseModel):
    prompt: str
    genre: str = "adventure"
    npc_name: str = "Guide"


async def generate_story(client: httpx.AsyncClient, req: GenerateRequest) -> str:
    """Call CLōD (Claude) to generate NPC dialogue / story text."""
    from anthropic import AsyncAnthropic

    anthropic = AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
    message = await anthropic.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Write NPC dialogue for a Roblox {req.genre} game. "
                    f"NPC name: {req.npc_name}. Scenario: {req.prompt}. "
                    "Return 3-5 short lines the NPC would say, one per line."
                ),
            }
        ],
    )
    return message.content[0].text


async def generate_lua(client: httpx.AsyncClient, req: GenerateRequest) -> str:
    """Generate Lua script for the NPC using Claude (placeholder for Greptile)."""
    from anthropic import AsyncAnthropic

    anthropic = AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY", ""))
    message = await anthropic.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Write a Roblox Lua script for an NPC named {req.npc_name} "
                    f"in a {req.genre} game. The NPC should: {req.prompt}. "
                    "Include ProximityPrompt interaction and basic dialogue. "
                    "Return only the Lua code, no explanation."
                ),
            }
        ],
    )
    return message.content[0].text


async def generate_audio_url(client: httpx.AsyncClient, req: GenerateRequest) -> bytes:
    """Call HuggingFace TTS to generate audio for the NPC's first line."""
    if not HUGGINGFACE_API_KEY:
        # Return silent placeholder if no key
        return b""

    first_line = f"Hello traveller, I am {req.npc_name}."
    response = await client.post(
        "https://api-inference.huggingface.co/models/espnet/kan-bayashi_ljspeech_vits",
        headers={"Authorization": f"Bearer {HUGGINGFACE_API_KEY}"},
        json={"inputs": first_line},
        timeout=30.0,
    )
    if response.status_code == 200:
        return response.content
    return b""


def build_rbxl(story: str, lua_script: str, npc_name: str) -> bytes:
    """Build a minimal .rbxl XML file with an NPC part and script."""
    root = ET.Element("roblox", attrib={
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "version": "4",
    })

    # Workspace
    workspace = ET.SubElement(root, "Item", {"class": "Workspace"})
    props = ET.SubElement(workspace, "Properties")
    ET.SubElement(props, "string", {"name": "Name"}).text = "Workspace"

    # NPC Model
    model = ET.SubElement(workspace, "Item", {"class": "Model"})
    model_props = ET.SubElement(model, "Properties")
    ET.SubElement(model_props, "string", {"name": "Name"}).text = npc_name

    # NPC Part (humanoid root)
    part = ET.SubElement(model, "Item", {"class": "Part"})
    part_props = ET.SubElement(part, "Properties")
    ET.SubElement(part_props, "string", {"name": "Name"}).text = "HumanoidRootPart"
    ET.SubElement(part_props, "bool", {"name": "Anchored"}).text = "true"

    # Script inside Model
    script_item = ET.SubElement(model, "Item", {"class": "Script"})
    script_props = ET.SubElement(script_item, "Properties")
    ET.SubElement(script_props, "string", {"name": "Name"}).text = "NPCScript"
    ET.SubElement(script_props, "ProtectedString", {"name": "Source"}).text = lua_script

    # StringValue to hold story/dialogue
    sv = ET.SubElement(model, "Item", {"class": "StringValue"})
    sv_props = ET.SubElement(sv, "Properties")
    ET.SubElement(sv_props, "string", {"name": "Name"}).text = "Dialogue"
    ET.SubElement(sv_props, "string", {"name": "Value"}).text = story

    tree = ET.ElementTree(root)
    buf = io.BytesIO()
    tree.write(buf, encoding="utf-8", xml_declaration=True)
    return buf.getvalue()


def build_zip(rbxl_bytes: bytes, lua_script: str, audio_bytes: bytes, npc_name: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{npc_name}.rbxl", rbxl_bytes)
        zf.writestr(f"{npc_name}_script.lua", lua_script)
        if audio_bytes:
            zf.writestr(f"{npc_name}_voice.mp3", audio_bytes)
        zf.writestr("README.txt", (
            f"NPC: {npc_name}\n\n"
            "Files:\n"
            f"  {npc_name}.rbxl       - Import into Roblox Studio (File > Open)\n"
            f"  {npc_name}_script.lua - Standalone Lua script\n"
            f"  {npc_name}_voice.mp3  - NPC voice line (if generated)\n"
        ))
    return buf.getvalue()


@app.post("/generate")
async def generate(req: GenerateRequest):
    try:
        async with httpx.AsyncClient() as client:
            story, lua, audio = await asyncio.gather(
                generate_story(client, req),
                generate_lua(client, req),
                generate_audio_url(client, req),
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    rbxl_bytes = build_rbxl(story, lua, req.npc_name)
    zip_bytes = build_zip(rbxl_bytes, lua, audio, req.npc_name)

    filename = f"{req.npc_name.replace(' ', '_')}_npc.zip"
    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


app.mount("/", StaticFiles(directory="static", html=True), name="static")
