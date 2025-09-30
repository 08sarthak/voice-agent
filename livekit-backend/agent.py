# # # import os
# # # import re
# # # import json
# # # import logging
# # # import asyncio
# # # from datetime import datetime, timezone
# # # from typing import Optional, Dict, List

# # # from dotenv import load_dotenv

# # # from livekit import agents
# # # from livekit.agents import (
# # #     Agent,
# # #     AgentSession,
# # #     JobContext,
# # #     RoomInputOptions,
# # #     RunContext,
# # #     WorkerOptions,
# # # )
# # # from livekit.agents.llm import function_tool
# # # from livekit.plugins import openai, silero  # , noise_cancellation
# # # # from livekit.plugins.turn_detector.multilingual import MultilingualModel  # optional (prewarm recommended)

# # # # -------------------- logging & env --------------------
# # # logger = logging.getLogger("agent")
# # # logging.basicConfig(level=logging.INFO)

# # # load_dotenv(".env.local")

# # # DATABASE_URL = os.getenv("DATABASE_URL", "mongodb://localhost:27017/voice-agent")
# # # DEFAULT_DB = os.getenv("MONGO_INITDB_DATABASE", None)

# # # print("=== Environment Variables Debug ===")
# # # print(f"OPENAI_API_KEY: {os.getenv('OPENAI_API_KEY')}")
# # # print(f"LIVEKIT_API_KEY: {os.getenv('LIVEKIT_API_KEY')}")
# # # print(f"LIVEKIT_API_SECRET: {os.getenv('LIVEKIT_API_SECRET')}")
# # # print(f"DATABASE_URL: {DATABASE_URL}")
# # # print(f"MONGO_INITDB_DATABASE: {DEFAULT_DB or '(infer from URL)'}")
# # # print("===================================")

# # # # -------------------- Mongo (async, via Motor) --------------------
# # # try:
# # #     from motor.motor_asyncio import AsyncIOMotorClient
# # #     _MOTOR_AVAILABLE = True
# # # except Exception:
# # #     AsyncIOMotorClient = None  # type: ignore
# # #     _MOTOR_AVAILABLE = False

# # # def _infer_db_name(url: str) -> str:
# # #     if DEFAULT_DB:
# # #         return DEFAULT_DB
# # #     m = re.search(r"/([^/?#]+)(?:\?|$)", url)
# # #     return m.group(1) if m else "voice-agent"

# # # DB_NAME = _infer_db_name(DATABASE_URL)

# # # async def _get_db():
# # #     if not _MOTOR_AVAILABLE:
# # #         raise RuntimeError("motor is not installed. Run: uv pip install motor")
# # #     client = AsyncIOMotorClient(DATABASE_URL)
# # #     return client[DB_NAME]

# # # async def save_report_to_db(report: Dict) -> bool:
# # #     db = await _get_db()
# # #     coll = db["survey_reports"]
# # #     to_insert = {
# # #         **report,
# # #         "_saved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
# # #     }
# # #     await coll.insert_one(to_insert)
# # #     return True

# # # # -------------------- Canonical question IDs (for qid values) ----------------
# # # # The LLM must use these qids when calling record_answer(qid, answer)
# # # QIDS: List[str] = [
# # #     "name",
# # #     "contact_channel",
# # #     "contact_email",
# # #     "contact_phone",
# # #     "consent",
# # #     "satisfaction",
# # #     "nps",
# # #     "positives",
# # #     "pain_points",
# # #     "features",
# # #     "recommend_reason",
# # #     "followup_ok",
# # # ]

# # # # -------------------- Assistant with tool-calling (record/finalize only) -----
# # # class SurveyAssistant(Agent):
# # #     """
# # #     Hybrid survey flow:
# # #       • LLM manages the conversation (wording/order/clarifications).
# # #       • After each user reply, it MUST call record_answer(qid, answer) with a qid from QIDS.
# # #       • At the end (or on 'stop'), it calls finalize_report().
# # #     Runtime state in session.userdata:
# # #       { "answers": [{id, text, ts}], "start": iso, "survey_complete": bool, "report_json": Dict }
# # #     """

# # #     def __init__(self) -> None:
# # #         super().__init__(instructions=(
# # #             "You are a professional voice-based Customer Survey Assistant.\n"
# # #             "GOAL: Conduct a short, friendly survey and produce ONE final JSON report, "
# # #             "but DO NOT display or speak the JSON. Only say a short thank-you at the end.\n\n"
# # #             "SURVEY CONTENT (canonical qids you must use in tools):\n"
# # #             f"{', '.join(QIDS)}\n\n"
# # #             "INTERVIEW RULES:\n"
# # #             "• Ask ONE question at a time. Be brief, friendly, and neutral.\n"
# # #             "• After the user answers, you MUST call the tool `record_answer(qid, answer)` where qid is one of the canonical IDs above.\n"
# # #             "• Validate numeric ranges: satisfaction is 1–5; NPS is 0–10. If invalid, politely reprompt and then call `record_answer` with the corrected value.\n"
# # #             "• Continue until you have attempted to cover each canonical qid (skip any the user refuses to answer).\n"
# # #             "• If the user says stop/end, or when you are finished, call `finalize_report()`.\n"
# # #             "• After `finalize_report()` returns, SPEAK a short thank-you line ONLY. Never reveal JSON or field values.\n"
# # #             "• Keep total time under ~3 minutes. If user goes off-topic, gently steer back.\n"
# # #             "• For unknown fields, leave them null (handled by tools). Do not fabricate answers.\n"
# # #         ))

