Agent Starter React — Architecture & Connection Flow
====================================================

This document is a Google-Docs-ready, detailed explanation of the Agent Starter React application (LiveKit voice assistant starter). It covers architecture, connection flow, token generation, WebRTC/LiveKit features, UI mapping, environment variables, and suggested diagrams.

You can copy-paste this entire Markdown file into Google Docs. Google Docs supports pasting Markdown content as plain text; for a richer import, export to HTML first (tools like Pandoc or Markdown editors can help).

---

1. Overview
-----------
- This is a Next.js frontend for a LiveKit Voice Assistant example.
- Purpose: provide a web UI that connects to LiveKit, publishes microphone/camera, receives agent audio/video/transcriptions, and uses LiveKit data channels for chat.

2. High-level architecture
--------------------------
- Client (Next.js + React)
  - UI components (media tiles, controls, chat)
  - LiveKit client (`livekit-client`, `@livekit/components-react`)
  - `Provider` component creates and manages `Room`
  - `useConnectionDetails` fetches connection details from server endpoint
- Server (Next.js API route)
  - `/api/connection-details` uses `livekit-server-sdk` to mint participant JWT tokens (secure)
  - Requires `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `LIVEKIT_URL`

3. Key files
------------
- Server-side token generation:
  - `app/api/connection-details/route.ts`
- Client-side connection requests:
  - `hooks/useConnectionDetails.ts`
- Room provider & connect:
  - `components/provider.tsx`
- UI components:
  - Media tiles: `components/livekit/media-tiles.tsx`, `video-tile.tsx`, `agent-tile.tsx`
  - Device selection: `components/livekit/device-select.tsx`
  - Control bar: `components/livekit/agent-control-bar/*`
- Utilities:
  - `lib/utils.ts` (app config fetcher)
  - `hooks/useChatAndTranscription.ts` (merges transcriptions and chat)

4. Environment variables
------------------------
- Server-side:
  - LIVEKIT_URL
  - LIVEKIT_API_KEY
  - LIVEKIT_API_SECRET
- Client-side:
  - NEXT_PUBLIC_CONN_DETAILS_ENDPOINT (optional)
  - NEXT_PUBLIC_APP_CONFIG_ENDPOINT (optional)
  - SANDBOX_ID (optional)
- Token TTL: 15 minutes (set in server token creation)

5. Connection & token generation flow (sequence)
------------------------------------------------
1. Client POSTs to /api/connection-details requesting connection details (includes optional `room_config`).
2. Server verifies env vars and creates `AccessToken` with `livekit-server-sdk` and a `VideoGrant`.
3. Server replies with `{ serverUrl, roomName, participantToken, participantName }`.
4. Client `Provider` calls `room.localParticipant.setMicrophoneEnabled(..., preConnectBuffer: true)` and `room.connect(serverUrl, participantToken)`.
5. LiveKit server authenticates token and admits participant; signaling and ICE negotiation complete.
6. Local participant publishes tracks; UI displays local and remote tracks.
7. Transcriptions and chat are delivered via LiveKit streams and data channels, accessible through `@livekit/components-react` hooks.

6. WebRTC features used
----------------------
- Microphone/camera/screen share (Tracks)
- Pre-connect buffering for audio
- Data channels for chat
- Text transcription stream (transcription segments)
- Permissions model for publish restrictions (derived from LiveKit participant permissions)

7. Component mapping (how UI maps to LiveKit functionality)
-----------------------------------------------------------
- `Provider` -> Room creation & connect
- `useConnectionDetails` -> fetches serverUrl and participantToken
- `agent-control-bar` -> toggles publish/unpublish of local tracks
- `media-tiles` & `agent-tile` -> render agent and local tracks
- `useChatAndTranscription` -> merges transcription streams + chat messages

8. Deployment notes & best practices
-----------------------------------
- Keep LiveKit API secret server-side; generate tokens server-side only.
- Consider allowing named rooms or authenticated requests to `/api/connection-details` in production.
- Token TTL is short; client refresh logic exists but ensure refresh UX is handled.
- If using LiveKit Cloud sandbox, the app can be used with sandbox-provided credentials and endpoints.

9. Suggested diagrams and mermaid snippets
-----------------------------------------
Sequence diagram (mermaid):

```mermaid
sequenceDiagram
  participant Browser
  participant NextAPI as /api/connection-details
  participant LiveKitServer
  Browser->>NextAPI: POST /api/connection-details
  NextAPI->>LiveKitServer: Create AccessToken (API_KEY/SECRET) -> JWT
  NextAPI-->>Browser: { serverUrl, participantToken }
  Browser->>LiveKitServer: room.connect(serverUrl, participantToken) (signaling)
  LiveKitServer-->>Browser: signaling responses / tracks
  Browser->>LiveKitServer: publish tracks / send data messages
  LiveKitServer-->>Browser: remote tracks, transcriptions, chat messages
```

10. Appendices
--------------
Developer setup (.env.local example):

```
LIVEKIT_API_KEY=your_key_here
LIVEKIT_API_SECRET=your_secret_here
LIVEKIT_URL=https://your-livekit-host
NEXT_PUBLIC_CONN_DETAILS_ENDPOINT=/api/connection-details
NEXT_PUBLIC_APP_CONFIG_ENDPOINT=https://example.com/config
SANDBOX_ID=
```

How to import this into Google Docs (simple):
- Option 1 (copy/paste): open this file, copy all contents, paste into a new Google Doc. Adjust headings and code blocks if needed.
- Option 2 (HTML import): convert the markdown to HTML (e.g., using a Markdown editor or Pandoc) and import the HTML into Google Docs for better formatting.

Alternative: If you want I can add an `docs/AGENT_ARCHITECTURE.html` export or convert and commit a DOCX.

---

File created: `docs/AGENT_ARCHITECTURE.md`

If you'd like, I can now:
- Also create an `docs/AGENT_ARCHITECTURE.html` (HTML export) for direct Google Docs import.
- Create a `docs/ARCHITECTURE_DIAGRAM.mmd` (mermaid) and PNG export.
- Or directly open a Google Doc with the content (requires Google API access/credentials).

Tell me which of the above you'd like next.