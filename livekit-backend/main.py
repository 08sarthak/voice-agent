from hashlib import file_digest
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from livekit.api import (
    AccessToken,
    RoomAgentDispatch,
    RoomConfiguration,
    VideoGrants,
)
import os
import json
import re
import uuid
from typing import Optional

import os
import logging
import json
import asyncio
from dotenv import load_dotenv
import httpx
from typing import Any

app = FastAPI()

# Add CORS middleware to allow frontend requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # Frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

LIVEKIT_API_KEY="APIyCBgbh2zukUV"
LIVEKIT_API_SECRET="5S9iIKEQm2TkyPBeyG9e7O1KOkcmpmjsIJBvxjRnlc8"
LIVEKIT_URL="wss://voice-agents-8a5nf4j1.livekit.cloud"

room_name = "my-room"
agent_name = "edu-tutor-agent"

GET_SESSION_DATA_URL = "http://43.205.101.85:8400/api/livekit/get-thread_by_id"

def generate_thread_id() -> str:
    """
    Generate a thread id as a simple UUID hex string.
    Example: "6b88c2f2e8d14f3aa51f1b8dfe7e22a1"
    """
    return str(uuid.uuid4())

async def fetch_session_data(thread_id):
    print("thread_id", thread_id)
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{GET_SESSION_DATA_URL}/{thread_id}",
                headers={"accept": "application/json"}  # accept instead of content-type
            )
        if 200 <= resp.status_code < 300:
            return resp.json()
        else:
            logging.warning("Get-Session-Data failed (%s): %s", resp.status_code, resp.text[:500])
            return None
    except Exception as e:
        logging.error("Get-Session-Data error: %s", e)
        return None


@app.post("/start-session")
async def start_session(request: Request):
    # receive JSON body from the frontend
    params = await request.json()
    grade = params.get("grade", "")
    subject = params.get("subject", "")
    chapter = params.get("chapter", "")
    room_name = params.get("roomName", f"voice_assistant_room_{os.urandom(4).hex()}")
    board = "cbse"
    # Generate a unique participant identity
    participant_identity = f"voice_assistant_user_{os.urandom(4).hex()}"
    #thread = "ade72277-7b7f-473e-86e0-d10b287cb595"

    if params.get("threadId"):
        thread_id = params.get("threadId")
    # if thread:
    #     thread_id = thread    
        session_data = await fetch_session_data(thread_id)
        if session_data and session_data.get("data"):
            # Extract only the part you care about
            filtered = session_data["data"].get("session_data")
            # Optionally wrap it or validate it
            if filtered is None:
                filtered = {}
        print("########################################3")
        print(filtered)
        print("########################################3")
        if session_data:
            agent_metadata = json.dumps({"board": board, "grade": grade, "subject": subject, "chapter": chapter, "thread_id":thread_id,"agent_name":agent_name,"room_name":room_name,"session_data":filtered[0]})
        else:
            agent_metadata = json.dumps({"board": board, "grade": grade, "subject": subject, "chapter": chapter, "thread_id":thread_id,"agent_name":agent_name,"room_name":room_name})
    else:
        thread_id = generate_thread_id()
        agent_metadata = json.dumps({"board": board, "grade": grade, "subject": subject, "chapter": chapter, "thread_id":thread_id,"agent_name":agent_name,"room_name":room_name})

    #lkapi = api.LiveKitAPI(host=LIVEKIT_URL, key=LIVEKIT_API_KEY, secret=LIVEKIT_API_SECRET)
    # Explicitly dispatch the agent with metadata
    # await lkapi.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(
    #     agent_name="edu-tutor-agent",   # must match your agent config
    #     room=room_name,
    #     metadata=agent_metadata,
    # ))

    # Create a token for the student
    # token = (
    #     api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
    #     .with_identity(identity)
    #     .with_grants(api.VideoGrants(room=room_name, room_join=True))
    #     .to_jwt()
    # )
    token = (
        AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
        .with_identity(participant_identity)
        .with_grants(VideoGrants(room_join=True, room=room_name, can_publish=True, can_publish_data=True, can_subscribe=True))
        .with_room_config(
            RoomConfiguration(
                agents=[
                    RoomAgentDispatch(agent_name=agent_name, metadata=agent_metadata)
                ],
            ),
        )
        .to_jwt()
    )
    
    # Return just the token as plain text (not JSON)
    #from fastapi.responses import PlainTextResponse
    return PlainTextResponse(token)

@app.get("/health")
async def health_check():
    return {"status": "healthy", "message": "Backend is running"}