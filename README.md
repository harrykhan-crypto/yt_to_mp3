# TakeAudio by Harry Khan

*Take your audio, fast and easy.* YouTube link paste karo, MP3 ya MP4 chuno, download karo.
Koi sign-up nahi. Har visitor ek ghante mein 15 conversions kar sakta hai.
MP3 files mein gaane ka naam, artist aur cover photo andar hi hota hai.

## Deploy (ethiodeploy / Fly.io)

1. ethiodeploy dashboard → **Launch from GitHub** → repo `yt_to_mp3` chunein.
2. **Machine** → `512MB` chunein (256MB par MP4 crash ho sakta hai).
3. **Environment variables** mein daalein:
   | Naam | Value | Zaroori? |
   |---|---|---|
   | `YT_COOKIES` | neeche dekhein | sirf agar YouTube block kare |
4. **Deploy** dabayein. 2–4 minute mein link mil jayega.
5. Link sab ko bhej dein.

Phone par: Chrome mein site kholo → menu → **Add to Home screen**. Is ke baad YouTube app
mein **Share → TakeAudio** daba kar link seedha app mein aa jayega.

## Agar "YouTube blocked the server" aaye

Server mein **PO token helper** laga hua hai (bgutil-ytdlp-pot-provider), jo YouTube ko
sabit karta hai ke request bot ki nahi. Ye chal raha hai ya nahi, dekhne ke liye
`/healthz` kholein: `"pot": true` hona chahiye.

Agar phir bhi block aaye to cookies bhi daal dein:

1. Ek **naya, fazool Google account** banayein (apna asli account kabhi na use karein).
2. Chrome ki Incognito window mein us account se youtube.com par login karein.
3. "Get cookies.txt LOCALLY" extension se youtube.com ki cookies export karein.
4. Poori file ka text copy karke ethiodeploy mein `YT_COOKIES` variable mein paste karein, phir dobara deploy karein.

## Agar sab kuch achanak kaam karna band kar de

YouTube aksar apni site badalta hai. Iska hal hota hai **yt-dlp** ko update karna:
`requirements.txt` mein `yt-dlp[default]==...` ka version naya karein
([releases](https://github.com/yt-dlp/yt-dlp/releases)) aur dobara deploy karein.

## Settings

| Variable | Default | Kaam |
|---|---|---|
| `YT_COOKIES` | — | YouTube cookies.txt ka text |
| `DATA_DIR` | `/tmp/tunegrab` | files kahan rakhni hain |

Limits: MP3 zyada se zyada 2 ghante, MP4 1 ghanta. Ek waqt mein 2 conversions.
Har IP: 15 conversions aur 120 link checks ek ghante mein.
Files 1 ghante baad delete ho jati hain.

## Developers

```bash
pip install -r requirements-dev.txt
pytest
uvicorn app.main:create_app --factory --reload --port 8080
```
Local run ke liye `ffmpeg` aur `deno` install hone chahiye.

---
Developed by **Hasnain Maqsood** · © 2026 TakeAudio · All rights reserved
