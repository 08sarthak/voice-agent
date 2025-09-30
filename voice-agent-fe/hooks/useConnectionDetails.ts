import { useCallback, useEffect, useState } from 'react';
import { decodeJwt } from 'jose';
import { ConnectionDetails } from '@/app/api/connection-details/route';
import { AppConfig } from '@/lib/types';

const ONE_MINUTE_IN_MILLISECONDS = 60 * 1000;

export default function useConnectionDetails(appConfig: AppConfig) {
  // Generate room connection details, including:
  //   - A random Room name
  //   - A random Participant name
  //   - An Access Token to permit the participant to join the room
  //   - The URL of the LiveKit server to connect to
  //
  // In real-world application, you would likely allow the user to specify their
  // own participant name, and possibly to choose from existing rooms to join.

  const [connectionDetails, setConnectionDetails] = useState<ConnectionDetails | null>(null);

  const fetchConnectionDetails = useCallback(async () => {
    setConnectionDetails(null);
    // Call backend running on localhost:8000
    const url = new URL('/start-session', 'http://localhost:8000');

    let data: ConnectionDetails;
    try {
      // Prepare request body for backend
      const requestBody = {
        grade: appConfig.grade || '',
        subject: appConfig.subject || '',
        chapter: appConfig.chapter || '',
        roomName: `voice_assistant_room_${Math.floor(Math.random() * 10_000)}`
      };
      
      // debug outgoing payload in browser console during development
      try {
        // tslint:disable-next-line:no-console
        console.log('Current appConfig values:', { grade: appConfig.grade, subject: appConfig.subject, chapter: appConfig.chapter });
        console.log('POST', url.toString(), 'body:', requestBody);
      } catch (e) {}

      const res = await fetch(url.toString(), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(requestBody),
      });
      
      if (!res.ok) {
        throw new Error(`Backend request failed: ${res.status} ${res.statusText}`);
      }
      
      // Backend returns just the token, we need to construct ConnectionDetails
      const token = await res.text();
      
      // Construct ConnectionDetails object that frontend expects
      data = {
        serverUrl: process.env.NEXT_PUBLIC_LIVEKIT_URL || 'wss://voice-agents-8a5nf4j1.livekit.cloud',
        roomName: requestBody.roomName,
        participantName: 'user',
        participantToken: token,
      };
    } catch (error) {
      console.error('Error fetching connection details:', error);
      throw new Error('Error fetching connection details!');
    }

    setConnectionDetails(data);
    return data;
  }, [appConfig.grade, appConfig.subject, appConfig.chapter]);

  // COMMENTED OUT: Auto-fetch on mount - this was causing API calls on page reload
  // useEffect(() => {
  //   fetchConnectionDetails();
  // }, [fetchConnectionDetails]);

  const isConnectionDetailsExpired = useCallback(() => {
    const token = connectionDetails?.participantToken;
    if (!token) {
      return true;
    }

    const jwtPayload = decodeJwt(token);
    if (!jwtPayload.exp) {
      return true;
    }
    const expiresAt = new Date(jwtPayload.exp * 1000 - ONE_MINUTE_IN_MILLISECONDS);

    const now = new Date();
    return expiresAt <= now;
  }, [connectionDetails?.participantToken]);

  const existingOrRefreshConnectionDetails = useCallback(async () => {
    if (isConnectionDetailsExpired() || !connectionDetails) {
      return fetchConnectionDetails();
    } else {
      return connectionDetails;
    }
  }, [connectionDetails, fetchConnectionDetails, isConnectionDetailsExpired]);

  // Function to fetch connection details with a specific config (for immediate use)
  const fetchConnectionDetailsWithConfig = useCallback(async (config: AppConfig) => {
    setConnectionDetails(null);
    // Call backend running on localhost:8000
    const url = new URL('/start-session', 'http://localhost:8000');

    let data: ConnectionDetails;
    try {
      // Prepare request body for backend
      const requestBody = {
        grade: config.grade || '',
        subject: config.subject || '',
        chapter: config.chapter || '',
        roomName: `voice_assistant_room_${Math.floor(Math.random() * 10_000)}`
      };
      
      // debug outgoing payload in browser console during development
      try {
        // tslint:disable-next-line:no-console
        console.log('Current config values:', { grade: config.grade, subject: config.subject, chapter: config.chapter });
        console.log('POST', url.toString(), 'body:', requestBody);
      } catch (e) {}

      const res = await fetch(url.toString(), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(requestBody),
      });
      
      if (!res.ok) {
        throw new Error(`Backend request failed: ${res.status} ${res.statusText}`);
      }
      
      // Backend returns just the token, we need to construct ConnectionDetails
      const token = await res.text();
      
      // Construct ConnectionDetails object that frontend expects
      data = {
        serverUrl: process.env.NEXT_PUBLIC_LIVEKIT_URL || 'wss://voice-agents-8a5nf4j1.livekit.cloud',
        roomName: requestBody.roomName,
        participantName: 'user',
        participantToken: token,
      };
    } catch (error) {
      console.error('Error fetching connection details:', error);
      throw new Error('Error fetching connection details!');
    }

    setConnectionDetails(data);
    return data;
  }, []);

  return {
    connectionDetails,
    refreshConnectionDetails: fetchConnectionDetails,
    existingOrRefreshConnectionDetails,
    fetchConnectionDetailsWithConfig,
  };
}
