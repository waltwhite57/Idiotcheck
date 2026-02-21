"""
/idiotcheck Slack Bot
Analyzes Slack messages for conversational anti-patterns with optional roast output.
"""
import os
import re
import threading

from dotenv import load_dotenv
from flask import Flask, request
from slack_bolt import App
from slack_bolt.adapter.flask import SlackRequestHandler

load_dotenv()

from analyzer import analyze_messages
from blocks import build_ephemeral_blocks, build_modal_view, build_published_blocks
from state import state_store

slack_app = App(
    token=os.environ["SLACK_BOT_TOKEN"],
    signing_secret=os.environ["SLACK_SIGNING_SECRET"],
)

flask_app = Flask(__name__)
handler = SlackRequestHandler(slack_app)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _is_human_message(m: dict) -> bool:
    """Return True only for genuine human-authored messages."""
    return bool(m.get("text")) and not m.get("bot_id") and not m.get("subtype")


def fetch_channel_messages(client, channel_id: str, n: int = 1) -> list[dict]:
    result = client.conversations_history(channel=channel_id, limit=max(n * 3, 30))
    msgs = [m for m in result["messages"] if _is_human_message(m)]
    return msgs[:n]


def fetch_thread_messages(client, channel_id: str, thread_ts: str) -> list[dict]:
    result = client.conversations_replies(channel=channel_id, ts=thread_ts)
    return [m for m in result["messages"] if _is_human_message(m)]


