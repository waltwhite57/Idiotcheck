"""Claude-powered analysis of Slack messages for conversational anti-patterns."""
import json
import os

import anthropic

_client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

SYSTEM_PROMPT = """\
You are an expert communication analyst specializing in identifying conversational \
anti-patterns in workplace messages. Your task is to analyze the given message(s) \
and detect signals from the following taxonomy.

A. Coordination Failures
  - missing_owner: No clear responsible party for an action
  - ambiguous_request: Unclear what is being asked
  - no_timeline: No deadline or timeframe specified
  - conflicting_directives: Contradictory instructions or goals

B. Reasoning Failures
  - assertion_without_support: Claims made without evidence or reasoning
  - non_sequitur: Conclusions that don't follow from premises
  - overgeneralization: Broad claims from limited data
  - inconsistent_premises: Self-contradictory logical structure

C. Social Friction
  - passive_aggression: Indirect hostility or resentment
  - escalation_language: Unnecessarily heated or confrontational phrasing
  - control_phrasing: Manipulative or coercive language
  - dismissive_tone: Belittling or minimizing others

D. Noise Injection
  - unnecessary_urgency: False or inflated urgency signals
  - redundant_messaging: Repetition of already-communicated information
  - excess_verbosity: Saying in many words what could be said in few
  - topic_drift: Off-topic tangents that obscure the main point

CONSTRAINTS:
- Never reference the author personally or make personal attacks
- Focus exclusively on MESSAGE CONTENT, not the person who wrote it
- Always frame analysis as message critique, not harassment
- Score each detected signal from 0.0 to 1.0 (confidence)
- Only include signals with confidence >= 0.3
- Provide evidence_spans: exact short quotes from the message(s) that triggered the signal
- If no significant signals are found, return an empty signals array

ROAST LEVEL GUIDELINES:
- none: Neutral, analytical. "Ambiguous request with no owner or timeline. Likely to \
cause coordination delay."
- mild_salsa: Light sarcasm / observational. "A task has been suggested, but not \
assigned. Momentum may not occur."
- hot_jalapeno: Absurdist exaggeration, playful. "This sentence gestures vaguely at \
responsibility and then walks away, hoping someone else picks it up."
- fire_alarm: Maximum comedic exaggeration, obvious parody. "This message is a smoke \
signal made of fog. It demands action, provides none, and leaves behind only \
confusion and resentment."

Return ONLY a valid JSON object — no markdown, no code fences, just raw JSON:

{
  "signals": [
    {
      "type": "signal_type",
      "category": "Coordination Failures|Reasoning Failures|Social Friction|Noise Injection",
      "label": "Human-readable label",
      "confidence": 0.85,
      "evidence_spans": ["exact short quote"]
    }
  ],
  "archetype_summary": "One-sentence neutral description of the main communication issue.",
  "roast_levels": {
    "none": "Neutral analytical explanation.",
    "mild_salsa": "Light sarcasm version.",
    "hot_jalapeno": "Absurdist version.",
    "fire_alarm": "Maximum parody version."
  },
  "safe_to_publish": true
}

Set safe_to_publish to false ONLY if the message explicitly targets a specific \
individual with personal attacks or references protected characteristics in a \
derogatory way.
"""


def analyze_messages(messages: list[dict]) -> dict:
    """
    Analyze a list of Slack messages for anti-patterns.

    Each message dict should have at least a 'text' key.
    Returns the structured analysis dict.
    """
    if not messages:
        raise ValueError("No messages provided for analysis.")

    if len(messages) == 1:
        content = f'Message to analyze:\n\n"{messages[0].get("text", "")}"'
    else:
        lines = ["Messages to analyze (chronological order):\n"]
        for i, msg in enumerate(messages, 1):
            lines.append(f'{i}. "{msg.get("text", "")}"')
        content = "\n".join(lines)

    response = _client.messages.create(
        model="claude-opus-4-6",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
    )

    raw = next((b.text for b in response.content if b.type == "text"), "")
    raw = raw.strip()

    # Strip markdown code fences
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1].lstrip("json").strip() if len(parts) > 1 else raw

    # Find the outermost JSON object in case of extra text
    import re
    match = re.search(r'\{.*\}', raw, re.DOTALL)
    if match:
        raw = match.group()

    print(f"[analyzer] raw response: {raw[:500]}")

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"[analyzer] JSON parse error: {e} | raw: {raw[:300]}")
        return {
            "signals": [],
            "archetype_summary": "Analysis could not be parsed. Please try again.",
            "roast_levels": {
                "none": "Analysis unavailable.",
                "mild_salsa": "Analysis unavailable.",
                "hot_jalapeno": "Analysis unavailable.",
                "fire_alarm": "Analysis unavailable.",
            },
            "safe_to_publish": True,
        }
