# Calls API Documentation

## Overview

API endpoints for managing and viewing call records, transcripts, and events. Use these endpoints to build a calls page that displays call history, live calls, and transcripts.

---

## Endpoints

### 1. List Calls

**GET** `/calls`

List all calls for the organization with pagination and optional status filtering.

**Query Parameters:**
- `status_filter` (optional): Filter by call status (`in_progress`, `completed`, `failed`, `cancelled`)
- `page` (optional, default: 1): Page number
- `page_size` (optional, default: 20): Items per page

**Curl Example:**
```bash
# List all calls
curl -X GET "http://localhost:8000/calls?page=1&page_size=20" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "accept: application/json"

# List only live/ongoing calls
curl -X GET "http://localhost:8000/calls?status_filter=in_progress&page=1&page_size=20" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "accept: application/json"
```

**Response:**
```json
{
  "items": [
    {
      "call_id": "550e8400-e29b-41d4-a716-446655440000",
      "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
      "agent_id": "great-dental-agent",
      "livekit_room_name": "CALL_+12544474042_rzoL3FaXMdUw",
      "from_phone": "+12544474042",
      "to_phone": "+18005551234",
      "status": "completed",
      "started_at": "2026-01-15T10:30:00",
      "ended_at": "2026-01-15T10:35:00",
      "duration_seconds": 300,
      "audio_recording_url": "s3://bucket/recording.mp3",
      "rough_transcript_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
      "final_transcript_id": "b2c3d4e5-f6a7-8901-bcde-f12345678901",
      "deepgram_transcript_id": "abc123def456",
      "sip_call_id": null
    }
  ],
  "total": 150,
  "page": 1,
  "page_size": 20,
  "total_pages": 8
}
```

---

### 2. Get Single Call

**GET** `/calls/{call_id}`

Get detailed information about a specific call.

**Curl Example:**
```bash
curl -X GET "http://localhost:8000/calls/550e8400-e29b-41d4-a716-446655440000" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "accept: application/json"
```

**Response:**
```json
{
  "call_id": "550e8400-e29b-41d4-a716-446655440000",
  "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
  "agent_id": "great-dental-agent",
  "livekit_room_name": "CALL_+12544474042_rzoL3FaXMdUw",
  "from_phone": "+12544474042",
  "to_phone": "+18005551234",
  "status": "completed",
  "started_at": "2026-01-15T10:30:00",
  "ended_at": "2026-01-15T10:35:00",
  "duration_seconds": 300,
  "audio_recording_url": "s3://bucket/recording.mp3",
  "rough_transcript_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "final_transcript_id": "b2c3d4e5-f6a7-8901-bcde-f12345678901",
  "deepgram_transcript_id": "abc123def456",
  "sip_call_id": null
}
```

---

### 3. Get Call Transcripts

**GET** `/calls/{call_id}/transcripts`

Get all transcripts (rough and final) for a specific call.

**Curl Example:**
```bash
curl -X GET "http://localhost:8000/calls/550e8400-e29b-41d4-a716-446655440000/transcripts" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "accept: application/json"
```

**Response:**
```json
[
  {
    "transcript_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
    "call_id": "550e8400-e29b-41d4-a716-446655440000",
    "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
    "transcript_type": "rough",
    "provider": "livekit-realtime",
    "content": {
      "agent_id": "great-dental-agent",
      "room_name": "CALL-_+12544474042_mby7NByYRU54",
      "total_turns": 12,
      "transcripts": [
        {
          "role": "assistant",
          "text": "Hello! How can I help you today?",
          "speaker": "agent",
          "timestamp": "2026-01-03T01:35:28.812950"
        },
        {
          "role": "user",
          "text": "I would like to make inquiries about your services.",
          "speaker": "user",
          "timestamp": "2026-01-03T01:35:36.330202"
        }
      ],
      "call_ended_at": "2026-01-03T01:36:44.726337"
    },
    "confidence": null,
    "created_at": "2026-01-15T10:35:05"
  },
  {
    "transcript_id": "b2c3d4e5-f6a7-8901-bcde-f12345678901",
    "call_id": "550e8400-e29b-41d4-a716-446655440000",
    "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
    "transcript_type": "final",
    "provider": "deepgram",
    "content": {
      "paragraphs": [
        {
          "end": 3.4399998,
          "start": 0.96,
          "speaker": 0,
          "num_words": 7,
          "sentences": [
            {
              "end": 1.8399999,
              "text": "Hello.",
              "start": 0.96
            },
            {
              "end": 3.4399998,
              "text": "How can I help you today?",
              "start": 2
            }
          ]
        },
        {
          "end": 12.559999,
          "start": 4.96,
          "speaker": 1,
          "num_words": 17,
          "sentences": [
            {
              "end": 5.52,
              "text": "Hi.",
              "start": 4.96
            },
            {
              "end": 12.559999,
              "text": "My name is Victor, and, I would like to book a general consultation service with you.",
              "start": 5.52
            }
          ]
        }
      ]
    },
    "confidence": 0.95,
    "created_at": "2026-01-15T10:36:00"
  }
]
```

