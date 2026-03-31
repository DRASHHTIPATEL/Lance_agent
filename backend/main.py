import json
import os
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pydantic import BaseModel

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
HOTEL_DATA_PATH = BASE_DIR / "data" / "hotel.json"

app = FastAPI(title="Lance AI Hotel Agent API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SESSIONS: dict[str, dict[str, Any]] = {}


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    memory: dict[str, Any]


def _read_hotel_data() -> dict[str, Any]:
    with HOTEL_DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _write_hotel_data(data: dict[str, Any]) -> None:
    with HOTEL_DATA_PATH.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def check_availability(date: str, guests: int, room_type: str | None = None) -> dict[str, Any]:
    data = _read_hotel_data()
    rooms = data.get("rooms", [])
    available_rooms = [room for room in rooms if room.get("available", 0) > 0]

    if room_type:
        available_rooms = [
            room for room in available_rooms if room.get("type", "").lower() == room_type.lower()
        ]

    return {
        "date": date,
        "guests": guests,
        "available_rooms": available_rooms,
    }


def book_room(room_type: str, date: str, guests: int) -> dict[str, Any]:
    data = _read_hotel_data()
    rooms = data.get("rooms", [])

    for room in rooms:
        if room.get("type", "").lower() == room_type.lower():
            if room.get("available", 0) <= 0:
                return {
                    "status": "failed",
                    "reason": f"{room_type} is sold out.",
                }

            room["available"] -= 1
            _write_hotel_data(data)
            return {
                "status": "confirmed",
                "booking_id": f"BK-{uuid.uuid4().hex[:8].upper()}",
                "room_type": room.get("type"),
                "date": date,
                "guests": guests,
                "price": room.get("price"),
                "remaining": room.get("available"),
            }

    return {
        "status": "failed",
        "reason": f"Room type {room_type} was not found.",
    }


def _build_tools() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "check_availability",
                "description": "Check available hotel rooms for a given date, guests, and optional room type.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "date": {"type": "string", "description": "Booking date in natural language or YYYY-MM-DD"},
                        "guests": {"type": "integer", "description": "Number of guests"},
                        "room_type": {"type": "string", "description": "Preferred room type (optional)"},
                    },
                    "required": ["date", "guests"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "book_room",
                "description": "Book one room if available and return booking confirmation details.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "room_type": {"type": "string"},
                        "date": {"type": "string"},
                        "guests": {"type": "integer"},
                    },
                    "required": ["room_type", "date", "guests"],
                },
            },
        },
    ]


def _session_memory(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "selected_date": session.get("selected_date"),
        "guests": session.get("guests"),
        "selected_room_type": session.get("selected_room_type"),
        "last_options": session.get("last_options", []),
    }


def _run_agent(user_message: str, session: dict[str, Any]) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY is missing in environment.")

    client = OpenAI(api_key=api_key)
    tools = _build_tools()

    memory = _session_memory(session)
    system_prompt = (
        "You are Lance AI Hotel Agent, an autonomous hotel operations assistant.\n"
        "You must follow this strict booking workflow:\n"
        "1) Understand the user's intent.\n"
        "2) Ask for missing info: date, guests, room type.\n"
        "3) Call check_availability when date and guests are known.\n"
        "4) Suggest available options clearly with prices.\n"
        "5) Ask for confirmation.\n"
        "6) Call book_room only after clear user confirmation.\n"
        "7) Return clear confirmation details.\n"
        "Always use tools for availability and booking actions. Never fake tool results.\n"
        f"Current memory: {json.dumps(memory)}"
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        *session.get("history", []),
        {"role": "user", "content": user_message},
    ]

    for _ in range(6):
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=0.2,
        )
        assistant_message = completion.choices[0].message

        if assistant_message.tool_calls:
            messages.append(
                {
                    "role": "assistant",
                    "content": assistant_message.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": tc.type,
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in assistant_message.tool_calls
                    ],
                }
            )

            for tool_call in assistant_message.tool_calls:
                tool_name = tool_call.function.name
                args = json.loads(tool_call.function.arguments or "{}")

                if tool_name == "check_availability":
                    result = check_availability(**args)
                    session["selected_date"] = args.get("date", session.get("selected_date"))
                    session["guests"] = args.get("guests", session.get("guests"))
                    if args.get("room_type"):
                        session["selected_room_type"] = args.get("room_type")
                    session["last_options"] = result.get("available_rooms", [])
                elif tool_name == "book_room":
                    result = book_room(**args)
                    session["selected_date"] = args.get("date", session.get("selected_date"))
                    session["guests"] = args.get("guests", session.get("guests"))
                    session["selected_room_type"] = args.get("room_type", session.get("selected_room_type"))
                    session["last_booking"] = result
                else:
                    result = {"error": f"Unknown tool: {tool_name}"}

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(result),
                    }
                )
            continue

        reply = assistant_message.content or "How can I help with your booking?"
        session["history"] = messages[1:] + [{"role": "assistant", "content": reply}]
        if len(session["history"]) > 20:
            session["history"] = session["history"][-20:]
        return reply

    raise HTTPException(status_code=500, detail="Agent failed to produce a final response.")


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    session_id = request.session_id or uuid.uuid4().hex
    if session_id not in SESSIONS:
        SESSIONS[session_id] = {
            "selected_date": None,
            "guests": None,
            "selected_room_type": None,
            "last_options": [],
            "history": [],
        }

    session = SESSIONS[session_id]
    reply = _run_agent(request.message, session)
    return ChatResponse(session_id=session_id, reply=reply, memory=_session_memory(session))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