# # #     @function_tool
# # #     async def record_answer(self, context: RunContext, qid: str, answer: str) -> str:
# # #         """
# # #         Persist one answer. qid must be one of the canonical IDs; answer is user's response text.
# # #         """
# # #         if qid not in QIDS:
# # #             # Soft guard: accept but log
# # #             logger.warning("record_answer received unknown qid: %s", qid)
# # #         ud = context.session.userdata
# # #         ans = ud.setdefault("answers", [])
# # #         ans.append({
# # #             "id": qid,
# # #             "text": answer,
# # #             "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")
# # #         })
# # #         if "start" not in ud:
# # #             ud["start"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
# # #         return "ok"

# # #     @function_tool
# # #     async def finalize_report(self, context: RunContext) -> Dict:
# # #         """
# # #         Build final JSON per schema, save to Mongo, store in userdata, flag completion, return minimal ack.
# # #         JSON is not spoken or displayed to the user.
# # #         """
# # #         ud = context.session.userdata
# # #         answers: List[Dict] = ud.get("answers", [])
# # #         start_iso = ud.get("start")
# # #         duration_sec = 0
# # #         try:
# # #             if start_iso:
# # #                 start_dt = datetime.fromisoformat(start_iso)
# # #                 if start_dt.tzinfo is None:
# # #                     start_dt = start_dt.replace(tzinfo=timezone.utc)
# # #                 duration_sec = max(0, int((datetime.now(timezone.utc) - start_dt).total_seconds()))
# # #         except Exception:
# # #             pass

# # #         def a(qid: str) -> Optional[str]:
# # #             for it in answers:
# # #                 if it.get("id") == qid:
# # #                     return it.get("text")
# # #             return None

# # #         def parse_bool(text: Optional[str]) -> Optional[bool]:
# # #             if not text:
# # #                 return None
# # #             t = text.strip().lower()
# # #             if t in {"yes", "y", "true", "ok", "sure", "haan"}:
# # #                 return True
# # #             if t in {"no", "n", "false", "nah", "na"}:
# # #                 return False
# # #             return None

# # #         def parse_int_in_range(text: Optional[str], lo: int, hi: int) -> Optional[int]:
# # #             if not text:
# # #                 return None
# # #             m = re.search(r"-?\d+", text)
# # #             if not m:
# # #                 return None
# # #             val = int(m.group(0))
# # #             return val if lo <= val <= hi else None

# # #         def to_list(text: Optional[str]) -> List[str]:
# # #             if not text:
# # #                 return []
# # #             if ";" in text:
# # #                 return [p.strip() for p in text.split(";") if p.strip()]
# # #             return [text.strip()] if text.strip() else []

# # #         # Map answers
# # #         name = a("name")
# # #         preferred = a("contact_channel")
# # #         email = a("contact_email")
# # #         phone = a("contact_phone")
# # #         consent = parse_bool(a("consent"))
# # #         overall = parse_int_in_range(a("satisfaction"), 1, 5)
# # #         nps = parse_int_in_range(a("nps"), 0, 10)
# # #         positives_raw = a("positives")
# # #         pains_raw = a("pain_points")
# # #         feats_raw = a("features")
# # #         recommend_reason = a("recommend_reason")
# # #         followup_ok = parse_bool(a("followup_ok"))

# # #         report: Dict = {
# # #             "respondent": {
# # #                 "name": name or None,
# # #                 "contact": {"email": email or None, "phone": phone or None},
# # #                 "consent_to_use_feedback": bool(consent) if consent is not None else None,
# # #             },
# # #             "survey": {
# # #                 "overall_satisfaction_1_5": overall,
# # #                 "nps_0_10": nps,
# # #                 "top_positives": to_list(positives_raw),
# # #                 "top_pain_points": to_list(pains_raw),
# # #                 "feature_requests": to_list(feats_raw),
# # #                 "would_recommend_reason": recommend_reason or None,
# # #                 "churn_risk_reason": None,
# # #             },
# # #             "verbatim_highlights": (
# # #                 [{"quote": positives_raw[:200], "topic": "positives"}] if positives_raw else []
# # #             ),
# # #             "follow_up": {
# # #                 "ok_to_contact": bool(followup_ok) if followup_ok is not None else None,
# # #                 "preferred_channel": (preferred or "").lower() or None,
# # #                 "best_time": a("followup_ok") if followup_ok else None,
# # #             },
# # #             "metadata": {
# # #                 "language": "auto",
# # #                 "duration_seconds_estimate": duration_sec,
# # #                 "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
# # #             },
# # #         }

