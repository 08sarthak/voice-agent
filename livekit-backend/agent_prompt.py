import os
import logging
import json
import asyncio
import re
from datetime import datetime
from dotenv import load_dotenv
import httpx
from typing import Any, Dict, List, Optional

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
    """Simplified API call without specific_topic parameter to reduce complexity"""
    data = {
        "board": board,
        "grade": grade,
        "subject": subject,
        "chapter_number": chapter,
    }
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(API_URL_RETURN_RELEVANT_CHUNKS, params=data)
            logger.debug("RAG Response: %s", response.json())
        if response.status_code == 200:
            result = response.json()
            # Handle the actual API response format: {'status': True, 'message': '...', 'data': [{'chapter_text': '...', 'signed_url': '...'}]}
            if result.get('status') and result.get('data') and isinstance(result['data'], list) and len(result['data']) > 0:
                # Extract chapter_text from the first item in the data array
                chapter_content = result['data'][0].get('chapter_text', '')
                return {'data': chapter_content}  # Return in expected format
            else:
                logger.warning(f"Unexpected API response format: {result}")
                return None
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
    Expected payload keys based on CreateThreadRequest:
      thread_id, board, grade, subject, chapter, agent_name, room_name, thread_data, session_data
    """
    # Ensure all required string fields have valid values (not None)
    payload = {
        "thread_id":      str(metadata.get("thread_id") or metadata.get("thread") or "unknown_thread"),
        "board":          str(metadata.get("board") or "cbse"),
        "grade":          str(metadata.get("grade") or "8"),
        "subject":        str(metadata.get("subject") or "science"),
        "chapter":        str(metadata.get("chapter") or "1"),
        "agent_name":     str(metadata.get("agent_name") or "edu-tutor-agent"),
        "room_name":      str(metadata.get("room_name") or "unknown_room"),
        "thread_data":    messages_formatted,   # List[Dict[str, str]]
        "session_data":   [userdata] if userdata else [{}],  # List[Dict[str, Any]]
    }
    
    # Log the payload for debugging
    logger.debug(f"Save payload: {json.dumps(payload, indent=2, default=str)}")
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                SAVE_USER_DATA_URL,
                json=payload,
                headers={"Content-Type": "application/json"}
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

MANDATORY TOOL USAGE - VERY IMPORTANT:
- ALWAYS call `record_student_progress` after explaining any topic, concept, or answering questions
- Call it with details like: topic name, understanding level, whether concept was mastered
- This is CRITICAL for tracking student learning - never skip this step
- Examples of when to record progress:
  * After explaining photosynthesis → record_student_progress(topic="photosynthesis", understanding_level="good", concept_mastered=True)
  * After student struggles with fractions → record_student_progress(topic="fractions", understanding_level="needs_work", concept_mastered=False)
  * After practicing multiplication → record_student_progress(topic="multiplication tables", understanding_level="excellent", concept_mastered=True)

TEACHING SEQUENCE:
1. Start with what students already know (activate prior knowledge)
2. Build new concepts step-by-step on that foundation
3. Use concrete examples before abstract concepts
4. Check understanding with questions every few minutes
5. **IMMEDIATELY call record_student_progress after teaching each concept**
6. Provide practice opportunities after learning
7. Summarize key points at the end

PROGRESS TRACKING REQUIREMENTS:
- After every explanation or concept taught, you MUST call record_student_progress
- Rate student understanding as: "excellent", "good", "needs_work", or "struggling"
- Note if the student has mastered the concept or needs more practice
- Include any mistakes they made or questions they asked
- This data is essential for adapting future lessons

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
        Load the complete textbook content for this chapter into memory and make it available to the agent.
        This should only be called ONCE at the start of the session.
        """
        ud = context.session.userdata
        
        # Check if content is already loaded
        if ud.get("textbook_content") and ud.get("content_loaded_at"):
            return "Textbook content is already loaded and ready to use!"
        
        # Fetch content from API
        logger.info(f"Loading textbook content for {self.subject} Grade {self.grade} Chapter {self.chapter}")
        payload = await retrieve_textbook_content_api(
            board=self.board,
            grade=self.grade, 
            subject=self.subject,
            chapter=self.chapter
        )
        
        if not payload or "data" not in payload or not payload["data"]:
            logger.error("Failed to retrieve textbook content")
            return "I'm having trouble accessing the textbook content. I'll help with general knowledge for now."
        
        raw_text = payload["data"]
        
        # Validate that we got a string (not a list)
        if not isinstance(raw_text, str):
            logger.error(f"Expected string content, got {type(raw_text)}")
            return "The textbook content format is unexpected, but I'll work with what I can."
        
        # Store content in userdata AND make it available to the agent
        current_time = asyncio.get_event_loop().time()
        ud["textbook_content"] = raw_text
        ud["content_loaded_at"] = current_time
        ud["content_status"] = "loaded"
        
        word_count = len(raw_text.split())
        logger.info(f"Successfully loaded {word_count} words of textbook content")
        
        # CRITICAL: Return the actual content so the agent can see it in context
        # This makes the content visible to the LLM for all future responses
        content_summary = f"""
TEXTBOOK CONTENT FOR CHAPTER {self.chapter} NOW LOADED:

{raw_text}

--- END OF TEXTBOOK CONTENT ---

Perfect! I now have access to the complete official textbook content for {self.board.upper()} Grade {self.grade} {self.subject.title()}, Chapter {self.chapter}. 

I can now provide accurate explanations, examples, and answers based directly on this textbook content. All my teaching will be grounded in this official material.

What would you like to learn about from this chapter?"""
        
        return content_summary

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
        **CRITICAL TOOL - MUST BE USED AFTER EVERY TEACHING INTERACTION**
        
        Records student's learning progress for any topic, concept, or skill taught.
        This tool MUST be called immediately after:
        - Explaining any new concept or topic
        - Answering student questions about specific subjects
        - Helping student solve problems or understand examples
        - Observing student's grasp of material
        
        Args:
            topic: The specific topic/concept taught (e.g., "photosynthesis", "fractions", "paragraph structure")
            understanding_level: Student's grasp - "excellent", "good", "needs_work", "struggling" 
            concept_mastered: True if student can apply the concept independently
            notes: Additional observations about student's learning process
        
        Examples:
        - After explaining multiplication: record_student_progress("multiplication tables", "good", True)
        - Student struggles with grammar: record_student_progress("sentence structure", "needs_work", False, notes="needs more practice with subject-verb agreement")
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
    async def shutdown_hook(chat_ctx: "ChatContext", ud: dict, metadata: dict):
        """Enhanced shutdown hook with better data preservation"""
        logging.info("Session ending - preparing comprehensive data save...")

        messages_formatted = []

        logging.info(f"Processing {len(chat_ctx.items)} chat context items")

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

            # Only add non-empty messages
            if content_str.strip():
                messages_formatted.append({
                    "role": role,
                    "message": content_str.strip(),
                    "timestamp": datetime.now().isoformat()
                })

        # Save to external API - only send student_progress data
        try:
            # Extract only the student_progress data for session_data
            session_data_to_save = ud.get("student_progress", {
                "topics_covered": [],
                "strong_areas": [],
                "needs_improvement": []
            })
            
            await save_user_data(
                metadata=metadata,
                messages_formatted=messages_formatted,
                userdata=session_data_to_save  # Only send student_progress
            )
            
            topics_count = len(session_data_to_save.get('topics_covered', []))
            logging.info(f"Successfully saved session data: {len(messages_formatted)} messages, progress for {topics_count} topics")
        except Exception as e:
            logging.error(f"Failed to save session data: {str(e)}")

        logging.info("Session data save completed")

    # Parse metadata with better error handling and defaults
    try:
        metadata = json.loads(ctx.job.metadata) if ctx.job.metadata else {}
    except (json.JSONDecodeError, TypeError, AttributeError) as e:
        logging.error(f"Failed to parse job metadata: {e}")
        metadata = {}

    # Extract session parameters with defaults
    board = str(metadata.get("board", "cbse"))
    grade = str(metadata.get("grade", "8"))
    subject = str(metadata.get("subject", "science"))
    chapter = str(metadata.get("chapter", "1"))
    
    # Ensure other required fields have defaults
    if "thread_id" not in metadata:
        metadata["thread_id"] = f"thread_{int(asyncio.get_event_loop().time())}"
    if "agent_name" not in metadata:
        metadata["agent_name"] = "edu-tutor-agent"
    if "room_name" not in metadata:
        metadata["room_name"] = str(ctx.room.name) if hasattr(ctx.room, 'name') else "unknown_room"
    
    logging.info("=" * 50)
    logging.info(f"STARTING EDUCATIONAL SESSION")
    logging.info(f"Board: {board} | Grade: {grade} | Subject: {subject} | Chapter: {chapter}")
    logging.info(f"Room: {ctx.room}")
    logging.info(f"Metadata: {metadata}")
    logging.info("=" * 50)

    # Initialize session with enhanced configuration
    session = AgentSession(
        stt=openai.STT(model="gpt-4o-transcribe"),
        llm=openai.LLM(
            model="gpt-4o-mini",
            temperature=0.7,  # Slightly creative but focused
        ),
        tts=openai.TTS(
            model="gpt-4o-mini-tts",
            voice="ash",
            instructions=(
                f"Speak clearly and enthusiastically as an expert tutor for grade {grade} students. "
                "Use an encouraging, patient tone. Adjust your pace based on the complexity of the concept. "
                "Pause briefly between key points to allow processing time."
            ),
        ),
        vad=silero.VAD.load(),
        preemptive_generation=True,
    )

    # Create the enhanced agent
    agent = EducationTutorAgent(board=board, grade=grade, subject=subject, chapter=chapter)

    # Initialize simplified user data structure
    session.userdata = {
        "student_progress": {
            "topics_covered": [],
            "strong_areas": [],
            "needs_improvement": []
        },
        "textbook_content": {},
        "content_loaded_at": 0,
        "content_topics": [],
        "session_metadata": {
            "board": board,
            "grade": grade,
            "subject": subject,
            "chapter": chapter,
            "start_time": datetime.now().isoformat()
        }
    }

    # Usage tracking
    usage_collector = metrics.UsageCollector()

    @session.on("close")
    async def on_session_close(ev):
        logging.info("Session close event triggered - initiating data save")
        await shutdown_hook(session._agent.chat_ctx, session.userdata, metadata)

    @session.on("metrics_collected")
    def _on_metrics_collected(ev: MetricsCollectedEvent):
        usage_collector.collect(ev.metrics)

    async def log_usage():
        summary = usage_collector.get_summary()
        logger.info(f"Session Usage Summary: {summary}")

    # Start the session
    await session.start(
        room=ctx.room,
        agent=agent,
        room_input_options=RoomInputOptions(),
    )

    await ctx.connect()

    # Generate enhanced initial greeting with immediate content loading
    grade_num = int(grade) if grade.isdigit() else 5
    if grade_num <= 3:
        greeting_style = "friendly and simple"
        excitement_level = "Hi there! I'm so excited to learn with you today!"
    elif grade_num <= 8:
        greeting_style = "encouraging and relatable" 
        excitement_level = "Hello! I'm thrilled to be your learning partner today!"
    else:
        greeting_style = "professional but warm"
        excitement_level = "Welcome! I'm here to help you master this chapter."

    await session.generate_reply(
        instructions=(
            f"{excitement_level} "
            f"I'm your tutor for {board.upper()} Board Grade {grade} {subject.title()}, Chapter {chapter}. "
            f"I need to load our textbook content first by calling `retrieve_textbook_content` so I can provide accurate, textbook-based explanations. "
            f"This will make the complete chapter content available for our entire session. "
            f"Use a {greeting_style} tone appropriate for grade {grade} students. "
            f"After loading content, always reference it in your teaching and remember to call record_student_progress after explaining concepts!"
        )
    )

    # Add shutdown callback
    ctx.add_shutdown_callback(lambda: shutdown_hook(session._agent.chat_ctx, session.userdata, metadata))


if __name__ == "__main__":
    agents.cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, agent_name="edu-tutor-agent"))