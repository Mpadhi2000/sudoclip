<p align="center">
  <img src="web/brand/favicon.svg" width="72" alt="SudoClip logo">
</p>

<h1 align="center">SudoClip</h1>

<p align="center">
  Paste a long video. Get captioned vertical clips you can post.<br>
  Runs on your own computer, with your own AI key.
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#features">Features</a> ·
  <a href="#tech-stack">Tech stack</a> ·
  <a href="docs/GUIDE.md">Full guide</a> ·
  <a href="RELEASE_NOTES.md">Release notes</a>
</p>

![SudoClip home page](docs/home.jpg)

SudoClip takes a YouTube, Twitch or Kick link, or a file from your computer, and looks for the parts worth watching.
It cuts them to 9:16, adds word-by-word captions and a hook at the top, and can post them to your accounts. It can
also record a live stream and make clips while the stream is still on.

## How it works

1. Paste a link or upload a video.
2. SudoClip turns the speech into text on your machine.
3. The AI you connected reads the text and picks the moments, each with a score, a title and hashtags.
4. ffmpeg cuts and captions the clips.
5. You keep, fix, download, schedule or post them.

## Features

### Clips from long videos

Choose how many clips you want, how long, and how strict to be, or leave it on automatic. You can also tell the AI
what to look for in your own words, for example "only the funny parts". If it misses something, mark that part of
the video and make the clip yourself. A video that fails can be retried with one click.

![Finished clips from one video](docs/clips.jpg)

### Captions and styles

There are 23 ready-made styles, and you can save your own. Change the font, colours, animation, heading and position,
and see the result as you go. Captions can be translated, and there are fonts for Hindi, Urdu, Cyrillic and Vietnamese.

![Caption styles](docs/styles.jpg)

### Layouts

Fill the screen, keep the whole picture over a blurred background, split two people, follow the speaker, or put the
facecam above the game. SudoClip can find the facecam by itself.

### Studio editor

Open any clip to cut it, add text, pictures, music and sound effects, or put in zooms, shakes, slow motion and a
colour look. It comes with a small library of free music and sounds.

![The Studio editor](docs/studio.jpg)

### Live clipping

SudoClip records a Twitch, Kick or YouTube stream and makes clips as it goes. It watches the loudness, the chat and
what is being said. You can clip any part from the timeline, or pause the AI and let the recording run.

### Streamers

See who is live, search for someone, and save them with their own clip settings and posting rules. SudoClip can start
recording by itself when they go live.

### Campaigns

Browse the clipping campaigns listed publicly on Content Rewards and save the ones you work on. The campaign's logo,
text and hashtags are then added to each clip you make for it. You still join the campaign on their site.

### Schedule and post

Post to YouTube, Instagram, TikTok, X, LinkedIn and Threads. Schedule one clip or many at once, move posts around on
the calendar, or let finished clips post themselves with a gap between them.

![The posting schedule](docs/schedule.jpg)

### Many accounts

Connect more than one account on the same network, such as two YouTube channels and two Instagram pages, and choose
where each clip goes. You sign in once for each account, and can disconnect any of them later. Each YouTube account
can use its own Google app, or share one.

![Several accounts connected on the Settings page](docs/accounts.jpg)

### Analytics

Views, likes and comments for what you posted to YouTube and Instagram, by day, by account and by clip.

![The Analytics page](docs/analytics.jpg)

### Several AI services

Add more than one AI service and put them in order. If the first one fails or runs out, the next one takes over. You
can also pick one for a single video. SudoClip works with Gemini, OpenAI, Grok, Groq, OpenRouter, DeepSeek, Mistral,
models on your own machine through Ollama or LM Studio, and any other service that speaks the OpenAI chat format.
The AI page shows how many requests and tokens each video used.

![Four AI services set up in order](docs/ai-services.jpg)

### Light and dark

Switch with the button in the top right corner. Until you press it, SudoClip follows your computer's setting.

![All videos in dark mode](docs/dark.jpg)

### And also

- **One owner, one login.** An email and password. If you forget the password, you reset it from the terminal.
- **Storage page.** See how much space the downloaded videos take and delete them. The clips stay.
- **Three spoken languages:** English, Arabic and Russian.
- **Works on a phone browser** too.

*The screenshots use made-up accounts, videos and numbers.*

## Install

You need Python 3.10 or newer, `ffmpeg`, and a key for an AI service (or a model running on your own machine).

| System | Get ffmpeg |
|---|---|
| Windows | `winget install Gyan.FFmpeg` |
| Mac | `brew install ffmpeg` |
| Linux | `sudo apt install ffmpeg` |

On Windows, use a short folder such as `C:\sudoclip`. A very long path can stop the speech model from loading.

```bash
git clone https://github.com/Mpadhi2000/sudoclip.git
cd sudoclip
pip install -r requirements.txt
python -m studio.server
```

The first start downloads the English speech model, about 480 MB.

Then:

1. Open http://127.0.0.1:8765 and create your login.
2. Open the **AI** page, choose your service, paste the key and press **Save and test**.
3. Go back to **Home**, paste a link and press **Make clips**.

To post clips, connect your accounts in **Settings → Connected apps**. The [guide](docs/GUIDE.md) covers that, along
with AI services, languages, storage and running it on a server.

## Tech stack

| Part | Built with |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Frontend | HTML, CSS and plain JavaScript in one file, no build step |
| Data | SQLite through SQLAlchemy, plus JSON files |
| Video | ffmpeg for cutting, captions and effects |
| Downloads | yt-dlp with Deno |
| Speech to text | sherpa-onnx, running locally on the CPU |
| Face and facecam detection | OpenCV |
| Images | Pillow, NumPy |
| AI and posting | HTTP calls through httpx, OAuth for the social accounts |

```
studio/   the server: clipping, live recording, AI, rendering, posting
web/      the whole frontend
tests/    the test suite
tools/    scripts for preparing speech models
docs/     guide and screenshots
```

## Privacy

Your videos, clips, keys and login stay in the `data` folder on your computer. Speech is turned into text there too.
The AI service you choose gets the transcript. It may also get still
frames. Gemini also gets the sound of each chosen clip, to set the cut and fix the captions; set `SUDOCLIP_LISTEN=0` to
stop that.

## Good to know

- Without a working AI key, SudoClip can't pick clips for you.
- You pay your AI service for what you use.
- Each network has its own rules and limits for apps. Google, for example, limits how many videos an app can upload a day.
- Only clip videos you own or have permission to use.

## Run the tests

```bash
python tests/run.py
```

It starts a separate copy with an empty data folder, so your own data isn't touched. No keys are needed.

## Licence

[MIT](LICENSE)