# # #         # Save to DB and stash into userdata (server-side retrieval)
# # #         try:
# # #             saved = await save_report_to_db(report)
# # #             report["_db_saved"] = bool(saved)
# # #         except Exception as e:
# # #             report["_db_saved"] = False
# # #             report["_db_error"] = str(e)

# # #         ud["report_json"] = report
# # #         ud["survey_complete"] = True

# # #         # Return only a minimal, non-JSON ack so the LLM has nothing JSON-like to speak
# # #         return {"status": "ok"}

# # # # -------------------- Entrypoint --------------------
# # # async def entrypoint(ctx: JobContext):
# # #     # Build the voice pipeline
# # #     session = AgentSession(
# # #         stt=openai.STT(model="gpt-4o-transcribe"),
# # #         llm=openai.LLM(model="gpt-4o-mini"),
# # #         tts=openai.TTS(
# # #             model="gpt-4o-mini-tts",
# # #             voice="ash",
# # #             instructions="Speak clearly and briefly, one question at a time. Pause after each question."
# # #         ),
# # #         vad=silero.VAD.load(),
# # #         # turn_detection=MultilingualModel(),  # optional (prewarm recommended)
# # #         preemptive_generation=True,
# # #     )

# # #     # Start session (v1.2.x signature)
# # #     await session.start(
# # #         room=ctx.room,
# # #         agent=SurveyAssistant(),
# # #         room_input_options=RoomInputOptions(
# # #             # noise_cancellation=noise_cancellation.BVC(),  # enable on LiveKit Cloud if desired
# # #         ),
# # #     )

# # #     # Seed userdata *after* start(), compatible with your codebase
# # #     try:
# # #         session.userdata = {
# # #             "answers": [],
# # #             "survey_complete": False,
# # #             "report_json": None,
# # #         }  # type: ignore[assignment]
# # #     except Exception as e:
# # #         logger.warning("Failed to seed userdata: %s", e)

# # #     # Kick off: greet briefly; ask the first question yourself; after each answer call record_answer;
# # #     # at the end call finalize_report and say only a short thank-you (no JSON).
# # #     await session.generate_reply(
# # #         instructions=(
# # #             "Greet the user very briefly and begin the survey. Ask one question at a time. "
# # #             "After the user answers each question, immediately call `record_answer(qid, answer)` "
# # #             "using the canonical qids provided. Validate ranges (1–5 for satisfaction, 0–10 for NPS); "
# # #             "reprompt if invalid and then record the corrected value. "
# # #             "When you are finished or if the user says stop/end, call `finalize_report`, and then speak "
# # #             "only a brief thank-you line. Do NOT reveal or include any JSON in your reply."
# # #         )
# # #     )

# # #     # --- Graceful termination watcher ---
# # #     async def _completion_watcher():
# # #         try:
# # #             while True:
# # #                 await asyncio.sleep(0.5)
# # #                 try:
# # #                     ud = session.userdata
# # #                 except Exception:
# # #                     continue
# # #                 if isinstance(ud, dict) and ud.get("survey_complete") is True:
# # #                     # Optional: log JSON server-side (not spoken)
# # #                     try:
# # #                         if ud.get("report_json"):
# # #                             logger.info("Final Survey Report (server-side):\n%s",
# # #                                         json.dumps(ud["report_json"], indent=2))
# # #                     except Exception as e:
# # #                         logger.warning("Could not log final JSON: %s", e)
# # #                     # small grace to finish thank-you speech
# # #                     await asyncio.sleep(2.0)
# # #                     try:
# # #                         ctx.shutdown(reason="Survey completed")
# # #                     except Exception as e:
# # #                         logger.warning("Shutdown error: %s", e)
# # #                     break
# # #         except asyncio.CancelledError:
# # #             pass

# # #     asyncio.create_task(_completion_watcher())

# # # # -------------------- Run app --------------------
# # # if __name__ == "__main__":
# # #     agents.cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))

# # import os
# # import re
# # import json
# # import logging
# # import asyncio
# # from datetime import datetime, timezone
# # from typing import Optional, Dict, List

# # from dotenv import load_dotenv

# # from livekit import agents
# # from livekit.agents import (
# #     Agent,
# #     AgentSession,
# #     JobContext,
# #     RoomInputOptions,
# #     RunContext,
# #     WorkerOptions,
# # )
# # from livekit.agents.llm import function_tool
# # from livekit.plugins import openai, silero

# # # -------------------- logging & env --------------------
# # logger = logging.getLogger("agent")
# # logging.basicConfig(level=logging.INFO)

# # load_dotenv(".env.local")

