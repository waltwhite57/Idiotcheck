"""Slack Block Kit builders for /idiotcheck ephemeral and published messages."""

ROAST_LABELS: dict[str, str] = {
    "none": "No Roast",
    "mild_salsa": "Mild Salsa",
    "hot_jalapeno": "Hot Jalapeño",
    "fire_alarm": "Fire Alarm Level 10",
}

CATEGORY_EMOJI: dict[str, str] = {
    "Coordination Failures": ":dart:",
    "Reasoning Failures": ":thinking_face:",
    "Social Friction": ":fire:",
    "Noise Injection": ":loud_sound:",
}


def _confidence_bar(confidence: float) -> str:
    filled = round(confidence * 5)
    return "█" * filled + "░" * (5 - filled)


def build_ephemeral_blocks(analysis: dict, selected_roast: str = "none") -> list:
    """Build the full ephemeral preview Block Kit layout."""
    signals: list = analysis.get("signals", [])
    roast_levels: dict = analysis.get("roast_levels", {})
    archetype_summary: str = analysis.get("archetype_summary", "")
    safe_to_publish: bool = analysis.get("safe_to_publish", True)

    blocks = []

    # ── Header ──────────────────────────────────────────────────────────────
    blocks.append({
        "type": "header",
        "text": {"type": "plain_text", "text": "Idiotcheck Analysis Preview", "emoji": True},
    })

    # ── Summary ──────────────────────────────────────────────────────────────
    if archetype_summary:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Summary:* {archetype_summary}"},
        })

    blocks.append({"type": "divider"})

    # ── Signals ──────────────────────────────────────────────────────────────
    if signals:
        # Group by category
        categories: dict[str, list] = {}
        for sig in signals:
            cat = sig.get("category", "Other")
            categories.setdefault(cat, []).append(sig)

        for cat, sigs in categories.items():
            emoji = CATEGORY_EMOJI.get(cat, ":mag:")
            lines = []
            for sig in sigs:
                conf = sig.get("confidence", 0.0)
                label = sig.get("label", sig.get("type", "Unknown"))
                bar = _confidence_bar(conf)
                evidence = sig.get("evidence_spans", [])
                evidence_str = f'\n    > _{evidence[0]}_' if evidence else ""
                lines.append(f"`{bar}` *{label}* ({int(conf * 100)}%){evidence_str}")

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"{emoji} *{cat}*\n" + "\n".join(lines),
                },
            })
    else:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": ":white_check_mark: *No significant anti-patterns detected.*",
            },
        })

    blocks.append({"type": "divider"})

    # ── Roast selector ───────────────────────────────────────────────────────
    options = []
    for key, label in ROAST_LABELS.items():
        if key == "fire_alarm" and not safe_to_publish:
            continue  # Suppress fire alarm for sensitive content
        options.append({
            "text": {"type": "plain_text", "text": label, "emoji": True},
            "value": key,
        })

    # Fall back to "none" if the selected roast was suppressed
    effective_roast = selected_roast
    if effective_roast == "fire_alarm" and not safe_to_publish:
        effective_roast = "none"

    blocks.append({
        "type": "section",
        "text": {"type": "mrkdwn", "text": "*Select Roast Level:*"},
        "accessory": {
            "type": "static_select",
            "action_id": "select_roast",
            "placeholder": {"type": "plain_text", "text": "Choose roast level"},
            "options": options,
            "initial_option": {
                "text": {
                    "type": "plain_text",
                    "text": ROAST_LABELS.get(effective_roast, "No Roast"),
                    "emoji": True,
                },
                "value": effective_roast,
            },
        },
    })

    # ── Roast preview text ───────────────────────────────────────────────────
    roast_text = roast_levels.get(effective_roast, "")
    if roast_text:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"_{roast_text}_"},
        })

    blocks.append({"type": "divider"})

    # ── Action buttons ───────────────────────────────────────────────────────
    elements = [
        {
            "type": "button",
            "action_id": "publish_thread",
            "text": {"type": "plain_text", "text": "Publish to Thread", "emoji": True},
            "style": "primary",
            "value": "publish",
            **(
                {
                    "confirm": {
                        "title": {"type": "plain_text", "text": "Post Fire Alarm?"},
                        "text": {
                            "type": "mrkdwn",
                            "text": "You're about to post *Fire Alarm Level 10*. The channel will see this.",
                        },
                        "confirm": {"type": "plain_text", "text": "Yes, post it"},
                        "deny": {"type": "plain_text", "text": "Never mind"},
                        "style": "danger",
                    }
                }
                if effective_roast == "fire_alarm"
                else {}
            ),
        },
        {
            "type": "button",
            "action_id": "cancel_preview",
            "text": {"type": "plain_text", "text": "Cancel", "emoji": True},
            "style": "danger",
            "value": "cancel",
        },
    ]

    blocks.append({"type": "actions", "block_id": "action_buttons", "elements": elements})

    # ── Footer ───────────────────────────────────────────────────────────────
    blocks.append({
        "type": "context",
        "elements": [{
            "type": "mrkdwn",
            "text": ":lock: *Preview is private.* Only you can see this. Publish only if you're sure.",
        }],
    })

    return blocks


