from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from livekit.api import (
  AccessToken,
  RoomAgentDispatch,
  RoomConfiguration,
  VideoGrants,
)
import os
import json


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

@app.post("/start-session")
async def start_session(request: Request):
    # receive JSON body from the frontend
    params = await request.json()
    grade = params.get("grade", "")
    subject = params.get("subject", "")
    chapter = params.get("chapter", "")
    room_name = params.get("roomName", f"voice_assistant_room_{os.urandom(4).hex()}")
    
    # Generate a unique participant identity
    participant_identity = f"voice_assistant_user_{os.urandom(4).hex()}"

    # Build agent dispatch metadata
    agent_metadata = json.dumps({"grade": grade, "subject": subject, "chapter": chapter})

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
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(token)

@app.get("/health")
async def health_check():
    return {"status": "healthy", "message": "Backend is running"}