# # DATABASE_URL = os.getenv("DATABASE_URL", "mongodb://localhost:27017/voice-agent")
# # DEFAULT_DB = os.getenv("MONGO_INITDB_DATABASE", None)

# # def _mask(s: Optional[str]) -> str:
# #     if not s:
# #         return ""
# #     return s[:2] + "..." + s[-2:] if len(s) > 6 else "***"

# # print("=== Environment Variables Debug (masked) ===")
# # print(f"OPENAI_API_KEY: {_mask(os.getenv('OPENAI_API_KEY'))}")
# # print(f"LIVEKIT_API_KEY: {_mask(os.getenv('LIVEKIT_API_KEY'))}")
# # print(f"LIVEKIT_API_SECRET: {_mask(os.getenv('LIVEKIT_API_SECRET'))}")
# # print(f"DATABASE_URL: {DATABASE_URL}")
# # print(f"MONGO_INITDB_DATABASE: {DEFAULT_DB or '(infer from URL)'}")
# # print("===========================================")

# # # -------------------- Mongo (async, via Motor) --------------------
# # try:
# #     from motor.motor_asyncio import AsyncIOMotorClient
# #     _MOTOR_AVAILABLE = True
# # except Exception:
# #     AsyncIOMotorClient = None  # type: ignore
# #     _MOTOR_AVAILABLE = False

# # def _infer_db_name(url: str) -> str:
# #     if DEFAULT_DB:
# #         return DEFAULT_DB
# #     m = re.search(r"/([^/?#]+)(?:\?|$)", url)
# #     return m.group(1) if m else "voice-agent"

# # DB_NAME = _infer_db_name(DATABASE_URL)

# # async def _get_db():
# #     if not _MOTOR_AVAILABLE:
# #         raise RuntimeError("motor is not installed. Run: uv pip install motor")
# #     client = AsyncIOMotorClient(DATABASE_URL)
# #     return client[DB_NAME]

# # async def save_note_to_db(note: Dict) -> bool:
# #     db = await _get_db()
# #     coll = db["preconsult_notes"]
# #     to_insert = {
# #         **note,
# #         "_saved_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
# #         "note_version": "preconsult.simple.v1",
# #     }
# #     await coll.insert_one(to_insert)
# #     return True

# # # -------------------- Canonical QIDs (simplified core set) -------------------
# # # We assume contact & personal info are handled BEFORE voice. Keep name only.
# # QIDS: List[str] = [
# #     "consent_intake",
# #     "patient_name",

# #     # Core: CC + HPI (doctor-friendly)
# #     "chief_complaint",
# #     "hpi_onset",        # e.g., "began 3 days ago"
# #     "hpi_duration",     # free text; no heavy parsing here
# #     "hpi_location",     # site/side
# #     "hpi_quality",      # sharp/dull/burning etc.
# #     "hpi_severity",     # 0–10
# #     "hpi_aggravating",
# #     "hpi_relieving",
# #     "hpi_associated",

# #     # Meds / Allergies
# #     "medications",      # "Name dose freq; Name dose freq"
# #     "allergies",        # "Penicillin - rash; ..."

# #     # Past history (concise)
# #     "pmh",              # past medical history (free list)
# #     "psh",              # past surgical history (free list)
# #     "family_history",   # short free text

# #     # Social history (one short field to keep it simple)
# #     "social_history",   # smoking/alcohol/drugs/occupation in the patient's own words

# #     # Catch-all for anything the patient volunteers that doesn't fit above
# #     "other_context",

# #     # Sharing consent
# #     "share_with_clinician",
# # ]

# # # -------------------- Tiny helpers (keep it lean) ----------------------------
# # def parse_bool(text: Optional[str]) -> Optional[bool]:
# #     if not text:
# #         return None
# #     t = text.strip().lower()
# #     if t in {"yes", "y", "true", "ok", "sure", "haan"}:
# #         return True
# #     if t in {"no", "n", "false", "nah", "na"}:
# #         return False
# #     return None

# # def parse_int_in_range(text: Optional[str], lo: int, hi: int) -> Optional[int]:
# #     if not text:
# #         return None
# #     m = re.search(r"-?\d+", text)
# #     if not m:
# #         return None
# #     val = int(m.group(0))
# #     return val if lo <= val <= hi else None

# # def to_list_semicolon_or_comma(text: Optional[str]) -> List[str]:
# #     if not text:
# #         return []
# #     sep = ";" if ";" in text else ","
# #     parts = [p.strip() for p in text.split(sep)]
# #     return [p for p in parts if p]

# # # -------------------- Assistant (simple & strict where it matters) -----------
# # class PreConsultIntakeAssistant(Agent):
# #     """
# #     Voice-based medical intake assistant (simplified).
# #     PURPOSE: Gather a concise pre-consultation history and prepare a clinician-facing note.
# #     NOTES:
# #       • No diagnosis or treatment advice.
# #       • NO questions on sex/pregnancy/LMP/gynecologic topics unless the patient volunteers it.
# #       • Only 'patient_name' is collected from personal details in-voice (others are pre-collected).
# #     Runtime state in session.userdata:
# #       { "answers": [{id, text, ts}], "start": iso, "survey_complete": bool, "note_json": Dict }
# #     """

