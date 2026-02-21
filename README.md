# /idiotcheck Bot

Analyzes Slack messages for conversational anti-patterns with optional humorous
"roast" output. Ephemeral by default — only you see it until you publish.

---

## Setup

### 1. Install dependencies

```bash
cd ~/Desktop/idiotcheck-bot
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Then edit .env with your keys (see below)
```

### 3. Create a Slack App

1. Go to **https://api.slack.com/apps** → **Create New App** → **From scratch**
2. Name it `Idiotcheck Bot`, pick your workspace

#### OAuth & Permissions → Bot Token Scopes
Add these scopes:
- `channels:history`
- `groups:history`
- `im:history`
- `chat:write`
- `chat:write.public`
- `commands`

Then click **Install to Workspace** and copy the **Bot User OAuth Token** → `SLACK_BOT_TOKEN` in `.env`

From **Basic Information → App Credentials**, copy **Signing Secret** → `SLACK_SIGNING_SECRET` in `.env`

### 4. Get your Anthropic API key

Go to **https://console.anthropic.com** → API Keys → create one → `ANTHROPIC_API_KEY` in `.env`

### 5. Start ngrok

In a separate terminal:
```bash
ngrok http 3000
```
Copy the `https://xxxx.ngrok-free.app` URL.

### 6. Configure Slack App URLs

Back in the Slack App dashboard:

**Interactivity & Shortcuts**
- Turn on Interactivity
- Request URL: `https://xxxx.ngrok-free.app/slack/events`

**Slash Commands → Create New Command**
- Command: `/idiotcheck`
- Request URL: `https://xxxx.ngrok-free.app/slack/events`
- Short Description: `Analyze a message for communication anti-patterns`
- Usage Hint: `[this | thread | last N | draft <text>]`

Reinstall the app if prompted.

### 7. Run the bot

```bash
source .venv/bin/activate
python app.py
```

---

## Usage

| Command | Action |
|---|---|
| `/idiotcheck` or `/idiotcheck this` | Analyze the most recent message in the channel |
| `/idiotcheck thread` | Analyze the entire thread (run from inside a thread) |
| `/idiotcheck last 10` | Analyze the last 10 channel messages |
| `/idiotcheck draft Your text here` | Analyze a draft before you send it |

After running any command:
1. You'll see a **private preview** with detected signals and confidence scores
2. Select a roast level: No Roast / Mild Salsa / Hot Jalapeño / Fire Alarm Level 10
3. Preview updates instantly
4. Click **Publish to Thread** to post it (or **Cancel** to dismiss)

---

## Signal Taxonomy

| Category | Signals |
|---|---|
| Coordination Failures | Missing owner, ambiguous request, no timeline, conflicting directives |
| Reasoning Failures | Assertion without support, non sequiturs, overgeneralization, inconsistent premises |
| Social Friction | Passive aggression, escalation language, control phrasing, dismissive tone |
| Noise Injection | Unnecessary urgency, redundant messaging, excess verbosity, topic drift |

---

## Architecture

```
app.py          Slack Bolt + Flask server, command/action handlers
analyzer.py     Claude API (claude-opus-4-6) message analysis
blocks.py       Slack Block Kit builders (ephemeral + published)
state.py        Thread-safe in-memory session store
```

State is in-memory — it resets when the server restarts. For production,
replace `StateStore` in `state.py` with Redis or a database.
