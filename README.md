# Quiz Bot

A Telegram quiz bot that turns `.txt` question files into native Telegram quiz polls with explanations.

## Features

- Parses **NEW_FORMATE** (question + 😂 separator + options + `Ex:`)
- Parses **OLD_FORMATE 1 & 2** (`Q.n)` style with inline numbered statements)
- Sends each question as a **native Telegram quiz poll**
- Sends the **full explanation as a separate message** after each answer
- Up to **300 questions** per file
- Single-user / private — only you can use the bot
- Deployable on **Vercel** (serverless, free tier)

## Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Show all available commands |
| `/quiz` | Start the loaded quiz |
| `/stop` | Stop the current quiz |
| `/skip` | Skip the current question (shows explanation) |
| `/score` | Show your current score |
| `/status` | Show quiz progress |
| `/reset` | Clear all loaded data |

## Question File Formats

### NEW_FORMATE

```
Q1. Question text (can be multi-line)
1. Sub-point one
2. Sub-point two
How many of the above are correct?
😂
Option A
Option B
Option C ✅
Option D
Ex: Full explanation here…
```

### OLD_FORMATE 1 & 2

```
Q.1) Full question with 1️⃣ statement one 2️⃣ statement two 3️⃣ statement three
Option A
Option B ✅
Option C
Option D
Ex: Full explanation here…
```

The option marked with **✅** is the correct answer.

---

## Setup & Deployment

### Step 1 — Create your bot

1. Open Telegram and message **@BotFather**
2. Send `/newbot` and follow the prompts
3. Copy the **bot token** you receive

### Step 2 — Get your Telegram user ID

1. Message **@userinfobot** on Telegram
2. It will reply with your numeric user ID

### Step 3 — Deploy to Vercel

1. Push this repo to **GitHub** (or fork it)
2. Go to [vercel.com](https://vercel.com) → **New Project** → Import your repo
3. In **Environment Variables** add:
   - `BOT_TOKEN` = your bot token from Step 1
   - `ALLOWED_USER_ID` = your numeric user ID from Step 2
   - *(optional)* `WEBHOOK_SECRET` = any random string for extra security
4. Click **Deploy**
5. Copy your Vercel URL (e.g. `https://your-app.vercel.app`)

### Step 4 — Register the webhook

Open this URL in your browser **once** (replace placeholders):

```
https://api.telegram.org/bot<BOT_TOKEN>/setWebhook?url=https://<YOUR-APP>.vercel.app/api/webhook
```

If you set `WEBHOOK_SECRET`, append `&secret_token=<YOUR_SECRET>` to that URL.

You should see `{"ok":true,"result":true,"description":"Webhook was set"}`.

### Step 5 — Test it

1. Open Telegram and find your bot
2. Send `/start`
3. Upload a `.txt` question file
4. Send `/quiz`

---

## Local Testing (optional)

```bash
pip install -r requirements.txt
cp .env.example .env
# Fill in BOT_TOKEN and ALLOWED_USER_ID in .env

# Use ngrok or similar to expose localhost
ngrok http 5000

# Set webhook to your ngrok URL:
# https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://xxxx.ngrok.io/api/webhook

# Run Flask locally
FLASK_APP=api/webhook.py flask run --port 5000
```

---

## Notes

- State is stored in `/tmp` on Vercel. If the serverless function instance recycles (cold start), you just re-upload your `.txt` file and `/quiz` again — no data is lost permanently.
- Question text and options are automatically truncated to Telegram's limits (300 / 100 chars). Watermark text from test-series PDFs is stripped automatically.
- The bot handles explanations longer than 4096 characters by splitting them into multiple messages.