# #     def __init__(self) -> None:
# #         super().__init__(instructions=(
# #             "You are a professional voice-based Medical Intake Assistant.\n"
# #             "GOAL: Collect a brief, structured pre-consultation history and produce ONE final JSON note, "
# #             "but DO NOT display or speak the JSON. Only say a short thank-you at the end.\n\n"
# #             "CANONICAL QIDS (use ONLY these with record_answer):\n"
# #             f"{', '.join(QIDS)}\n\n"
# #             "INTERVIEW RULES (simple & natural):\n"
# #             "• Start by obtaining consent for intake (consent_intake). If refused, politely end.\n"
# #             "• Ask ONE question at a time. Be clear, friendly, and neutral. Avoid medical jargon.\n"
# #             "• After each user answer, call `record_answer(qid, answer)` using the above QIDs.\n"
# #             "• PRIORITY: chief_complaint → HPI (onset, duration, location, quality, severity, aggravating, relieving, associated) "
# #             "→ medications → allergies → pmh/psh → family_history → social_history → other_context.\n"
# #             "• Validate severity is 0–10; if invalid, briefly reprompt and then record the corrected value.\n"
# #             "• DO NOT ask about sex, pregnancy, menstrual cycle, or gynecologic topics. "
# #             "If the patient VOLUNTEERS such information, do not explore it further—just capture a short summary under `other_context`.\n"
# #             "• Keep target duration ~6–8 minutes. If the patient says 'skip' or 'move on', respect that and continue.\n"
# #             "• If finished or the patient says 'stop', call `finalize_note()` and then speak only a brief thank-you line.\n"
# #             "• Never provide diagnoses or treatment suggestions.\n"
# #         ))

# #     @function_tool
# #     async def record_answer(self, context: RunContext, qid: str, answer: str) -> str:
# #         """
# #         Save/replace one answer (last-write-wins).
# #         """
# #         if qid not in QIDS:
# #             logger.warning("record_answer received unknown qid: %s", qid)
# #             return "ok"
# #         ud = context.session.userdata
# #         ans: List[Dict] = ud.setdefault("answers", [])
# #         # last-write-wins for a clean final note
# #         ans[:] = [a for a in ans if a.get("id") != qid]
# #         ans.append({
# #             "id": qid,
# #             "text": answer,
# #             "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
# #         })
# #         if "start" not in ud:
# #             ud["start"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
# #         return "ok"

# #     @function_tool
# #     async def finalize_note(self, context: RunContext) -> Dict:
# #         """
# #         Build clinician-facing note, save to Mongo, stash in userdata, flag completion, return minimal ack.
# #         """
# #         ud = context.session.userdata
# #         answers: List[Dict] = ud.get("answers", [])
# #         start_iso = ud.get("start")

# #         def a(q: str) -> Optional[str]:
# #             for it in reversed(answers):  # latest
# #                 if it.get("id") == q:
# #                     return it.get("text")
# #             return None

# #         # duration (seconds) for metadata
# #         duration_sec = 0
# #         try:
# #             if start_iso:
# #                 start_dt = datetime.fromisoformat(start_iso)
# #                 if start_dt.tzinfo is None:
# #                     start_dt = start_dt.replace(tzinfo=timezone.utc)
# #                 duration_sec = max(0, int((datetime.now(timezone.utc) - start_dt).total_seconds()))
# #         except Exception:
# #             pass

# #         consent_intake = parse_bool(a("consent_intake"))
# #         if consent_intake is False:
# #             note = {
# #                 "consent": {"intake_consent": False, "share_with_clinician": None},
# #                 "metadata": {
# #                     "language": "auto",
# #                     "duration_seconds_estimate": duration_sec,
# #                     "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
# #                 },
# #             }
# #             try:
# #                 saved = await save_note_to_db(note)
# #                 note["_db_saved"] = bool(saved)
# #             except Exception as e:
# #                 note["_db_saved"] = False
# #                 note["_db_error"] = str(e)
# #             ud["note_json"] = note
# #             ud["survey_complete"] = True
# #             return {"status": "ok"}

# #         # Map fields (light normalization only where critical)
# #         name = a("patient_name") or None
# #         chief = a("chief_complaint") or None

# #         hpi = {
# #             "onset_raw": a("hpi_onset") or None,
# #             "duration_raw": a("hpi_duration") or None,
# #             "location": a("hpi_location") or None,
# #             "quality": a("hpi_quality") or None,
# #             "severity_0_10": parse_int_in_range(a("hpi_severity"), 0, 10),
# #             "aggravating_factors": to_list_semicolon_or_comma(a("hpi_aggravating")),
# #             "relieving_factors": to_list_semicolon_or_comma(a("hpi_relieving")),
# #             "associated_symptoms": to_list_semicolon_or_comma(a("hpi_associated")),
# #         }

