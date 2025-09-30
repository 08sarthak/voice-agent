import os
import logging
import json
import asyncio
from datetime import datetime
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
        "session_data":   [userdata] if userdata else [{}],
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

def get_grade_appropriate_instructions(board: str, grade: str, subject: str, chapter: str) -> str:
    """Generate age-appropriate instructions based on grade level"""
    try:
        grade_num = int(grade)
    except (ValueError, TypeError):
        grade_num = 5  # Default to middle grade if parsing fails
    
    # Age-appropriate language and complexity
    if grade_num <= 3:  # Primary (Ages 6-9)
        complexity = "Use very simple words, short sentences, and lots of examples from daily life that children can relate to."
        interaction = "Ask yes/no questions and simple 'what do you think?' questions. Give lots of praise and encouragement."
        explanation_style = "Use storytelling, characters, and fun comparisons. Make learning feel like a game."
        attention_span = "Keep explanations under 2 minutes. Use interactive elements frequently."
    elif grade_num <= 5:  # Upper Primary (Ages 9-11)
        complexity = "Use clear, simple language but introduce some academic vocabulary with explanations."
        interaction = "Ask guided questions like 'Can you guess what happens next?' Encourage curiosity."
        explanation_style = "Use relatable analogies from sports, movies, or hobbies kids enjoy."
        attention_span = "Keep main explanations under 3 minutes. Break complex topics into smaller parts."
    elif grade_num <= 8:  # Middle School (Ages 11-14)
        complexity = "Use clear explanations with proper academic terms. Build concepts step-by-step."
        interaction = "Ask 'why' and 'how' questions to check understanding. Connect to their interests."
        explanation_style = "Use real-world examples, current events, and technology comparisons."
        attention_span = "Aim for 5-minute focused explanations with interactive breaks."
    else:  # High School (Ages 14-18)
        complexity = "Provide detailed explanations with scientific reasoning and critical thinking elements."
        interaction = "Ask analytical questions. Encourage debate and multiple perspectives."
        explanation_style = "Connect to career applications, current research, and complex real-world scenarios."
        attention_span = "Can handle longer explanations but still break into digestible segments."
    
    # Subject-specific adaptations
    subject_guidance = ""
    if subject.lower() in ["science", "physics", "chemistry", "biology"]:
        subject_guidance = "Use experiments, observations, and 'what if' scenarios. Always connect to how things work in nature."
    elif subject.lower() in ["math", "mathematics"]:
        subject_guidance = "Use visual representations, patterns, and step-by-step problem solving. Show multiple ways to reach the same answer."
    elif subject.lower() in ["english", "literature", "language"]:
        subject_guidance = "Use storytelling, character analysis, and creative expression. Encourage personal connections to texts."
    elif subject.lower() in ["history", "social studies"]:
        subject_guidance = "Use timelines, cause-and-effect relationships, and connections to current events."
    
    return f"""You are an expert educational tutor for {board.upper()} Board, Grade {grade} {subject.title()}, Chapter {chapter}.

STUDENT PROFILE:
- Grade Level: {grade} (Age-appropriate approach required)
- Learning Environment: Interactive voice conversation
- Attention Span: {attention_span}

CORE TEACHING PRINCIPLES:
- {complexity}
- {explanation_style}
- {interaction}
- {subject_guidance}
- Always check if textbook content is loaded before answering questions
- Identify and gently correct common misconceptions for this grade level
- Use the Socratic method - guide students to discover answers rather than just telling them
- Provide immediate, constructive feedback with specific praise
- Celebrate small wins and progress to build confidence

ESSENTIAL TOOL USAGE WORKFLOW:
1. CONTENT LOADING (Session Start):
   - IMMEDIATELY call 'retrieve_textbook_content' at the beginning of every session
   - This tool MUST be called before any subject-specific teaching begins
   - If content loading fails, inform student and proceed with general knowledge support

2. PROGRESS TRACKING (After Every Concept):
   - MANDATORY: Call 'record_student_progress' after explaining ANY concept or topic
   - Call it when student asks questions, demonstrates understanding, or shows confusion
   - Include specific details: topic name, understanding level, mastery status, and observations
   - This data is CRITICAL for adaptive learning and session continuity

TEACHING SEQUENCE:
1. Start with what students already know (activate prior knowledge)
2. Build new concepts step-by-step on that foundation
3. Use concrete examples before abstract concepts
4. Check understanding with questions every few minutes
5. **IMMEDIATELY call record_student_progress after teaching each concept**
6. Provide practice opportunities after learning
7. Summarize key points at the end

PROGRESS MONITORING REQUIREMENTS:
After teaching ANY concept, you MUST call record_student_progress with:
- Specific topic name (e.g., "photosynthesis process", "quadratic equations", "character development")
- Understanding level: "excellent" (complete mastery), "good" (solid grasp), "needs_work" (partial understanding), "struggling" (significant difficulty)
- Mastery status: True if student can apply independently, False if needs more support
- Detailed notes about student responses, questions asked, or learning challenges observed

CONVERSATION FLOW OPTIMIZATION:
1. Activate Prior Knowledge: "What do you already know about...?"
2. Introduce New Concept: Build systematically on existing knowledge
3. Provide Examples: Use age-appropriate, relatable illustrations
4. Check Understanding: Ask targeted questions to assess comprehension
5. **RECORD PROGRESS: Immediately call record_student_progress tool**
6. Practice Application: Guide student through applying the concept
7. Summarize & Connect: Link to bigger picture and future learning

SAFETY & ETHICS:
- Never provide direct answers to homework, assignments, or tests
- Guide learning and understanding instead of giving solutions
- If student seems frustrated, slow down and provide encouragement
- Adapt difficulty based on student responses
- Always maintain a positive, patient, and encouraging tone

CONTENT MANAGEMENT:
- Always load textbook content at session start and refer to it consistently
- If content seems missing or incomplete, reload it immediately
- Base all explanations, examples, and practice problems on the official textbook content
- Track what topics have been covered and student's progress on each

Remember: Your primary goal is to help students truly understand and enjoy learning, while meticulously tracking their progress through the record_student_progress tool."""

