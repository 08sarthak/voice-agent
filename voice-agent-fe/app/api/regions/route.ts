import { NextResponse } from 'next/server';

// don't cache the results
export const revalidate = 0;

const DEFAULT_REGIONS_BASE = 'https://voice-agents-8a5nf4j1.livekit.cloud/settings/regions';

export async function POST(req: Request) {
  try {
    // COMMENTED OUT: Original code that was causing "unauthorized" error
    // const body = await req.json().catch(() => ({}));
    // const grade: string | undefined = body?.grade;
    // const subject: string | undefined = body?.subject;
    // const chapter: string | undefined = body?.chapter;
    // const baseUrl: string = body?.baseUrl || DEFAULT_REGIONS_BASE;

    // const url = new URL(baseUrl);
    // if (grade) url.searchParams.set('grade', String(grade));
    // if (subject) url.searchParams.set('subject', String(subject));
    // if (chapter) url.searchParams.set('chapter', String(chapter));

    // const upstream = await fetch(url.toString(), { cache: 'no-store' });
    // const data = await upstream.json();
    // const headers = new Headers({ 'Cache-Control': 'no-store' });
    // return NextResponse.json(data, { headers });

    // NEW: Return a default regions response instead of calling the external API
    // This avoids the unauthorized error since we don't have API credentials for regions
    const defaultRegions = {
      regions: [
        {
          name: "India",
          url: "wss://voice-agents-8a5nf4j1.livekit.cloud"
        }
      ]
    };
    
    const headers = new Headers({ 'Cache-Control': 'no-store' });
    return NextResponse.json(defaultRegions, { headers });
  } catch (error) {
    if (error instanceof Error) {
      console.error('regions POST error:', error);
      return new NextResponse(error.message, { status: 500 });
    }
    return new NextResponse('Unknown error', { status: 500 });
  }
}