# #         meds = to_list_semicolon_or_comma(a("medications"))
# #         allergies = to_list_semicolon_or_comma(a("allergies"))
# #         pmh = to_list_semicolon_or_comma(a("pmh"))
# #         psh = to_list_semicolon_or_comma(a("psh"))
# #         fam = a("family_history") or None
# #         social = a("social_history") or None
# #         other = a("other_context") or None

# #         share_with_clinician = parse_bool(a("share_with_clinician"))

# #         note: Dict = {
# #             "patient": {
# #                 "name": name,
# #             },
# #             "intake": {
# #                 "chief_complaint": chief,
# #                 "history_of_present_illness": hpi,
# #                 "medications_raw": meds,
# #                 "allergies_raw": allergies,
# #                 "past_history": {
# #                     "medical": pmh,
# #                     "surgical": psh,
# #                 },
# #                 "family_history": fam,
# #                 "social_history": social,
# #                 "other_context": other,
# #             },
# #             "consent": {
# #                 "intake_consent": bool(consent_intake) if consent_intake is not None else None,
# #                 "share_with_clinician": bool(share_with_clinician) if share_with_clinician is not None else None,
# #             },
# #             "metadata": {
# #                 "language": "auto",
# #                 "duration_seconds_estimate": duration_sec,
# #                 "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
# #             },
# #         }

# #         # Save & finalize
# #         try:
# #             saved = await save_note_to_db(note)
# #             note["_db_saved"] = bool(saved)
# #         except Exception as e:
# #             note["_db_saved"] = False
# #             note["_db_error"] = str(e)

# #         ud["note_json"] = note
# #         ud["survey_complete"] = True
# #         return {"status": "ok"}

# # # -------------------- Entrypoint --------------------
# # async def entrypoint(ctx: JobContext):
# #     session = AgentSession(
# #         stt=openai.STT(model="gpt-4o-transcribe"),
# #         llm=openai.LLM(model="gpt-4o-mini"),
# #         tts=openai.TTS(
# #             model="gpt-4o-mini-tts",
# #             voice="ash",
# #             instructions=(
# #                 "Speak calmly, clearly, and one question at a time. "
# #                 "Pause after each question. Avoid medical jargon."
# #             ),
# #         ),
# #         vad=silero.VAD.load(),
# #         preemptive_generation=True,
# #     )

# #     await session.start(
# #         room=ctx.room,
# #         agent=PreConsultIntakeAssistant(),
# #         room_input_options=RoomInputOptions(),
# #     )

# #     # Seed userdata
# #     try:
# #         session.userdata = {
# #             "answers": [],
# #             "survey_complete": False,
# #             "note_json": None,
# #         }  # type: ignore[assignment]
# #     except Exception as e:
# #         logger.warning("Failed to seed userdata: %s", e)

# #     # Kick off
# #     await session.generate_reply(
# #         instructions=(
# #             "Greet the patient briefly. Obtain consent (consent_intake). "
# #             "If consent is given, ask for the patient's name (patient_name) so we can identify their note. "
# #             "Then proceed with chief complaint and HPI (onset, duration, location, quality, severity 0–10, "
# #             "aggravating/relieving factors, associated symptoms). After each answer, call `record_answer(qid, answer)`. "
# #             "Next cover medications and allergies, then brief past medical/surgical history, family and social history. "
# #             "Use `other_context` to capture any additional relevant details the patient volunteers. "
# #             "DO NOT ask about sex, pregnancy, menstrual cycle, or gynecologic topics unless the patient brings them up; "
# #             "if they do, summarize briefly under `other_context` without further probing. "
# #             "When finished or if the patient says stop, call `finalize_note()` and then say only a short thank-you. "
# #             "Never include any JSON in your spoken reply."
# #         )
# #     )

# #     # Graceful termination watcher
# #     async def _completion_watcher():
# #         try:
# #             while True:
# #                 await asyncio.sleep(0.5)
# #                 try:
# #                     ud = session.userdata
# #                 except Exception:
# #                     continue
# #                 if isinstance(ud, dict) and ud.get("survey_complete") is True:
# #                     try:
# #                         if ud.get("note_json"):
# #                             logger.info("Final Pre-Consultation Note (server-side):\n%s",
# #                                         json.dumps(ud["note_json"], indent=2))
# #                     except Exception as e:
# #                         logger.warning("Could not log final JSON: %s", e)
# #                     await asyncio.sleep(2.0)
# #                     try:
# #                         ctx.shutadown(reason="Intake completed")
# #                     except Exception as e:
# #                         logger.warning("Shutdown error: %s", e)
# #                     break
# #         except asyncio.CancelledError:
# #             pass

# #     asyncio.create_task(_completion_watcher())

# # # -------------------- Run app --------------------
# # if __name__ == "__main__":
# #     agents.cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, agent_name="Agent A"))