**Transcript Format Details:**

**Rough Transcript (`transcript_type="rough"`):**
- `content` is an object containing:
  - `agent_id`: Agent identifier
  - `room_name`: LiveKit room name
  - `total_turns`: Total number of conversation turns
  - `call_ended_at`: ISO timestamp when call ended
  - `transcripts`: Array of message objects, each with:
    - `role`: `"assistant"` (agent) or `"user"` (patient)
    - `speaker`: `"agent"` or `"user"`
    - `text`: Message content
    - `timestamp`: ISO timestamp of when message was spoken

**Final Transcript (`transcript_type="final"`):**
- `content` is an object containing:
  - `paragraphs`: Array of paragraph objects, each with:
    - `start`: Start time in seconds
    - `end`: End time in seconds
    - `speaker`: `0` (agent) or `1` (patient/user)
    - `num_words`: Number of words in paragraph
    - `sentences`: Array of sentence objects, each with:
      - `start`: Start time in seconds
      - `end`: End time in seconds
      - `text`: Sentence content

---

### 4. Get Call Events

**GET** `/calls/{call_id}/events`

Get all events (timeline) for a specific call.

**Curl Example:**
```bash
curl -X GET "http://localhost:8000/calls/550e8400-e29b-41d4-a716-446655440000/events" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "accept: application/json"
```

**Response:**
```json
[
  {
    "id": "c3d4e5f6-a7b8-9012-cdef-123456789012",
    "call_id": "550e8400-e29b-41d4-a716-446655440000",
    "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
    "event_type": "call_started",
    "payload": {
      "room_name": "CALL_+12544474042_rzoL3FaXMdUw",
      "agent_id": "great-dental-agent",
      "source": "agent_metadata_update"
    },
    "created_at": "2026-01-15T10:30:00"
  },
  {
    "id": "d4e5f6a7-b8c9-0123-defa-234567890123",
    "call_id": "550e8400-e29b-41d4-a716-446655440000",
    "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
    "event_type": "rough_transcript_saved",
    "payload": {
      "transcript_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
      "total_turns": 12,
      "call_ended_at": "2026-01-15T10:35:00"
    },
    "created_at": "2026-01-15T10:35:05"
  },
  {
    "id": "e5f6a7b8-c9d0-1234-efab-345678901234",
    "call_id": "550e8400-e29b-41d4-a716-446655440000",
    "organization_id": "0d11371f-9607-43a2-86da-0a0f59e2e2db",
    "event_type": "call_ended",
    "payload": {
      "duration_seconds": 300
    },
    "created_at": "2026-01-15T10:35:00"
  }
]
```

---

## Frontend Implementation Guide

### Calls List Page

```typescript
// Fetch all calls
const fetchCalls = async (page: number = 1, statusFilter?: string) => {
  const params = new URLSearchParams({
    page: page.toString(),
    page_size: "20",
  });
  if (statusFilter) {
    params.append("status_filter", statusFilter);
  }
  
  const response = await fetch(`/calls?${params}`, {
    headers: {
      "Authorization": `Bearer ${token}`,
    },
  });
  return response.json();
};

// Fetch live/ongoing calls
const fetchLiveCalls = async () => {
  return fetchCalls(1, "in_progress");
};
```

