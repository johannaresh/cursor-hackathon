import asyncio
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from groq import AsyncGroq
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from audio import get_audio_id
from builder import (
    build_rbxl,
    build_zip,
    generate_local_script,
    generate_server_script,
)
from config import MODEL
from jobs import create_job, get_job, update_job
from story import generate_story

load_dotenv()

app = FastAPI()

groq_client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY", ""))


class GenerateRequest(BaseModel):
    prompt: str
    genre: str = "adventure"
    npc_name: str = "Guide"
    template: str = "adventure"


@app.post("/generate")
async def generate(req: GenerateRequest):
    job_id = create_job()

    async def run():
        try:
            async with httpx.AsyncClient() as client:
                # Stage 1 — story
                story = await generate_story(groq_client, req)
                update_job(job_id, story=True)

                # Stage 2 — server lua + client lua + audio in parallel
                server_script, local_script, audio_id = await asyncio.gather(
                    generate_server_script(groq_client, story),
                    generate_local_script(groq_client, story),
                    get_audio_id(client, story.get("audio", {}).get("mood", "")),
                )
                update_job(job_id, lua=True, audio=True)

                # Stage 3 — build artifacts
                rbxl_bytes = build_rbxl(story, server_script, local_script, audio_id)
                zip_bytes = build_zip(rbxl_bytes, server_script, local_script, req.npc_name)

                Path("output").mkdir(exist_ok=True)
                Path(f"output/{job_id}.zip").write_bytes(zip_bytes)
                update_job(job_id, done=True, download_url=f"/download/{job_id}")
        except Exception as e:
            update_job(job_id, error=str(e))

    asyncio.create_task(run())
    return {"job_id": job_id}


@app.get("/status/{job_id}")
async def status(job_id: str):
    return get_job(job_id)


@app.get("/download/{job_id}")
async def download(job_id: str):
    path = f"output/{job_id}.zip"
    if not Path(path).exists():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename="my_roblox_game.zip")


@app.post("/npc-dialogue")
async def npc_dialogue(body: dict):
    res = await groq_client.chat.completions.create(
        model=MODEL,
        max_tokens=150,
        messages=[{
            "role": "user",
            "content": (
                f"You are {body['npc_name']}, a {body['npc_role']} with personality: {body['npc_personality']}. "
                f"Game context: {body['game_context']}. "
                f"Player said: {body['player_message']}. "
                "Reply in character in 1-2 sentences max."
            ),
        }],
    )
    return {"line": res.choices[0].message.content}


@app.get("/health")
async def health():
    return {"status": "ok"}


app.mount("/", StaticFiles(directory="static", html=True), name="static")