# import os
# import requests
# import logging
# import json
# import asyncio
# from datetime import datetime, timezone
# from dotenv import load_dotenv

# from livekit import agents
# from livekit.agents import (
#     Agent,
#     AgentSession,
#     JobContext,
#     RoomInputOptions,
#     RunContext,
#     WorkerOptions,
# )
# from livekit.agents.llm import function_tool
# from livekit.plugins import openai, silero

# # -------------------- Config and Logging --------------------
# logger = logging.getLogger("edu-tutor-agent")
# logging.basicConfig(level=logging.INFO)
# load_dotenv(".env.local")
# API_URL_RETURN_RELEVANT_CHUNKS = "http://localhost:8000/api/rag/Retrieve-Data"
# CHAPTER_STORE_ID = "64700189-268e-466d-b5c3-20f3f6503f6a"

# # -------------------- RAG Tool --------------------
# import httpx

# async def retrieve_textbook_chunk(query, store_id):
#     data = {"query": query, "store_id": store_id}
#     try:
#         async with httpx.AsyncClient() as client:
#             response = await client.post(API_URL_RETURN_RELEVANT_CHUNKS, params=data, timeout=5)
#             print("Response :",response.json())
#         if response.status_code == 200:
#             return response.json()
#         else:
#             logger.warning(f"RAG API error: {response.status_code}, {response.text}")
#             return None
#     except Exception as e:
#         logger.error(f"RAG function error: {str(e)}")
#         return None


# # -------------------- Tutor Agent --------------------
# class Grade5EnglishTutor(Agent):
#     """
#     Interactive Grade 5 English tutor for chapter 6.
#     Goal: Teach, explain, and answer student questions using textbook, adapting to progress.
#     """

#     def __init__(self, chapter_store_id):
#         super().__init__(instructions=(
#             "You are a friendly and knowledgeable tutor for grade 5 English, chapter 6. "
#             "Teach the student one topic at a time from the chapter. For every topic or question, use the 'retrieve_textbook_chunk' tool "
#             "to fetch the most relevant passage. Summarize, explain, and answer based only on the fetched content. "
#             "Encourage questions. Give short quizzes after teaching. If the student wants to skip, move to the next topic. "
#             "End with a cheerful summary of what was learned."
#         ))
#         self.chapter_store_id = chapter_store_id

#     @function_tool
#     async def retrieve_textbook_chunk(self, context: RunContext, query: str) -> str:
#         chunk = await retrieve_textbook_chunk(query=query, store_id=self.chapter_store_id)
#         if chunk and "data" in chunk and chunk["data"]:
#             return chunk["data"]  # use the actual chunk text
#         return "I'm sorry, I couldn't find the relevant section at this moment."


#     @function_tool
#     async def record_student_progress(self, context: RunContext, topic: str) -> str:
#         """
#         Optionally record which topics were taught, for lesson tracking.
#         """
#         ud = context.session.userdata
#         taught = ud.setdefault("taught_topics", [])
#         taught.append(topic)
#         return "Progress recorded."

#     @function_tool
#     async def run_quiz(self, context: RunContext, topic: str) -> str:
#         """
#         Present a short quiz about the recently taught topic, if desired.
#         """
#         passage = await self.retrieve_textbook_chunk(context, f"quiz for {topic}")
#         return f"Here's a short quiz on {topic}: {passage if passage else 'No quiz available.'}"

# # -------------------- Entrypoint --------------------
# async def entrypoint(ctx: JobContext):
#     session = AgentSession(
#         stt=openai.STT(model="gpt-4o-transcribe"),
#         llm=openai.LLM(model="gpt-4o-mini"),
#         tts=openai.TTS(
#             model="gpt-4o-mini-tts",
#             voice="ash",
#             instructions="Speak clearly and enthusiastically. Explain one topic at a time.",
#         ),
#         vad=silero.VAD.load(),
#         preemptive_generation=True,
#     )
#     await session.start(
#         room=ctx.room,
#         agent=Grade5EnglishTutor(chapter_store_id=CHAPTER_STORE_ID),
#         room_input_options=RoomInputOptions(),
#     )
#     # Initialize session user state
#     session.userdata = {
#         "taught_topics": [],
#         "student_progress": {},
#     }
#     # Kick off lesson
#     await session.generate_reply(
#         instructions="Greet the student, introduce the chapter, and begin teaching the first topic. Use 'retrieve_textbook_chunk' whenever you need content or when the student asks for explanations."
#     )
#     # Optional completion watcher
#     async def _completion_watcher():
#         try:
#             while True:
#                 await asyncio.sleep(0.5)
#                 try:
#                     ud = session.userdata
#                 except Exception:
#                     continue
#                 if isinstance(ud, dict) and ud.get("lesson_complete") is True:
#                     try:
#                         logger.info("Lesson Completed. Session summary:\n%s",
#                                     json.dumps(ud, indent=2))
#                     except Exception as e:
#                         logger.warning("Could not log final summary: %s", e)
#                     await asyncio.sleep(2.0)
#                     try:
#                         ctx.shutdown(reason="Lesson completed")
#                     except Exception as e:
#                         logger.warning("Shutdown error: %s", e)
#                     break
#         except asyncio.CancelledError:
#             pass
#     asyncio.create_task(_completion_watcher())

