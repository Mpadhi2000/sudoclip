# SudoClip guide

The details behind the [README](../README.md).

## Signing in

SudoClip has one owner. The first time it opens, it asks for the email and password you want to use. You stay signed in
for 30 days on each browser. Change either, or sign out, in **Settings → Login**.

**On a server**, the first visitor could be anyone, so creating the login also asks for a setup code. SudoClip prints it in
the terminal each time it starts, until there is a login.

**Forgot your password?** Press **Forgot password?** on the sign-in page. SudoClip prints your email and a random password in
the terminal it runs in. Sign in with it within 30 minutes and it becomes your password. If SudoClip runs as a service,
look in its log (`journalctl -u <your service>`, `docker logs <container>`), or run this in SudoClip's folder:

```bash
python -m studio.auth
```

Add your email (`python -m studio.auth you@example.com`) to change it too, or to make the first login without the page.

Use https on a server: without it, your password can be read on the way. Put a web server such as Caddy or nginx in front,
let it pass on `X-Forwarded-For` and `X-Forwarded-Proto`, and set `SUDOCLIP_PUBLIC_URL` to the https address.

## Free up space

**Settings → Storage** lists the full videos SudoClip downloaded, with their size. Delete one, or all of them: the clips
stay, each with a few seconds around it so it can still be re-trimmed. They can also be deleted by themselves 1, 3 or 7
days after their clips are made. To keep everything on another disk, set `SUDOCLIP_DATA` in `.env`.

## Choose your AI

SudoClip needs a chat model that can return JSON. The easy way is in the dashboard: the **AI** page. Pick the
service, paste your key, choose a model from the service's own list, then press **Save**. The key is kept in the data
folder on your machine and is never shown again.

You can add several AI services. They are asked from the top of the list down: when one fails or its limit is used up,
the next one takes over. Each can be tested, switched off, moved, changed or deleted. To use a certain one for a video,
pick it in the box where you add the video, in the clip window or in the Studio; if it fails, the others still step in.
Live recordings always follow the list.

If you prefer a file (or run a server), the same three things can go in `.env`. What is saved in the dashboard wins:

```ini
SUDOCLIP_AI_PROVIDER=gemini
SUDOCLIP_AI_MODELS=gemini-3.5-flash-lite,gemini-3.1-flash-lite
SUDOCLIP_AI_KEY=your-key-here
```

**Which Gemini model.** Older models may be refused for new keys: on the **AI** page, press **Find models** to see what
yours can use.

| `SUDOCLIP_AI_PROVIDER` | Service | Where to get a key |
|---|---|---|
| `gemini` | Google Gemini | https://aistudio.google.com/apikey |
| `openai` | OpenAI | https://platform.openai.com/api-keys |
| `xai` | Grok (xAI) | https://console.x.ai |
| `groq` | Groq | https://console.groq.com/keys |
| `openrouter` | OpenRouter (many models, one key) | https://openrouter.ai/keys |
| `deepseek` | DeepSeek | https://platform.deepseek.com/api_keys |
| `mistral` | Mistral | https://console.mistral.ai/api-keys |
| `together`, `fireworks`, `cerebras`, `nvidia` | Hosted open models | each service's own site |
| `moonshot`, `qwen` | Kimi, Qwen | each service's own site |
| `opencode` | OpenCode (paid models) | https://opencode.ai/auth |
| `lmstudio` | A model on your own machine, no key | https://lmstudio.ai |
| `ollama` | A model on your own machine, no key | https://ollama.com |
| `custom` | Any OpenAI-compatible address: also set `SUDOCLIP_AI_BASE_URL` | |

- `SUDOCLIP_AI_MODELS` is the model id exactly as the service names it. Model names change often, so check the
  service's current list. Several ids separated by commas are tried in order, which gives you a fallback.
- A fast, inexpensive model is the right choice. A one-hour video is read in about four requests.
- You pay the AI service directly for what you use. The **AI** page in the app shows how many requests and
  tokens each video took.
- Speech to text runs on your own machine. Gemini still gets the sound of each chosen clip, to set the exact cut and
  fix its captions; `SUDOCLIP_LISTEN=0` turns that off.