### Call Detail Page

```typescript
// Fetch call details
const fetchCall = async (callId: string) => {
  const response = await fetch(`/calls/${callId}`, {
    headers: {
      "Authorization": `Bearer ${token}`,
    },
  });
  return response.json();
};

// Fetch transcripts
const fetchTranscripts = async (callId: string) => {
  const response = await fetch(`/calls/${callId}/transcripts`, {
    headers: {
      "Authorization": `Bearer ${token}`,
    },
  });
  return response.json();
};

// Fetch events timeline
const fetchCallEvents = async (callId: string) => {
  const response = await fetch(`/calls/${callId}/events`, {
    headers: {
      "Authorization": `Bearer ${token}`,
    },
  });
  return response.json();
};
```

### Displaying Transcripts in Chat Format

```typescript
// TypeScript interfaces matching actual data structure
interface RoughTranscriptContent {
  agent_id: string;
  room_name: string;
  total_turns: number;
  call_ended_at: string;
  transcripts: Array<{
    role: "assistant" | "user";
    speaker: "agent" | "user";
    text: string;
    timestamp: string;
  }>;
}

interface FinalTranscriptContent {
  paragraphs: Array<{
    start: number;
    end: number;
    speaker: 0 | 1; // 0 = agent, 1 = patient/user
    num_words: number;
    sentences: Array<{
      start: number;
      end: number;
      text: string;
    }>;
  }>;
}

// Render rough transcript in chat format (recommended for real-time feel)
const renderRoughTranscript = (transcript: CallTranscript) => {
  if (transcript.transcript_type === "rough") {
    const content = transcript.content as RoughTranscriptContent;
    
    return (
      <div className="chat-container">
        {content.transcripts.map((item, idx) => (
          <div 
            key={idx} 
            className={`message ${item.role === "assistant" ? "agent" : "user"}`}
          >
            <div className="message-header">
              <span className="speaker-name">
                {item.speaker === "agent" ? "Agent" : "Patient"}
              </span>
              <span className="timestamp">
                {new Date(item.timestamp).toLocaleTimeString()}
              </span>
            </div>
            <div className="message-text">{item.text}</div>
          </div>
        ))}
      </div>
    );
  }
  return null;
};

// Render final transcript in chat format (converted from paragraphs)
const renderFinalTranscript = (transcript: CallTranscript) => {
  if (transcript.transcript_type === "final") {
    const content = transcript.content as FinalTranscriptContent;
    
    // Convert paragraphs to chat messages
    const messages = content.paragraphs.flatMap((para) => {
      // Combine all sentences in paragraph into one message
      const fullText = para.sentences.map(s => s.text).join(" ");
      const speaker = para.speaker === 0 ? "agent" : "user";
      const role = para.speaker === 0 ? "assistant" : "user";
      
      return {
        role,
        speaker,
        text: fullText,
        startTime: para.start,
        endTime: para.end,
      };
    });
    
    return (
      <div className="chat-container">
        {messages.map((msg, idx) => (
          <div 
            key={idx} 
            className={`message ${msg.role === "assistant" ? "agent" : "user"}`}
          >
            <div className="message-header">
              <span className="speaker-name">
                {msg.speaker === "agent" ? "Agent" : "Patient"}
              </span>
              <span className="timestamp">
                {formatTime(msg.startTime)} - {formatTime(msg.endTime)}
              </span>
            </div>
            <div className="message-text">{msg.text}</div>
          </div>
        ))}
      </div>
    );
  }
  return null;
};

// Helper function to format seconds to MM:SS
const formatTime = (seconds: number): string => {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, "0")}`;
};

