# Lance AI Hotel Agent

Lance AI Hotel Agent is a full-stack AI-powered demo application that simulates an autonomous hotel operations agent.  
Users chat with the assistant to discover rooms, review options, and confirm bookings through a tool-calling workflow.

## What It Does

- Provides a chat interface for hotel booking conversations
- Uses OpenAI `gpt-4o-mini` with function calling
- Executes real tools for:
  - `check_availability()`
  - `book_room()`
- Maintains session memory for:
  - selected date
  - number of guests
  - selected room type
- Persists room inventory in a local JSON file

## Project Structure

```text
backend/
  main.py
  requirements.txt
frontend/
  app/
  ...
data/
  hotel.json
README.md
.env.example
```

## Tech Stack

- Frontend: Next.js (TypeScript), Tailwind CSS
- Backend: FastAPI (Python)
- AI: OpenAI API (`gpt-4o-mini`) with tool/function calling
- Data: Local JSON file (`data/hotel.json`)

## Setup

## 1) Configure environment variables

Create `.env` in the project root:

```env
OPENAI_API_KEY=your_key_here
```

Optional (frontend API base URL): copy `frontend/.env.local.example` to `frontend/.env.local`.

## 2) Run backend

From project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload
```

Backend will run on `http://localhost:8000`.

## 3) Run frontend

In a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend will run on `http://localhost:3000`.

## API

### `POST /chat`

Request:

```json
{
  "message": "I want to book a room",
  "session_id": "optional-session-id"
}
```

Response:

```json
{
  "session_id": "generated-or-passed-id",
  "reply": "assistant message",
  "memory": {
    "selected_date": "tomorrow",
    "guests": 2,
    "selected_room_type": "Deluxe",
    "last_options": []
  }
}
```

## Agent Flow Alignment

The backend agent is designed to follow this multi-step flow:

1. Understand user intent
2. Ask for missing info (`date`, `guests`, `room_type`)
3. Call `check_availability`
4. Suggest available options
5. Request explicit confirmation
6. Call `book_room`
7. Return booking confirmation with details

This mirrors real hotel operations where an agent must reason across multiple turns and invoke system tools before committing actions.

## Suggested Test Prompts

Use these in the chat UI:

- `I want to book a room`
- `Show options for tomorrow for 2 guests`
- `Book deluxe`

If the flow is correct, the agent should gather missing details, check availability using tools, and then book on explicit confirmation.
