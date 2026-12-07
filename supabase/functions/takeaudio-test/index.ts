// TakeAudio: Supabase Edge Function experiment.
//
// Question this answers: can a Supabase Edge Function get a YouTube audio
// stream (within its 2s CPU / 256MB / 150s limits) and pass the bytes on to
// the browser? If yes, the browser could turn it into MP3 itself.
//
//   GET ?v=<YouTube link or id>              -> JSON report, one entry per client tried
//   GET ?v=<link>&download=1                  -> streams the audio file (m4a/webm)
//   optional &client=WEB  (try only that client)
import { Innertube, Platform } from "npm:youtubei.js@18.3.0";

// YouTube.js builds a small script from YouTube's player JS that ends in
// `return process(...)`. Running it gives the deciphered n/sig values.
Platform.load({
  ...Platform.shim,
  eval: (data: { output: string }) => new Function(data.output)(),
});

const CLIENTS = ["WEB", "MWEB", "TV", "ANDROID", "IOS"] as const;
type Client = typeof CLIENTS[number];

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type",
  "Access-Control-Expose-Headers": "content-disposition, content-length",
};

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body, null, 2), {
    status,
    headers: { ...CORS, "Content-Type": "application/json" },
  });
}

function videoId(input: string): string | null {
  const s = input.trim();
  if (/^[\w-]{11}$/.test(s)) return s;
  const m = s.match(/(?:v=|youtu\.be\/|\/shorts\/|\/embed\/|\/live\/)([\w-]{11})/);
  return m ? m[1] : null;
}

let yt: Innertube | null = null;
async function session() {
  if (!yt) yt = await Innertube.create({ retrieve_player: true, generate_session_locally: true });
  return yt;
}

type Attempt = {
  client: Client;
  ok: boolean;
  ms: Record<string, number>;
  error?: string;
  playability?: string;
  format?: Record<string, unknown>;
  stream_status?: number;
  url?: string;
};

async function tryClient(id: string, client: Client): Promise<Attempt> {
  const ms: Record<string, number> = {};
  let t = performance.now();
  const lap = (name: string) => {
    const now = performance.now();
    ms[name] = Math.round(now - t);
    t = now;
  };
  const a: Attempt = { client, ok: false, ms };
  try {
    const y = await session();
    lap("session");
    const info = await y.getBasicInfo(id, { client });
    lap("info");
    a.playability = info.playability_status?.status;
    const f = info.chooseFormat({ type: "audio", quality: "best" });
    a.format = {
      itag: f.itag, mime: f.mime_type, bitrate: f.bitrate, size: f.content_length,
    };
    const url = await f.decipher(y.session.player);
    lap("decipher");
    // Ask for the first 1KB only, to see whether YouTube really serves the file to us.
    const r = await fetch(url, { headers: { Range: "bytes=0-1023" } });
    await r.body?.cancel();
    lap("stream_check");
    a.stream_status = r.status;
    a.ok = r.status === 200 || r.status === 206;
    if (a.ok) a.url = url;
    (a as Record<string, unknown>).title = info.basic_info.title;
    (a as Record<string, unknown>).author = info.basic_info.author;
    (a as Record<string, unknown>).duration = info.basic_info.duration;
  } catch (e) {
    lap("failed_after");
    a.error = e instanceof Error ? e.message : String(e);
  }
  return a;
}

// Fetch in 10MB ranges: YouTube slows down single big requests.
function proxy(url: string, size: number): ReadableStream<Uint8Array> {
  const CHUNK = 10 * 1024 * 1024;
  let start = 0;
  return new ReadableStream({
    async pull(ctrl) {
      if (start >= size) return ctrl.close();
      const end = Math.min(start + CHUNK, size) - 1;
      const r = await fetch(url, { headers: { Range: `bytes=${start}-${end}` } });
      if (!r.ok || !r.body) return ctrl.error(new Error(`YouTube returned ${r.status}`));
      const reader = r.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        ctrl.enqueue(value);
      }
      start = end + 1;
    },
  });
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  const q = new URL(req.url).searchParams;
  const id = videoId(q.get("v") ?? "");
  if (!id) return json({ error: "Add ?v=<YouTube link or video id>" }, 400);

  const only = q.get("client")?.toUpperCase() as Client | undefined;
  const clients = only && CLIENTS.includes(only) ? [only] : [...CLIENTS];
  const started = performance.now();
  const attempts: Attempt[] = [];
  for (const c of clients) {
    const a = await tryClient(id, c);
    attempts.push(a);
    if (a.ok) break;
  }
  const win = attempts.find((a) => a.ok);

  if (q.get("download") === "1") {
    if (!win?.url) return json({ error: "No client could get the audio", attempts }, 502);
    const size = Number(win.format?.size) || 0;
    const mime = String(win.format?.mime ?? "audio/mp4");
    const ext = mime.includes("webm") ? "webm" : "m4a";
    const body = size ? proxy(win.url, size) : (await fetch(win.url)).body;
    const headers: Record<string, string> = {
      ...CORS,
      "Content-Type": mime.split(";")[0],
      "Content-Disposition": `attachment; filename="${id}.${ext}"`,
    };
    if (size) headers["Content-Length"] = String(size);
    return new Response(body, { headers });
  }

  for (const a of attempts) delete a.url; // don't print signed links
  return json({
    video: id,
    works: !!win,
    winning_client: win?.client ?? null,
    total_ms: Math.round(performance.now() - started),
    attempts,
  }, win ? 200 : 502);
});