// Complete component example
const CallTranscriptViewer = ({ callId }: { callId: string }) => {
  const [transcripts, setTranscripts] = useState<CallTranscript[]>([]);
  
  useEffect(() => {
    fetchTranscripts(callId).then(setTranscripts);
  }, [callId]);
  
  // Prefer final transcript, fall back to rough
  const finalTranscript = transcripts.find(t => t.transcript_type === "final");
  const roughTranscript = transcripts.find(t => t.transcript_type === "rough");
  const displayTranscript = finalTranscript || roughTranscript;
  
  if (!displayTranscript) {
    return <div>No transcript available</div>;
  }
  
  return (
    <div className="transcript-viewer">
      <div className="transcript-header">
        <span>Transcript Type: {displayTranscript.transcript_type}</span>
        {displayTranscript.transcript_type === "rough" && (
          <span className="badge">Real-time</span>
        )}
        {displayTranscript.transcript_type === "final" && (
          <span className="badge">Final (Deepgram)</span>
        )}
      </div>
      
      {displayTranscript.transcript_type === "rough" 
        ? renderRoughTranscript(displayTranscript)
        : renderFinalTranscript(displayTranscript)
      }
    </div>
  );
};
```

**CSS Example for Chat Format:**
```css
.chat-container {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1rem;
}

.message {
  display: flex;
  flex-direction: column;
  max-width: 70%;
  padding: 0.75rem 1rem;
  border-radius: 0.5rem;
}

.message.agent {
  align-self: flex-start;
  background-color: #e3f2fd;
  border-left: 4px solid #2196f3;
}

.message.user {
  align-self: flex-end;
  background-color: #f1f8e9;
  border-right: 4px solid #8bc34a;
}

.message-header {
  display: flex;
  justify-content: space-between;
  font-size: 0.75rem;
  color: #666;
  margin-bottom: 0.25rem;
}

.speaker-name {
  font-weight: 600;
}

.message-text {
  white-space: pre-wrap;
  word-wrap: break-word;
}
```

---

## Call Status Values

- `in_progress` - Call is currently active
- `completed` - Call finished successfully
- `failed` - Call failed/errored
- `cancelled` - Call was cancelled

---

## Permissions

- **View Calls**: `call:read` (Dentist, Receptionist, Owner)
- **Manage Calls**: `call:write` (Owner only)

---

## Quick Reference

| Endpoint | Method | Purpose | Status Filter |
|----------|--------|---------|---------------|
| `/calls` | GET | List all calls | `?status_filter=in_progress` |
| `/calls/{call_id}` | GET | Get call details | - |
| `/calls/{call_id}/transcripts` | GET | Get all transcripts | - |
| `/calls/{call_id}/events` | GET | Get call timeline | - |

---

## Example: Complete Calls Page Flow

```typescript
// 1. Load calls list
const calls = await fetchCalls(1);

// 2. Show live calls tab
const liveCalls = calls.items.filter(call => call.status === "in_progress");

// 3. When user clicks a call
const callDetails = await fetchCall(callId);
const transcripts = await fetchTranscripts(callId);
const events = await fetchCallEvents(callId);

// 4. Display transcript (prefer final, fallback to rough)
const roughTranscript = transcripts.find(t => t.transcript_type === "rough");
const finalTranscript = transcripts.find(t => t.transcript_type === "final");
const displayTranscript = finalTranscript || roughTranscript;

// 5. Render in chat format
if (displayTranscript?.transcript_type === "rough") {
  const content = displayTranscript.content as RoughTranscriptContent;
  // Render chat messages from content.transcripts array
} else if (displayTranscript?.transcript_type === "final") {
  const content = displayTranscript.content as FinalTranscriptContent;
  // Convert content.paragraphs to chat messages
}
```

## Transcript Data Structure Reference

### Rough Transcript Structure
```typescript
{
  transcript_type: "rough",
  provider: "livekit-realtime",
  content: {
    agent_id: string,
    room_name: string,
    total_turns: number,
    call_ended_at: string, // ISO timestamp
    transcripts: [
      {
        role: "assistant" | "user",
        speaker: "agent" | "user",
        text: string,
        timestamp: string // ISO timestamp
      }
    ]
  }
}
```

### Final Transcript Structure
```typescript
{
  transcript_type: "final",
  provider: "deepgram",
  content: {
    paragraphs: [
      {
        start: number, // seconds
        end: number, // seconds
        speaker: 0 | 1, // 0 = agent, 1 = patient
        num_words: number,
        sentences: [
          {
            start: number, // seconds
            end: number, // seconds
            text: string
          }
        ]
      }
    ]
  }
}
```