### Videos in Arabic

SudoClip hears English by default. To clip videos in Arabic, add the Arabic speech model once in
**Settings → Speech models** (about 107 MB), or choose **Arabic** under Options when adding a video and SudoClip
offers to download it. Set a creator's language on their Setup page so their live recordings use it too.
It understands Modern Standard Arabic and everyday dialects, and the AI turns English words said in between
back into English. Captions on the clips are in English.

### Videos and streams in Russian

Choose **Russian** in the same places (Options, a creator's Setup, or **Settings → Speech models**). Russian is
heard with GigaAM v3 by Sber (about 170 MB), which also puts in punctuation and capital letters. Captions, headings,
titles and hashtags stay in Russian, in Cyrillic letters. A caption font without Cyrillic letters is swapped for the
closest one that has them (Montserrat, Oswald or Russo One), for Russian text only. On a live stream, saying
"клипни", "клипайте", "заклипайте" and the like works like "clip it". "Клип" on its own does not, since it can mean
a music video.

## Settings

Everything is set through environment variables, normally in a `.env` file in the SudoClip folder.
[`.env.example`](../.env.example) lists every setting with a short explanation. The ones that matter first:

| Setting | What it is for |
|---|---|
| `SUDOCLIP_AI_PROVIDER`, `SUDOCLIP_AI_MODELS`, `SUDOCLIP_AI_KEY` | The AI that picks clips and writes titles (or set it in the dashboard) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional: connecting YouTube (or set it in the dashboard) |
| `SUDOCLIP_DATA` | Where videos, clips and the database are kept (default `./data`) |
| `ZERNIO_API_KEY` | Post through Zernio with one key (see [Posting your clips](#posting-your-clips)) |

`.env`, the `secrets/` folder and all user data are ignored by git. Keep keys there, never in the code.

## Posting your clips

SudoClip can post finished clips for you, by hand, on a schedule, or by itself as they are made. There are two ways to
set it up. Both stay available, and you can use them side by side.

### Your own apps: free, nobody in between

In **Settings → Connected apps**, press **Set up** beside a network and follow the steps. For YouTube:

1. In [Google Cloud](https://console.cloud.google.com/apis/credentials), create a project and turn on **YouTube Data API v3**.
2. Under **Google Auth Platform, Audience**, choose **External** and press **Publish app**. While the app is in testing,
   Google signs you out every 7 days.
3. Create an **OAuth client ID** of type **Web application**, and add the redirect address SudoClip shows you.
4. Paste its Client ID and secret in SudoClip, press **Save**, then **Connect**. Google warns that the app isn't verified:
   it is your own, so press **Advanced** and continue.

Google allows about 100 uploads a day for each project, free of charge.

**More than one Google account:** press **Add another**. Paste the Client ID and Client secret of the other
account's Google app, or press **Use my saved app instead**: one app can sign in many accounts.
If Google says **Access blocked**, open **Audience**. If the app is **Internal**, press **Make external**. If it is in testing,
add that email under **Test users**, or publish the app.

### Or Zernio: one key for six networks

[Zernio][zernio] posts to YouTube, Instagram, TikTok, X, LinkedIn and Threads through one API
key, so you don't have to register a developer app with each network. The first 2 connected accounts are free; after
that Zernio charges for each account, not for each upload.

1. [Get a free key from Zernio][zernio]: https://zernio.com
2. Connect your accounts on zernio.com.
3. In SudoClip, open **Settings → Connected apps**, paste the key and press **Save**. Your accounts appear by themselves.

## Buffered quality review (optional)

Off by default. Turn it on for a streamer under their settings, **How the AI decides**. Instead of reacting to
jumps and phrases, SudoClip waits for a batch of 10 to 15 minutes, looks at frames and the transcript together, and
makes at most one clip, only when two checks approve it. Many batches give no clip. It uses your own score,
length and clips-per-hour settings. It needs an AI model that can look at pictures, and sends frames of the stream
to your AI service, which usually costs more per check than words alone. The AI sees still frames, not video, so it
can miss quick or quiet moments. A moment already clipped by hand is not clipped again.

[zernio]: https://zernio.com
