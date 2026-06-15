# AGENTS.md — Medical Clinic Voice Agent

## Quick start

```bash
uv sync              # install deps (python-dotenv, websockets)
# set DEEPGRAM_API_KEY in .env
python main.py       # starts ws server on localhost:5000
```

## Architecture

- `main.py` — WebSocket bridge between **Twilio** (phone call audio) and **Deepgram Agent API** (`wss://agent.deepgram.com/v1/agent/converse`).
- `clinic_functions.py` — in-memory clinic backend with 5 functions (appointments, patients, clinic info); called by the LLM via `FunctionCallRequest`.
- `config.json` — sent verbatim as the initial config message to Deepgram. Contains system prompt, function definitions, TTS model, and audio settings.

## Available functions

All mapped in `clinic_functions.FUNCTION_MAP`:

| Function | Purpose |
|---|---|
| `get_clinic_info` | Hours, address, services, doctor directory |
| `get_available_slots` | Available time slots for a date |
| `register_patient` | New patient signup (name, phone, DOB) |
| `schedule_appointment` | Book an appointment (existing patient) |
| `cancel_appointment` | Cancel by appointment ID |

## Flow

```
Twilio ──WS──> twilio_receiver (buffers audio in 20*160-byte chunks)
                  └─> audio_queue ──> sts_sender ──> Deepgram Agent WS
Deepgram Agent WS ──> sts_receiver ──> Twilio (audio relay + FunctionCallRequest handling)
```

## Key details

- **Audio format**: 8kHz µ-law (mulaw), 20-frame buffer = 3200 bytes per chunk.
- **Function calls**: received as `{"type":"FunctionCallRequest", "functions":[...]}`; response sent as `{"type":"FunctionCallResponse", "id":..., "name":..., "content":...}`.
- **Barge-in**: handled via `UserStartedSpeaking` → sends `{"event":"clear","streamSid":...}` to Twilio.
- **Auth**: Deepgram API key sent as WebSocket subprotocol `["token", api_key]`.
- **No tests, no linting, no typecheck config** — run with `python main.py` to verify.