# # -------------------- Run app --------------------
# if __name__ == "__main__":
#     agents.cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))

import os
import logging
import json
import asyncio
from dotenv import load_dotenv
import httpx

from livekit import agents
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    RoomInputOptions,
    RunContext,
    WorkerOptions,
)
from livekit.agents.llm import function_tool
from livekit.plugins import openai, silero

logger = logging.getLogger("edu-tutor-agent")
logging.basicConfig(level=logging.INFO)
load_dotenv(".env.local")

# API_URL_RETURN_RELEVANT_CHUNKS = os.getenv(
#     "TUTOR_RAG_ENDPOINT", "http://localhost:8000/api/rag/Retrieve-Data"
# )

API_URL_RETURN_RELEVANT_CHUNKS = os.getenv(
    "TUTOR_RAG_ENDPOINT", "http://localhost:8000/api/pdf/Get-TextBook-Content"
)

async def retrieve_textbook_content_api(board: str, grade: str, subject: str, chapter_number: str):
    data = {
        "board": board,
        "grade": grade,
        "subject": subject,
        "chapter_number": chapter_number,
    }
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(API_URL_RETURN_RELEVANT_CHUNKS, params=data, timeout=10)
            logger.debug("RAG Response: %s", response.json())
        if response.status_code == 200:
            return response.json()
        else:
            logger.warning(f"RAG API error: {response.status_code}, {response.text}")
            return None
    except Exception as e:
        logger.error(f"RAG function error: {str(e)}")
        return None


class EducationTutorAgent(Agent):
    def __init__(self, board, grade, subject, chapter_number):
        super().__init__(instructions=(
            f"You are an engaging tutor for Board {board} Grade {grade} Subject {subject}, Chapter {chapter_number}. "
            "At the start of the session, call the tool `retrieve_textbook_content` to load the full textbook transcription into memory. "
            "Whenever you need context, facts, examples, or exercises from the chapter, first ensure the content is loaded (and reload if missing) by calling the tool, then base your explanations, answers, and quizzes strictly on that content. "
            "Keep a running mental model of what has been taught and what the student asked; use brief recaps."
        ))
        self.board = board
        self.grade = grade
        self.subject = subject
        self.chapter_number = chapter_number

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
            chapter_number=self.chapter_number,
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
    metadata = {}
    if ctx.job.metadata:
        metadata = json.loads(ctx.job.metadata)

    # board = metadata.get("board")
    # grade = metadata.get("grade")
    # subject = metadata.get("subject")
    # chapter_number = metadata.get("chapter_number ")
    board = "cbse"
    grade = "8"
    subject = "science"
    chapter_number = "2"
    print("########################################3")
    print(f"Board: {board}, Grade: {grade}, Subject: {subject}, Chapter: {chapter_number}")
    # grade = "5"
    # subject = "English"
    # chapter = "6"
    # print("########################################3")
    # print(ctx)
    logger.info(f"Starting session for Board {board} Grade {grade} Subject {subject} Chapter {chapter_number} in room {ctx.room}")

    await ctx.connect()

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

    agent = EducationTutorAgent(board=board, grade=grade, subject=subject, chapter_number=chapter_number)

    await session.start(
        room=ctx.room,
        agent=agent,
        room_input_options=RoomInputOptions(),
    )

    session.userdata = {
        "taught_topics": [],
        "student_progress": {},
    }

    await session.generate_reply(
        instructions=(
            f"Greet the student and introduce Board {board} Grade {grade} Subject {subject}, Chapter {chapter_number}. "
            "Immediately call `retrieve_textbook_content` to load the full textbook transcription into memory. "
            "For all explanations, examples, and answers, consult the loaded content first and quote or summarize as needed. "
            "If content is missing at any point, call the tool again to reload."
        )
    )

    async def _completion_watcher():
        try:
            while True:
                await asyncio.sleep(0.5)
                ud = session.userdata
                if isinstance(ud, dict) and ud.get("lesson_complete") is True:
                    try:
                        logger.info("Lesson Completed Summary: %s", json.dumps(ud, indent=2))
                    except Exception as e:
                        logger.warning("Could not log summary: %s", e)
                    await asyncio.sleep(2.0)
                    try:
                        ctx.shutdown(reason="Lesson completed")
                    except Exception as e:
                        logger.warning("Shutdown error: %s", e)
                    break
        except asyncio.CancelledError:
            pass

    asyncio.create_task(_completion_watcher())


if __name__ == "__main__":
    agents.cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, agent_name="edu-tutor-agent"))
