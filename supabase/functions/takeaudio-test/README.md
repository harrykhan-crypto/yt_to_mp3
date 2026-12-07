# takeaudio-test (Supabase Edge Function experiment)

Checks whether a Supabase Edge Function can get a YouTube audio stream within
Supabase's limits (2s CPU, 256MB memory, 150s on the free plan) and pass it on.
It does not convert anything and is not used by the live site.

## Deploy from the Supabase dashboard
1. Edge Functions → Deploy a new function → Via Editor.
2. Name it `takeaudio-test`, paste `index.ts`, Deploy.
3. In the function's settings, turn off JWT verification so a browser can open it.

## Try it
- Report: `https://<project-ref>.supabase.co/functions/v1/takeaudio-test?v=https://youtu.be/jNQXAC9IVRw`
- Download the audio: add `&download=1`
- One client only: add `&client=TV` (WEB, MWEB, TV, ANDROID, IOS)

The report lists every YouTube client tried, how long each step took, and
whether YouTube actually served the file (`stream_status` 200/206).
