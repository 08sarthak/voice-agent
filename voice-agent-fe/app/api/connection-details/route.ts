import { NextResponse } from 'next/server';
import { AccessToken, type AccessTokenOptions, type VideoGrant } from 'livekit-server-sdk';
import { RoomConfiguration } from '@livekit/protocol';

// NOTE: you are expected to define the following environment variables in `.env.local`:
const API_KEY = process.env.LIVEKIT_API_KEY;
const API_SECRET = process.env.LIVEKIT_API_SECRET;
const LIVEKIT_URL = process.env.LIVEKIT_URL;

// don't cache the results
export const revalidate = 0;

export type ConnectionDetails = {
  serverUrl: string;
  roomName: string;
  participantName: string;
  participantToken: string;
};

export async function POST(req: Request) {
  try {
    if (LIVEKIT_URL === undefined) {
      throw new Error('LIVEKIT_URL is not defined');
    }
    if (API_KEY === undefined) {
      throw new Error('LIVEKIT_API_KEY is not defined');
    }
    if (API_SECRET === undefined) {
      throw new Error('LIVEKIT_API_SECRET is not defined');
    }

    // Parse agent configuration from request body
    const body = await req.json();
    // Debug: log incoming body so we can confirm metadata is present
    try {
      console.log('connection-details POST body:', JSON.stringify(body));
    } catch (e) {
      console.log('connection-details POST received (could not stringify)');
    }
    const agentName: string = body?.room_config?.agents?.[0]?.agent_name;
    // optional metadata (may be a JSON string). We'll forward as RoomConfiguration.metadata
    const rawMetadata = body?.room_config?.metadata;
    let roomMetadata: string | undefined = undefined;
    if (rawMetadata !== undefined && rawMetadata !== null) {
      // if the metadata is an object, stringify it; if it's a string, keep it
      try {
        if (typeof rawMetadata === 'string') {
          // try to parse to validate JSON; if parse succeeds we'll re-stringify to normalize
          try {
            const parsed = JSON.parse(rawMetadata);
            roomMetadata = JSON.stringify(parsed);
          } catch (e) {
            // not JSON, keep as-is
            roomMetadata = rawMetadata;
          }
        } else {
          roomMetadata = JSON.stringify(rawMetadata);
        }
      } catch (e) {
        console.warn('Failed to process room_config.metadata:', e);
      }
    }

    // Try to parse metadata object (if provided) so we can forward fields to region requests
    let parsedMetadata: any = undefined;
    try {
      const raw = body?.room_config?.metadata;
      if (raw !== undefined && raw !== null) {
        if (typeof raw === 'string') {
          try {
            parsedMetadata = JSON.parse(raw);
          } catch (e) {
            // not JSON; leave undefined
            parsedMetadata = undefined;
          }
        } else if (typeof raw === 'object') {
          parsedMetadata = raw;
        }
      }
    } catch (e) {
      // ignore parse errors
      parsedMetadata = undefined;
    }

    // Generate participant token
    const participantName = 'user';
    const participantIdentity = `voice_assistant_user_${Math.floor(Math.random() * 10_000)}`;
    const roomName = `voice_assistant_room_${Math.floor(Math.random() * 10_000)}`;

    const participantToken = await createParticipantToken(
      { identity: participantIdentity, name: participantName },
      roomName,
      agentName,
      roomMetadata
    );

    // Remove adding grade, subject, chapter as query params to serverUrl and regionsUrl
    let serverUrlWithMetadata = LIVEKIT_URL;
    let regionsUrl = "https://voice-agents-8a5nf4j1.livekit.cloud/settings/regions";
    // No query param logic here

    const data: ConnectionDetails & { regionsUrl: string, grade?: string, subject?: string, chapter?: string } = {
      serverUrl: serverUrlWithMetadata,
      roomName,
      participantToken: participantToken,
      participantName,
      regionsUrl,
      grade: parsedMetadata?.grade,
      subject: parsedMetadata?.subject,
      chapter: parsedMetadata?.chapter,
    };
    const headers = new Headers({
      'Cache-Control': 'no-store',
    });
    return NextResponse.json(data, { headers });
  } catch (error) {
    if (error instanceof Error) {
      console.error(error);
      return new NextResponse(error.message, { status: 500 });
    }
  }
}

function createParticipantToken(
  userInfo: AccessTokenOptions,
  roomName: string,
  agentName?: string,
  roomMetadata?: string
): Promise<string> {
  const at = new AccessToken(API_KEY, API_SECRET, {
    ...userInfo,
    ttl: '15m',
  });
  const grant: VideoGrant = {
    room: roomName,
    roomJoin: true,
    canPublish: true,
    canPublishData: true,
    canSubscribe: true,
  };
  at.addGrant(grant);

  if (agentName) {
    const rc: any = { agents: [{ agentName }] };
    if (roomMetadata !== undefined) {
      rc.metadata = roomMetadata;
    }
    at.roomConfig = new RoomConfiguration(rc);
  }

  return at.toJwt();
}