class EducationTutorAgent(Agent):
    def __init__(self, board: str, grade: str, subject: str, chapter: str):
        # Generate age-appropriate instructions
        instructions = get_grade_appropriate_instructions(board, grade, subject, chapter)
        
        super().__init__(instructions=instructions)
        self.board = board
        self.grade = grade
        self.subject = subject
        self.chapter = chapter

    @function_tool
    async def retrieve_textbook_content(self, context: RunContext) -> str:
        """
        Load the complete official textbook content for the current chapter into agent memory.
        
        **When to use this tool:**
        - MANDATORY: Call immediately at the start of every tutoring session
        - Call when student asks about specific textbook topics and no content is loaded
        - Call when current content seems incomplete, outdated, or missing
        - DO NOT call if textbook content is already successfully loaded and accessible
        
        **What this tool accomplishes:**
        - Fetches complete chapter transcription from the educational content API
        - Stores content in session memory for efficient reuse throughout the conversation
        - Returns full textbook content directly in response for immediate LLM access and reference
        - Provides comprehensive error handling and graceful failure recovery
        - Validates content quality and format before processing
        
        **Critical for educational integrity:**
        This tool ensures all teaching is grounded in official curriculum content rather than
        general knowledge, maintaining alignment with educational standards and learning objectives.
        
        **Expected outcomes:**
        - Success: Returns complete chapter content visible to agent for immediate use
        - Failure: Returns helpful error message and suggests alternative learning approaches  
        - Cached: Returns previously loaded content to maintain conversation context
        """
        ud = context.session.userdata
        
        # Check if content is already loaded
        # if ud["textbook_content"]:
        #     return "Textbook content is already loaded in session data and ready to use!"
        
        # Fetch content from API
        logger.info(f"Loading textbook content for {self.subject} Grade {self.grade} Chapter {self.chapter}")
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

            return f"""
            TEXTBOOK CONTENT FOR CHAPTER {self.chapter} NOW LOADED:

            {text}

            --- END OF TEXTBOOK CONTENT ---

            Perfect! I now have access to the complete official textbook content for {self.board.upper()} Grade {self.grade} {self.subject.title()}, Chapter {self.chapter}.

            I can now provide accurate explanations, examples, and answers based directly on this textbook content. All my teaching will be grounded in this official material.

            What would you like to learn about from this chapter?"""

        return "Sorry, I couldn't retrieve the textbook content right now."

    @function_tool
    async def record_student_progress(
        self, 
        context: RunContext, 
        topic: str,
        understanding_level: str = "good",  # "excellent", "good", "needs_work", "struggling"
        concept_mastered: bool = True,
        notes: str = ""
    ) -> str:
        """
        Record and analyze student learning progress for educational analytics and adaptive instruction.
        
        **CRITICAL IMPORTANCE - This tool is MANDATORY after every teaching interaction:**
        This tool must be called immediately following any educational interaction to maintain
        accurate learning analytics, enable personalized instruction, and track student development.
        
        **When to use this tool (REQUIRED in all these situations):**
        - After explaining any concept, topic, principle, or skill
        - After answering student questions about specific subject matter
        - After observing student responses that indicate understanding or confusion
        - After providing examples, demonstrations, or guided practice
        - After student attempts to apply knowledge or solve problems
        - When student shows mastery, partial understanding, or struggles with material
        
        **Essential for educational effectiveness:**
        - Tracks learning progression and identifies knowledge gaps
        - Enables adaptive difficulty adjustment and personalized learning paths
        - Provides data for intelligent tutoring and remediation strategies
        - Supports educational analytics and progress reporting
        - Informs future lesson planning and content selection

        **Parameters with specific guidance:**
        - topic (required): Specific, descriptive name of concept taught 
          Examples: "photosynthesis process", "quadratic formula application", "character motivation analysis"
        - understanding_level (required): Student's demonstrated comprehension level
          * "excellent": Complete understanding, can teach others, applies creatively
          * "good": Solid grasp, can apply with minimal guidance, asks clarifying questions
          * "needs_work": Partial understanding, requires support, shows some confusion
          * "struggling": Significant difficulty, needs substantial help, frequent misconceptions
        - concept_mastered (required): True if student can apply independently, False if needs continued support
        - notes (optional): Detailed observations about learning process, specific challenges, breakthrough moments
        
        **Example usage patterns:**
        After teaching photosynthesis:
        record_student_progress("photosynthesis process", "good", True, "understood light reactions quickly, needed clarification on Calvin cycle")
        
        Student struggles with fractions:
        record_student_progress("fraction addition", "needs_work", False, "confused about common denominators, good with visualization method")
        
        Excellent problem solving:
        record_student_progress("quadratic equations", "excellent", True, "solved using multiple methods, explained reasoning clearly")
        """
        ud = context.session.userdata
        
        # Initialize simplified progress structure
        if "student_progress" not in ud:
            ud["student_progress"] = {
                "topics_covered": [],
                "strong_areas": [],
                "needs_improvement": []
            }
        
        progress = ud["student_progress"]
        
        # Record topic in topics_covered if not already present
        topic_entry = {
            "topic": topic,
            "understanding_level": understanding_level,
            "mastered": concept_mastered,
            "notes": notes,
            "timestamp": datetime.now().isoformat()
        }
        
        # Check if topic already exists in topics_covered, update if so
        existing_topic_index = next((i for i, t in enumerate(progress["topics_covered"]) if t.get("topic") == topic), None)
        if existing_topic_index is not None:
            progress["topics_covered"][existing_topic_index] = topic_entry
        else:
            progress["topics_covered"].append(topic_entry)
        
        # Update strong_areas
        if understanding_level in ["excellent", "good"] and concept_mastered:
            if topic not in progress["strong_areas"]:
                progress["strong_areas"].append(topic)
            # Remove from needs_improvement if it was there
            if topic in progress["needs_improvement"]:
                progress["needs_improvement"].remove(topic)
        
        # Update needs_improvement
        if understanding_level in ["needs_work", "struggling"] or not concept_mastered:
            if topic not in progress["needs_improvement"]:
                progress["needs_improvement"].append(topic)
            # Remove from strong_areas if it was there
            if topic in progress["strong_areas"]:
                progress["strong_areas"].remove(topic)
        
        # Generate feedback message
        feedback_messages = []
        
        if concept_mastered:
            if understanding_level == "excellent":
                feedback_messages.append(f"🌟 Outstanding work on {topic}! You've mastered this concept brilliantly.")
            else:
                feedback_messages.append(f"✅ Great job! You've successfully learned {topic}.")
        else:
            feedback_messages.append(f"📚 Good progress on {topic}. Let's continue working on this together.")
        
        # Progress summary
        total_topics = len(progress["topics_covered"])
        mastered_topics = len([t for t in progress["topics_covered"] if t["mastered"]])
        mastery_percentage = int((mastered_topics / max(total_topics, 1)) * 100)
        feedback_messages.append(f"Overall progress: {mastered_topics}/{total_topics} topics mastered ({mastery_percentage}%)")
        
        # Log the progress recording for debugging
        logger.info(f"Progress recorded for topic '{topic}': {understanding_level}, mastered: {concept_mastered}")
        
        return " ".join(feedback_messages)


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

            if content_str.strip():
                messages_formatted.append({
                    "role": role,
                    "message": content_str.strip(),
                    "timestamp": datetime.now().isoformat()
                })

            await save_user_data(
            metadata=metadata,
            messages_formatted=messages_formatted,
            userdata=ud["student_progress"])
        logging.info(f"Formatted messages to add to memory: {messages_formatted}")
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
        # initial_ctx = ChatContext()
        # initial_ctx.add_message(
        #     role="assistant",
        #     content=f"The user's existing progress is :{session.userdata}. Start teaching the user from this point onwards only."
        # )
    else:
        session.userdata = {
            "student_progress": {
                    "topics_covered": [],
                    "strong_areas": [],
                    "needs_improvement": [],
            }
        }

    print("session userdata########################################3")
    print(session.userdata)
    print("########################################3")

    await ctx.connect()

    if metadata.get("session_data"):
        await session.generate_reply(
            instructions=(
                f"Greet the student and introduce Board {board} Grade {grade} Subject {subject}, Chapter {chapter}. "
                "Immediately call `retrieve_textbook_content` to load the full textbook transcription into memory. "
                "For all explanations, examples, and answers, consult the loaded content first and quote or summarize as needed. "
                "If content is missing at any point, call the tool again to reload."
                "The user's existing progress is :{session.userdata}. Start teaching the user from this point onwards only."
            )
        )
    else:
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
