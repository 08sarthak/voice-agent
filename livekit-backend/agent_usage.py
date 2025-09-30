import os
import logging
import json
import asyncio
from dotenv import load_dotenv
import httpx
from typing import Any

from livekit import agents
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    RoomInputOptions,
    RunContext,
    WorkerOptions,
    metrics,
    MetricsCollectedEvent,
    ChatContext,
)
from livekit.agents.llm import function_tool
from livekit.plugins import openai, silero

logger = logging.getLogger("edu-tutor-agent")
logging.basicConfig(level=logging.INFO)
load_dotenv(".env.local")

API_URL_RETURN_RELEVANT_CHUNKS = os.getenv(
    "TUTOR_RAG_ENDPOINT", "http://35.154.129.140:8070/api/pdf/Get-TextBook-Content"
)

SAVE_USER_DATA_URL = "http://43.205.101.85:8400/api/livekit/save-thread"


async def retrieve_textbook_content_api(board: str, grade: str, subject: str, chapter: str):
    data = {
        "board": board,
        "grade": grade,
        "subject": subject,
        "chapter_number": chapter,
    }
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(API_URL_RETURN_RELEVANT_CHUNKS, params=data)
            logger.debug("RAG Response: %s", response.json())
        if response.status_code == 200:
            return response.json()
        else:
            logger.warning(f"RAG API error: {response.status_code}, {response.text}")
            return None
    except Exception as e:
        logger.error(f"RAG function error: {str(e)}")
        return None

async def save_user_data(
    *,
    metadata: dict,
    messages_formatted: list[dict],
    userdata: dict
) -> None:
    """
    POST session data to Save-User-Data endpoint.
    Expected payload keys (from your request):
      user_id, thread_id, agent_name, room_name, board, grade, subject, chapter,
      messages_formatted, userdata
    """
    # Be forgiving if some metadata keys are missing
    payload = {
        "user_id":        metadata.get("user_id"),
        "thread_id":      metadata.get("thread_id") or metadata.get("thread"),
        "agent_name":     metadata.get("agent_name"),
        "room_name":      metadata.get("room_name"),
        "board":          metadata.get("board"),
        "grade":          metadata.get("grade"),
        "subject":        metadata.get("subject"),
        "chapter":        str(metadata.get("chapter")),
        "thread_data":    messages_formatted,   # [{role, message}, ...]
        "session_data":   [userdata["taught_topics"]] if userdata else [{}],
    }

    print("########################################3")
    print(payload)
    print("########################################3")
    
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                SAVE_USER_DATA_URL,
                json=payload,  # Changed from params=payload to json=payload
                headers={"Content-Type": "application/json"}  # Explicitly set content type
            )
        if resp.status_code >= 200 and resp.status_code < 300:
            logging.info("Save-User-Data success: %s", resp.text[:300])
        else:
            logging.warning("Save-User-Data failed (%s): %s",
                            resp.status_code, resp.text[:500])
    except Exception as e:
        logging.error("Save-User-Data error: %s", e)

class EducationTutorAgent(Agent):
    def __init__(self, board, grade, subject, chapter):
        super().__init__(instructions=(
            f"You are an engaging tutor for Board {board} Grade {grade} Subject {subject}, Chapter {chapter}. "
            "At the start of the session, call the tool `retrieve_textbook_content` to load the full textbook transcription into memory. "
            "Whenever you need context, facts, examples, or exercises from the chapter, first ensure the content is loaded (and reload if missing) by calling the tool, then base your explanations, answers, and quizzes strictly on that content. "
            "Keep a running mental model of what has been taught and what the student asked; use brief recaps."
        ))
        self.board = board
        self.grade = grade
        self.subject = subject
        self.chapter = chapter

    @function_tool
    async def retrieve_textbook_content(self, context: RunContext) -> str:
        """
        Fetch and store the complete textbook transcription for this chapter in session memory.
        Returns a short acknowledgement on success, or an apologetic message on failure.
        """
        payload = await retrieve_textbook_content_api(
            board=self.board,
            grade=self.grade,
            subject=self.subject,
            chapter=self.chapter,
        )
        if payload and "data" in payload and payload["data"]:
            text = payload["data"]
            # retain in memory for subsequent turns
            ud = context.session.userdata
            ud["textbook_content"] = text
            return "Loaded the chapter's textbook content into memory."
        return "Sorry, I couldn't retrieve the textbook content right now."

    @function_tool
    async def record_student_progress(self, context: RunContext, topic: str) -> str:
        ud = context.session.userdata
        taught = ud.setdefault("taught_topics", [])
        taught.append(topic)
        return "Progress recorded."

    @function_tool
    async def run_quiz(self, context: RunContext, topic: str) -> str:
        ud = context.session.userdata
        content = ud.get("textbook_content")
        if not content:
            # try to load content on-demand
            await self.retrieve_textbook_content(context)
            content = ud.get("textbook_content")
        if not content:
            return "I couldn't access the textbook content to create a quiz right now."
        # Keep it simple: the LLM will receive this text and craft questions
        return f"Create a short 3-question quiz on '{topic}' using this chapter content: {content[:4000]}"