def parse_command(text: str, client, command: dict):
    channel_id = command["channel_id"]
    user_id = command["user_id"]
    thread_ts = command.get("thread_ts")

    text = text.strip().lower() if text else ""

    if text in ("", "this"):
        if thread_ts:
            msgs = fetch_thread_messages(client, channel_id, thread_ts)
            return (msgs[-1:] if msgs else None), ("No messages found in this thread." if not msgs else None)
        msgs = fetch_channel_messages(client, channel_id, n=1)
        return (msgs, None) if msgs else (None, "No recent messages found.")

    if text == "thread":
        if not thread_ts:
            return None, "Run `/idiotcheck thread` from *within a thread*."
        msgs = fetch_thread_messages(client, channel_id, thread_ts)
        return (msgs, None) if msgs else (None, "No messages found in this thread.")

    m = re.fullmatch(r"last\s+(\d+)", text)
    if m:
        n = min(int(m.group(1)), 50)
        msgs = fetch_channel_messages(client, channel_id, n=n)
        return (msgs, None) if msgs else (None, "No recent messages found.")

    if text.startswith("draft"):
        draft_text = text[5:].strip()
        if not draft_text:
            return None, "Include your draft: `/idiotcheck draft Your message here`"
        return [{"text": draft_text, "user": user_id}], None

    return None, (
        "Usage: `/idiotcheck [this | thread | last N | draft <text>]`\n"
        "• `this` — most recent message\n"
        "• `thread` — whole thread (run from inside a thread)\n"
        "• `last 10` — last 10 channel messages\n"
        "• `draft Your text` — analyze before sending"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Slash command
# ─────────────────────────────────────────────────────────────────────────────

@slack_app.command("/idiotcheck")
def handle_idiotcheck(ack, respond, command, client, logger):
    ack()  # Must return within 3 seconds — everything else runs in background
    threading.Thread(
        target=_run_analysis,
        args=(respond, command, client, logger),
        daemon=True,
    ).start()


def _run_analysis(respond, command, client, logger):
    text = command.get("text", "")
    channel_id = command["channel_id"]
    user_id = command["user_id"]

    messages, error = parse_command(text, client, command)

    if error:
        respond(text=error, response_type="ephemeral")
        return

    if not messages:
        respond(text="No messages found to analyze.", response_type="ephemeral")
        return

    respond(text=":hourglass_flowing_sand: Analyzing…", response_type="ephemeral")

    try:
        analysis = analyze_messages(messages)
    except Exception as exc:
        logger.error(f"Analysis error: {exc}", exc_info=True)
        respond(
            text=":x: Analysis failed. Check your `ANTHROPIC_API_KEY` and try again.",
            response_type="ephemeral",
            replace_original=True,
        )
        return

    state_store.set(user_id, channel_id, {
        "analysis": analysis,
        "thread_ts": command.get("thread_ts"),
        "channel_id": channel_id,
        "selected_roast": "none",
    })

    blocks = build_ephemeral_blocks(analysis, selected_roast="none")
    respond(
        replace_original=True,
        response_type="ephemeral",
        blocks=blocks,
        text="Idiotcheck Analysis Preview",
    )


# ─────────────────────────────────────────────────────────────────────────────
# Action: roast level changed
# ─────────────────────────────────────────────────────────────────────────────

@slack_app.action("select_roast")
def handle_roast_selection(ack, body, respond, logger):
    ack()

    user_id = body["user"]["id"]
    channel_id = body["container"].get("channel_id", "")
    selected_roast = body["actions"][0]["selected_option"]["value"]

    state = state_store.get(user_id, channel_id)
    if state is None:
        respond(text=":warning: Session expired. Run `/idiotcheck` again.", replace_original=True)
        return

    state_store.update(user_id, channel_id, selected_roast=selected_roast)
    blocks = build_ephemeral_blocks(state["analysis"], selected_roast=selected_roast)
    respond(replace_original=True, response_type="ephemeral", blocks=blocks, text="Idiotcheck Analysis Preview")


# ─────────────────────────────────────────────────────────────────────────────
# Action: publish
# ─────────────────────────────────────────────────────────────────────────────

@slack_app.action("publish_thread")
def handle_publish(ack, body, respond, client, logger):
    ack()

    user_id = body["user"]["id"]
    channel_id = body["container"].get("channel_id", "")

    state = state_store.get(user_id, channel_id)
    if state is None:
        respond(text=":warning: Session expired. Run `/idiotcheck` again.", replace_original=True)
        return

    blocks = build_published_blocks(state["analysis"], state.get("selected_roast", "none"))

    try:
        client.chat_postMessage(
            channel=channel_id,
            thread_ts=state.get("thread_ts"),
            blocks=blocks,
            text="Idiotcheck analysis",
        )
        state_store.delete(user_id, channel_id)
        respond(delete_original=True)
    except Exception as exc:
        logger.error(f"Publish error: {exc}", exc_info=True)
        respond(text=f":x: Could not publish: `{exc}`", replace_original=True)


# ─────────────────────────────────────────────────────────────────────────────
# Action: cancel
# ─────────────────────────────────────────────────────────────────────────────

@slack_app.action("cancel_preview")
def handle_cancel(ack, body, respond):
    ack()
    user_id = body["user"]["id"]
    channel_id = body["container"].get("channel_id", "")
    state_store.delete(user_id, channel_id)
    respond(delete_original=True)


# ─────────────────────────────────────────────────────────────────────────────
# Message shortcut
# ─────────────────────────────────────────────────────────────────────────────

@slack_app.shortcut("idiotcheck_message")
def handle_message_shortcut(ack, shortcut, client, logger):
    ack()

    user_id = shortcut["user"]["id"]
    channel_id = shortcut["channel"]["id"]
    message = shortcut["message"]

    # Open a loading modal immediately (trigger_id expires in 3 seconds)
    loading_view = {
        "type": "modal",
        "callback_id": "idiotcheck_modal_submit",
        "private_metadata": f"{user_id}:{channel_id}",
        "title": {"type": "plain_text", "text": "Idiotcheck"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [{
            "type": "section",
            "text": {"type": "mrkdwn", "text": ":hourglass_flowing_sand: Analyzing message…"},
        }],
    }

    result = client.views_open(trigger_id=shortcut["trigger_id"], view=loading_view)
    view_id = result["view"]["id"]

    threading.Thread(
        target=_run_shortcut_analysis,
        args=(message, channel_id, user_id, client, logger, view_id),
        daemon=True,
    ).start()


def _run_shortcut_analysis(message, channel_id, user_id, client, logger, view_id):
    try:
        analysis = analyze_messages([message])
    except Exception as exc:
        logger.error(f"Shortcut analysis error: {exc}", exc_info=True)
        client.views_update(
            view_id=view_id,
            view={
                "type": "modal",
                "callback_id": "idiotcheck_modal_submit",
                "private_metadata": f"{user_id}:{channel_id}",
                "title": {"type": "plain_text", "text": "Idiotcheck"},
                "close": {"type": "plain_text", "text": "Close"},
                "blocks": [{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": ":x: Analysis failed. Check your `ANTHROPIC_API_KEY` and try again."},
                }],
            },
        )
        return

    state_store.set(user_id, channel_id, {
        "analysis": analysis,
        "thread_ts": message.get("ts"),
        "channel_id": channel_id,
        "selected_roast": "none",
    })

    modal = build_modal_view(analysis, "none", private_metadata=f"{user_id}:{channel_id}")
    client.views_update(view_id=view_id, view=modal)


# ─────────────────────────────────────────────────────────────────────────────
# Modal: roast level changed
# ─────────────────────────────────────────────────────────────────────────────

@slack_app.action("modal_roast_select")
def handle_modal_roast_change(ack, body, client):
    ack()

    private_metadata = body["view"]["private_metadata"]
    user_id, channel_id = private_metadata.split(":", 1)
    selected_roast = body["actions"][0]["selected_option"]["value"]

    state = state_store.get(user_id, channel_id)
    if state is None:
        return

    state_store.update(user_id, channel_id, selected_roast=selected_roast)
    modal = build_modal_view(state["analysis"], selected_roast, private_metadata=private_metadata)
    client.views_update(view_id=body["view"]["id"], view=modal)


# ─────────────────────────────────────────────────────────────────────────────
# Modal: submit (publish to thread)
# ─────────────────────────────────────────────────────────────────────────────

@slack_app.view("idiotcheck_modal_submit")
def handle_modal_submit(ack, body, client, logger):
    ack()

    private_metadata = body["view"]["private_metadata"]
    user_id, channel_id = private_metadata.split(":", 1)

    state = state_store.get(user_id, channel_id)
    if state is None:
        logger.warning("Modal submit: session not found for %s / %s", user_id, channel_id)
        return

    blocks = build_published_blocks(state["analysis"], state.get("selected_roast", "none"))

    try:
        client.chat_postMessage(
            channel=channel_id,
            thread_ts=state.get("thread_ts"),
            blocks=blocks,
            text="Idiotcheck analysis",
        )
        state_store.delete(user_id, channel_id)
    except Exception as exc:
        logger.error(f"Modal publish error: {exc}", exc_info=True)


# ─────────────────────────────────────────────────────────────────────────────
# Flask routes
# ─────────────────────────────────────────────────────────────────────────────

@flask_app.route("/slack/events", methods=["POST"])
def slack_events():
    return handler.handle(request)


@flask_app.route("/health", methods=["GET"])
def health():
    return {"status": "ok"}, 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 3000))
    flask_app.run(host="0.0.0.0", port=port, debug=True, threaded=True)