def build_modal_view(analysis: dict, selected_roast: str, private_metadata: str) -> dict:
    """Build the modal view opened via message shortcut."""
    signals = analysis.get("signals", [])
    roast_levels = analysis.get("roast_levels", {})
    archetype_summary = analysis.get("archetype_summary", "")
    safe_to_publish = analysis.get("safe_to_publish", True)

    blocks = []

    if archetype_summary:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Summary:* {archetype_summary}"},
        })

    blocks.append({"type": "divider"})

    if signals:
        categories: dict[str, list] = {}
        for sig in signals:
            categories.setdefault(sig.get("category", "Other"), []).append(sig)

        for cat, sigs in categories.items():
            emoji = CATEGORY_EMOJI.get(cat, ":mag:")
            lines = []
            for sig in sigs:
                conf = sig.get("confidence", 0.0)
                label = sig.get("label", sig.get("type", "Unknown"))
                bar = _confidence_bar(conf)
                evidence = sig.get("evidence_spans", [])
                evidence_str = f'\n    > _{evidence[0]}_' if evidence else ""
                lines.append(f"`{bar}` *{label}* ({int(conf * 100)}%){evidence_str}")
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"{emoji} *{cat}*\n" + "\n".join(lines)},
            })
    else:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": ":white_check_mark: *No significant anti-patterns detected.*"},
        })

    blocks.append({"type": "divider"})

    options = []
    for key, label in ROAST_LABELS.items():
        if key == "fire_alarm" and not safe_to_publish:
            continue
        options.append({
            "text": {"type": "plain_text", "text": label, "emoji": True},
            "value": key,
        })

    effective_roast = selected_roast
    if effective_roast == "fire_alarm" and not safe_to_publish:
        effective_roast = "none"

    blocks.append({
        "type": "section",
        "text": {"type": "mrkdwn", "text": "*Select Roast Level:*"},
        "accessory": {
            "type": "static_select",
            "action_id": "modal_roast_select",
            "options": options,
            "initial_option": {
                "text": {"type": "plain_text", "text": ROAST_LABELS.get(effective_roast, "No Roast"), "emoji": True},
                "value": effective_roast,
            },
        },
    })

    roast_text = roast_levels.get(effective_roast, "")
    if roast_text:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"_{roast_text}_"},
        })

    return {
        "type": "modal",
        "callback_id": "idiotcheck_modal_submit",
        "private_metadata": private_metadata,
        "title": {"type": "plain_text", "text": "Idiotcheck"},
        "submit": {"type": "plain_text", "text": "Publish to Thread"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": blocks,
    }


def build_published_blocks(analysis: dict, selected_roast: str) -> list:
    """Build blocks for the publicly-visible published message."""
    roast_text: str = analysis.get("roast_levels", {}).get(selected_roast, "")
    archetype_summary: str = analysis.get("archetype_summary", "")
    signals: list = analysis.get("signals", [])
    roast_label: str = ROAST_LABELS.get(selected_roast, "")

    blocks = []

    blocks.append({
        "type": "header",
        "text": {
            "type": "plain_text",
            "text": "Idiotcheck Analysis (requested)",
            "emoji": True,
        },
    })

    if archetype_summary:
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*Summary:* {archetype_summary}"},
        })

    if signals:
        names = [s.get("label", s.get("type", "")) for s in signals[:6]]
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Signals detected:* {', '.join(names)}",
            },
        })

    if selected_roast != "none" and roast_text:
        blocks.append({"type": "divider"})
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"_{roast_text}_"},
        })

    footer_parts = ["Requested by a team member via /idiotcheck"]
    if selected_roast != "none":
        footer_parts.append(f"Roast level: {roast_label}")

    blocks.append({
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": " • ".join(footer_parts)}],
    })

    return blocks