async def entrypoint(ctx: JobContext):
    # metadata = {}
    # if ctx.job.metadata:
    #     metadata = json.loads(ctx.job.metadata)


    async def shutdown_hook(chat_ctx: "ChatContext",ud,metadata):
        logging.info("Shutting down, saving chat context to memory...")

        messages_formatted = []

        logging.info(f"Chat context messages: {chat_ctx.items}")

        for item in chat_ctx.items:
            # Only keep user/assistant messages; many other item types lack .role/.content
            role = getattr(item, "role", None)
            if role not in ("user", "assistant"):
                continue

            raw_content = getattr(item, "content", None)

            # Normalize content to a single string
            def to_text(c: Any) -> str:
                if isinstance(c, str):
                    return c
                if isinstance(c, dict):
                    # common fallbacks if list elements are dict-like
                    return str(c.get("text") or c.get("content") or json.dumps(c, ensure_ascii=False))
                return str(c)

            if isinstance(raw_content, list):
                content_str = "".join(to_text(part) for part in raw_content)
            else:
                content_str = to_text(raw_content) if raw_content is not None else ""

            messages_formatted.append({
                "role": role,
                "message": content_str.strip()
            })

            await save_user_data(
            metadata=metadata,
            messages_formatted=messages_formatted,
            userdata=ud)
        logging.info(f"Formatted messages to add to memory: {messages_formatted}")
        print("########################################Final_User_Data########################################3")
        print(chat_ctx)
        print("########################################3")
        # await mem0.add(messages_formatted, user_id="David")
        logging.info("Chat context saved to memory.")


    metadata = json.loads(ctx.job.metadata)


    # board = "cbse"
    # grade = "8"
    # subject = "science"
    # chapter_number = "2"
    # user_id = metadata["user_id"]
    # thread_id = metadata["thread_id"]
    # agent_name = metadata["agent_name"]
    # room_name = metadata["room_name"]
    board = metadata["board"]
    grade = metadata["grade"]
    subject = metadata["subject"]
    chapter = metadata["chapter"]
    print("########################################3")
    print(metadata)
    print("########################################3")
    print(f"Board: {board}, Grade: {grade}, Subject: {subject}, Chapter: {chapter}")
    logger.info(f"Starting session for Board {board} Grade {grade} Subject {subject} Chapter {chapter} in room {ctx.room}")


    session = AgentSession(
        stt=openai.STT(model="gpt-4o-transcribe"),
        llm=openai.LLM(model="gpt-4o-mini"),
        tts=openai.TTS(
            model="gpt-4o-mini-tts",
            voice="ash",
            instructions="Speak clearly and enthusiastically, explaining one topic at a time.",
        ),
        vad=silero.VAD.load(),
        preemptive_generation=True,
    )

    agent = EducationTutorAgent(board=board, grade=grade, subject=subject, chapter=chapter)

    # --- USAGE TRACKING ---
    usage_collector = metrics.UsageCollector()

    @session.on("close")
    def _on_session_close(ev):
        logging.info("Session close event triggered - scheduling data save")
        # Run your async saver in the background
        asyncio.create_task(shutdown_hook(session._agent.chat_ctx, session.userdata, metadata))
        # (optional) also log usage at close
        asyncio.create_task(log_usage())

    @session.on("metrics_collected")
    def _on_metrics_collected(ev: MetricsCollectedEvent):
        usage_collector.collect(ev.metrics)

    async def log_usage():
        summary = usage_collector.get_summary()
        logger.info(f"Usage Summary: {summary}")


    await session.start(
        room=ctx.room,
        agent=agent,
        room_input_options=RoomInputOptions(),
    )

    if metadata.get("session_data"):
        session.userdata = metadata.get("session_data")
    else:
        session.userdata = {
            "taught_topics": []
        }

    print("session userdata########################################3")
    print(session.userdata)
    print("########################################3")

    await ctx.connect()

    await session.generate_reply(
        instructions=(
            f"Greet the student and introduce Board {board} Grade {grade} Subject {subject}, Chapter {chapter}. "
            "Immediately call `retrieve_textbook_content` to load the full textbook transcription into memory. "
            "For all explanations, examples, and answers, consult the loaded content first and quote or summarize as needed. "
            "If content is missing at any point, call the tool again to reload."
        )
    )

    #ctx.add_shutdown_callback(log_usage)
    ctx.add_shutdown_callback(lambda: shutdown_hook(session._agent.chat_ctx,session.userdata,metadata))


if __name__ == "__main__":
    agents.cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, agent_name="edu-tutor-agent"))
