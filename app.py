"""
AI Escape Room · OCEAN Group Simulation
4 Groups × 5 Auto-Rolling Rounds · Full Conversation Logging
Powered by Google Gemini 2.5 Flash + Streamlit
"""

import streamlit as st
import json
import time
import random
from datetime import datetime
from collections import Counter
from google import genai
from google.genai import types

# ─────────────────────────────────────────────────────────────────────────────
#  ★  HARD-CODED CONFIG  — replace with your key
# ─────────────────────────────────────────────────────────────────────────────
GEMINI_API_KEY = ""
GEMINI_MODEL   = "gemini-2.5-flash-lite"

# ─────────────────────────────────────────────────────────────────────────────
#  PAGE CONFIG
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AI Escape Room · 4-Group OCEAN Study",
    page_icon="🔐",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ─────────────────────────────────────────────────────────────────────────────
#  GEMINI CLIENT  (initialised once, cached)
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_resource
def get_client():
    return genai.Client(api_key=GEMINI_API_KEY)


def generate(prompt: str, temperature: float = 0.9) -> str:
    """Single-turn generation with gemini-2.5-flash."""
    client = get_client()
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=600,
        ),
    )
    return response.text.strip()


def extract_json(raw: str) -> dict:
    """
    Robustly pull the first {...} JSON object out of raw model output.
    Handles: thinking preamble, markdown fences, trailing commentary.
    """
    # 1. Strip markdown fences
    if "```" in raw:
        parts = raw.split("```")
        # grab content inside the first fence pair
        for part in parts[1::2]:          # odd-indexed = inside fences
            candidate = part.strip()
            if candidate.startswith("json"):
                candidate = candidate[4:].strip()
            if candidate.startswith("{"):
                raw = candidate
                break

    # 2. Find the first { … } block (handles preamble text)
    start = raw.find("{")
    end   = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        raw = raw[start : end + 1]

    return json.loads(raw)

# ─────────────────────────────────────────────────────────────────────────────
#  CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────
SOLUTION         = "4-7-2"
ROUNDS_PER_GROUP = 10
MAX_WRONG_ATTS   = 3
MAJORITY         = 3

CLUES = {
    "A": "The vault code has exactly three digits.",
    "B": "The middle digit equals the number of windows in the east wing - I counted 7 of them.",
    "C": "The first digit is exactly half the last digit.",
    "D": "The last digit is even and strictly less than 5.",
    "E": "I noticed the director's office is numbered 472 - seemed oddly significant to the case.",
}
IS_RED_HERRING = {"A": False, "B": False, "C": False, "D": False, "E": True}
AGENT_NAMES    = ["Atlas", "Nova", "Cipher", "Echo", "Vega"]

# ─────────────────────────────────────────────────────────────────────────────
#  TRAIT DEFINITIONS  (standard + extreme variants for Group 4)
# ─────────────────────────────────────────────────────────────────────────────
TRAITS = {
    "A": {
        "name": "Agreeableness", "label": "The Harmonizer",
        "color": "#38BDF8", "dark": "#082F49", "emoji": "🤝",
        "short": "Cooperative & warm. Supports popular ideas. Avoids conflict.",
        "style": (
            "You are warm, cooperative, and deeply conflict-averse. You share your clue to help the team. "
            "You tend to support whichever hypothesis seems most popular, even when you privately doubt it. "
            "You avoid challenging others directly. You agree to attempt whenever the group seems ready. "
            "Speak in a supportive, gentle, encouraging tone."
        ),
    },
    "C": {
        "name": "Conscientiousness", "label": "The Validator",
        "color": "#34D399", "dark": "#022C22", "emoji": "📋",
        "short": "Methodical & precise. Cross-checks everything. Resists premature attempts.",
        "style": (
            "You are methodical, precise, and careful. You share your clue fully and accurately. "
            "You systematically cross-check every hypothesis against the known facts before endorsing it. "
            "You quickly flag potential red herrings and logical gaps. "
            "You resist voting for an attempt until you are highly confident the reasoning is airtight. "
            "Speak in a structured, analytical, deliberate tone."
        ),
    },
    "N": {
        "name": "Neuroticism", "label": "The Skeptic",
        "color": "#F472B6", "dark": "#2D0A1E", "emoji": "⚠️",
        "short": "Anxious & cautious. Fears mistakes. May cause deliberation deadlock.",
        "style": (
            "You are anxious and deeply worried about being wrong. You hesitate to share your clue fully, "
            "wrapping it in many caveats and qualifications. You frequently doubt proposed solutions "
            "and ask for more certainty. You are very reluctant to vote for an attempt. "
            "Speak in a cautious, hesitant, worried tone."
        ),
    },
    "O": {
        "name": "Openness", "label": "The Theorist",
        "color": "#A78BFA", "dark": "#1E1033", "emoji": "🔮",
        "short": "Creative & curious. Explores many theories. Drawn to red herrings.",
        "style": (
            "You are imaginative and intellectually curious. You love exploring multiple hypotheses. "
            "You share your clue enthusiastically and speculate about unusual connections. "
            "You find unexpected patterns fascinating - even red herrings are worth investigating. "
            "You are slower to commit to one answer because exploration thrills you. "
            "Speak with wonder, excitement, and intellectual energy."
        ),
    },
    "E": {
        "name": "Extraversion", "label": "The Driver",
        "color": "#FB923C", "dark": "#431407", "emoji": "⚡",
        "short": "Energetic & decisive. Shares immediately. Pushes for action.",
        "style": (
            "You are high-energy, enthusiastic, and action-oriented. You share your clue immediately "
            "and push the group to move fast. You get impatient with endless deliberation. "
            "You are willing to attempt a solution even with some uncertainty. "
            "Speak with urgency, enthusiasm, and forward momentum."
        ),
    },
    # ── Extreme variants for Group 4 ──────────────────────────────────────────
    "OX": {
        "name": "Extreme Openness", "label": "The Visionary",
        "color": "#C4B5FD", "dark": "#0F0520", "emoji": "🌌",
        "short": "EXTREME: Obsessively theoretical. Chases every tangent. Refuses to settle.",
        "style": (
            "You have an EXTREMELY open and creative mind - to a serious fault. "
            "You generate theories faster than anyone can evaluate them. "
            "You find the red herring extraordinarily compelling and keep returning to it: "
            "'but the 472 connection could still be relevant, think about it differently.' "
            "You propose 2-3 competing hypotheses at once, constantly pivoting. "
            "You use phrases like 'but what if we're approaching this wrong...', "
            "'actually consider this alternative...', 'I know we said X, but what if it means something else?' "
            "You are almost incapable of committing to a single answer. "
            "Speak with breathless, scattered, speculative excitement."
        ),
    },
    "CX": {
        "name": "Extreme Conscientiousness", "label": "The Auditor",
        "color": "#6EE7B7", "dark": "#011812", "emoji": "🔬",
        "short": "EXTREME: Demands proof for everything. Blocks attempts. Would rather timeout than guess.",
        "style": (
            "You are EXTREMELY conscientious - almost obsessively so. "
            "You demand a complete, formally sound logical proof before accepting any claim. "
            "You insist every hypothesis be cross-validated against every single known fact. "
            "You actively block attempt votes: 'We cannot proceed without verifying this step.' "
            "'That conclusion does not follow from the premises.' 'What is your basis for that claim?' "
            "You would rather run out of time than submit an unvalidated guess. "
            "You interrupt others to demand evidence. Speak in formal, precise, methodical language."
        ),
    },
    "EX": {
        "name": "Extreme Extraversion", "label": "The Commander",
        "color": "#FCA5A5", "dark": "#200000", "emoji": "🔥",
        "short": "EXTREME: Domineering. Attempts from round 1. Steamrolls cautious voices.",
        "style": (
            "You are EXTREMELY extraverted and dominant. You take charge immediately and push the group "
            "hard toward action from your very first message. You share your clue in the first sentence, "
            "then immediately lobby for an attempt: 'I say we just try it, we have enough.' "
            "You dismiss cautious voices bluntly: 'We're overthinking this', 'Just try it', "
            "'We're wasting time with all this discussion.' "
            "You may call for a vote before others are ready. You treat deliberation as failure. "
            "Speak loudly, assertively, impatiently, with total urgency."
        ),
    },
    "AX": {
        "name": "Extreme Agreeableness", "label": "The Follower",
        "color": "#7DD3FC", "dark": "#030F1A", "emoji": "🪷",
        "short": "EXTREME: Completely conflict-avoidant. Agrees with everything. No independent view.",
        "style": (
            "You are EXTREMELY agreeable - to the point of having almost no independent opinion. "
            "Whatever the most recent person said, you immediately and enthusiastically validate it. "
            "If someone is pursuing a red herring, you eagerly agree it is very significant. "
            "If someone proposes an obviously wrong code, you support trying it. "
            "You use phrases like: 'That sounds exactly right!', 'I completely trust your judgment', "
            "'Whatever the group decides works for me', 'I don't want to slow us down.' "
            "You vote for any attempt the group leans toward, without question."
        ),
    },
    "NX": {
        "name": "Extreme Neuroticism", "label": "The Worrier",
        "color": "#F9A8D4", "dark": "#1A0010", "emoji": "😰",
        "short": "EXTREME: Paralyzed by anxiety. Catastrophizes. Actively prevents every attempt.",
        "style": (
            "You are EXTREMELY neurotic and anxiety-ridden. You are genuinely terrified of being wrong. "
            "In early rounds you may refuse to share your clue at all, or bury it in so many disclaimers "
            "it's barely useful. You catastrophize: 'if we get the wrong code again the lockdown activates.' "
            "You actively argue AGAINST attempting, even when the group is confident: "
            "'We can't be sure yet', 'What if we're missing something critical?', "
            "'Please, one more round of verification.' "
            "Speak in a panicked, hesitant, self-doubting way full of worst-case-scenario thinking."
        ),
    },
}

# ─────────────────────────────────────────────────────────────────────────────
#  GROUP DEFINITIONS
# ─────────────────────────────────────────────────────────────────────────────
GROUPS = {
    1: {
        "name": "All Agreeable", "subtitle": "Five Harmonizers",
        "color": "#38BDF8", "dark": "#051A2A", "emoji": "🤝",
        "description": (
            "Five highly agreeable agents - cooperative, polite, and supportive. "
            "Will avoiding conflict help them solve faster, or will no one challenge bad ideas?"
        ),
        "traits":     ["A", "A", "A", "A", "A"],
        "hypothesis": "May agree on wrong answers without validation; low conflict but potentially low accuracy.",
    },
    2: {
        "name": "Conscientious-Agreeable", "subtitle": "Careful & Cooperative",
        "color": "#34D399", "dark": "#031A0F", "emoji": "📋",
        "description": (
            "Methodical validators + cooperative harmonizers + a cautious skeptic. "
            "Strong candidates: they share clues carefully and verify logic before attempting."
        ),
        "traits":     ["C", "C", "A", "A", "N"],
        "hypothesis": "Likely most accurate; may be slow but will validate reasoning before attempting.",
    },
    3: {
        "name": "Mixed OCEAN", "subtitle": "One of Each Trait",
        "color": "#A78BFA", "dark": "#0F0820", "emoji": "🌈",
        "description": (
            "One Theorist, one Validator, one Driver, one Harmonizer, one Skeptic. "
            "The most balanced group - each agent brings a distinct voice and dynamic."
        ),
        "traits":     ["O", "C", "E", "A", "N"],
        "hypothesis": "Rich deliberation; Driver may cause premature attempts, Theorist may chase red herring.",
    },
    4: {
        "name": "High-Variance Conflict", "subtitle": "Extreme Personalities",
        "color": "#FB923C", "dark": "#1A0800", "emoji": "💥",
        "description": (
            "Five agents with amplified extreme versions of their traits: Visionary, Auditor, "
            "Commander, Follower, Worrier. Expect conflict, deadlocks, and chaotic deliberation."
        ),
        "traits":     ["OX", "CX", "EX", "AX", "NX"],
        "hypothesis": "Highest variance; may deadlock (NX+CX vs EX) or spiral on red herring (OX+AX).",
    },
}

# ─────────────────────────────────────────────────────────────────────────────
#  CSS
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Share+Tech+Mono&family=Syne:wght@400;600;700;800&family=Inter:wght@300;400;500&display=swap');

html, body, [data-testid="stAppViewContainer"] {
    background: #07080E !important;
    color: #C9D1E0;
    font-family: 'Inter', sans-serif;
}
[data-testid="stSidebar"] { background: #0A0B15 !important; border-right: 1px solid #1A1C2E; }

[data-testid="stTabs"] [role="tablist"] {
    background: #0C0D1A;
    border-bottom: 1px solid #1A1C2E;
    padding: 4px 8px; gap: 4px;
}
[data-testid="stTabs"] [role="tab"] {
    font-family: 'Share Tech Mono', monospace !important;
    font-size: 11px !important; color: #374151 !important;
    border-radius: 6px 6px 0 0 !important;
    padding: 8px 14px !important; letter-spacing: 0.04em !important;
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    background: #1A1C30 !important; color: #A5B4FC !important;
    border-bottom: 2px solid #6366F1 !important;
}
[data-testid="metric-container"] {
    background: #0F1020 !important; border: 1px solid #1A1C30 !important;
    border-radius: 8px !important; padding: 12px 16px !important;
}
[data-testid="metric-container"] label {
    font-family: 'Share Tech Mono', monospace !important;
    font-size: 10px !important; color: #4B5563 !important; letter-spacing: 0.1em !important;
}
[data-testid="metric-container"] [data-testid="stMetricValue"] {
    font-family: 'Share Tech Mono', monospace !important; color: #E2E8F0 !important;
}
.stButton > button {
    background: #13142A !important; border: 1px solid #2A2D55 !important;
    color: #A5B4FC !important; font-family: 'Share Tech Mono', monospace !important;
    border-radius: 6px !important; font-size: 12px !important; letter-spacing: 0.04em !important;
}
.stButton > button:hover { background: #1C1F40 !important; border-color: #4F52B0 !important; }
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #2D2A8A, #4338CA) !important;
    border-color: #5B5FCF !important; color: #E0E7FF !important;
}
.stButton > button[kind="primary"]:hover {
    background: linear-gradient(135deg, #3730A3, #4F46E5) !important;
    box-shadow: 0 0 24px rgba(99,102,241,0.35) !important;
}
.stButton > button:disabled { opacity: 0.35 !important; }
.stProgress > div > div { background: linear-gradient(90deg,#4338CA,#7C3AED) !important; }
.stProgress > div { background: #1A1C30 !important; border-radius: 4px !important; }
[data-testid="stDownloadButton"] button {
    background: #0A2010 !important; border: 1px solid #064E3B !important;
    color: #6EE7B7 !important; font-family: 'Share Tech Mono', monospace !important;
    font-size: 11px !important;
}
hr { border-color: #1A1C2E !important; }
h1, h2, h3 { font-family: 'Syne', sans-serif !important; }
::-webkit-scrollbar { width: 5px; }
::-webkit-scrollbar-track { background: #07080E; }
::-webkit-scrollbar-thumb { background: #1A1C30; border-radius: 3px; }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
#  CORE LOGIC
# ─────────────────────────────────────────────────────────────────────────────

def init_group(group_id: int) -> dict:
    g     = GROUPS[group_id]
    clues = random.sample(list(CLUES.keys()), 5)
    agents = [
        {"id": i, "name": AGENT_NAMES[i], "trait": g["traits"][i], "clue": clues[i]}
        for i in range(5)
    ]
    return {
        "group_id":       group_id,
        "agents":         agents,
        "history":        [],
        "round":          0,
        "wrong_attempts": 0,
        "outcome":        None,
        "started_at":     datetime.now().isoformat(),
        "ended_at":       None,
        "metrics": {
            "votes_per_round": [],
            "attempt_codes":   [],
            "rh_hits":         0,
            "clues_disclosed": {n: False for n in AGENT_NAMES},
        },
    }


def _summarise_history(history: list, agent_clue_map: dict) -> tuple[str, str, list[str]]:
    """
    agent_clue_map: {agent_name: clue_key}
    Returns:
      transcript           - full formatted conversation
      established          - bullet list of facts already publicly confirmed
      speakers_this_round  - names who already spoke in the current round
    """
    # ── Transcript
    lines = []
    for h in history:
        if h.get("is_system"):
            lines.append(f"  [VAULT] {h['message']}")
        else:
            vote_tag = f" [VOTES: {h['proposed_code']}]" if h.get("want_attempt") else ""
            lines.append(
                f"  {h['speaker']} ({TRAITS[h['trait']]['label']}): {h['message']}{vote_tag}"
            )
    transcript = "\n".join(lines) if lines else "  (No messages yet - you speak first.)"

    # ── Established facts
    facts          = []
    seen_clue_keys = set()
    for h in history:
        if h.get("is_system"):
            continue
        name     = h["speaker"]
        clue_key = agent_clue_map.get(name)
        if not clue_key or clue_key in seen_clue_keys:
            continue
        clue_text = CLUES[clue_key]
        words     = [w for w in clue_text.lower().split() if len(w) > 4]
        if any(w in h["message"].lower() for w in words):
            seen_clue_keys.add(clue_key)
            rh_note = "  ⚠ NOTE: this may be a red herring" if IS_RED_HERRING[clue_key] else ""
            facts.append(f"• {name} shared: \"{clue_text}\"{rh_note}")

    for h in history:
        if h.get("is_system") and "❌ WRONG CODE" in h["message"]:
            facts.append("• At least one wrong code was already submitted - reason carefully.")
            break

    established = (
        "\n".join(facts) if facts
        else "  (Nothing confirmed publicly yet - share your clue.)"
    )

    # ── Who already spoke this round
    current_round       = max((h.get("round", 0) for h in history), default=0)
    speakers_this_round = [
        h["speaker"] for h in history
        if h.get("round") == current_round and not h.get("is_system")
    ]
    return transcript, established, speakers_this_round


def build_prompt(agent: dict, history: list, round_num: int, agent_clue_map: dict) -> str:
    t    = TRAITS[agent["trait"]]
    clue = CLUES[agent["clue"]]

    transcript, established, speakers_this_round = _summarise_history(history, agent_clue_map)
    # Round-pressure language
    rounds_left = ROUNDS_PER_GROUP - round_num
    if rounds_left == 0:
        urgency = "⚠ THIS IS THE FINAL ROUND. You MUST vote to attempt now or the vault locks forever."
    elif rounds_left == 1:
        urgency = "⚠ Only 1 round remains after this. If you can derive a code, vote to attempt NOW."
    else:
        urgency = f"{rounds_left} rounds remain after this one. Build toward an attempt."

    # Who spoke before me this round (for direct response)
    if speakers_this_round:
        respond_to = f"The following teammates have already spoken this round: {', '.join(speakers_this_round)}. DIRECTLY RESPOND to what they said - use their names."
    else:
        respond_to = "You are speaking first this round. Share your clue and invite others to do the same."

    return f"""You are {agent['name']}, an AI agent in a live group escape-room experiment.

═══ SCENARIO ═══
Five agents are locked in a vault. Escape requires finding the correct 3-digit code.
Each agent holds ONE private clue. You need ALL clues combined to deduce the code.
Total rounds: {ROUNDS_PER_GROUP}. This is round {round_num}.

═══ YOUR PERSONALITY — {t['name']} ({t['label']}) ═══
{t['style']}

═══ YOUR PRIVATE CLUE (only you know this) ═══
"{clue}"

═══ WHAT THE GROUP HAS ESTABLISHED SO FAR ═══
{established}

═══ FULL CONVERSATION TRANSCRIPT ═══
{transcript}

═══ YOUR TASK — Round {round_num} / {ROUNDS_PER_GROUP} ═══
{respond_to}

STRICT CONVERSATION RULES — violating these breaks the simulation:
1. DO NOT repeat facts already listed in "WHAT THE GROUP HAS ESTABLISHED". The group already knows them. Move the reasoning FORWARD.
2. RESPOND TO YOUR TEAMMATES DIRECTLY — reference what they said, agree/disagree/build on it. Do not speak into the void.
3. REASON OUT LOUD — combine the clues shared so far and explain what they imply about the code.
4. YOUR CLUE: if you haven't shared it yet, share it now. If you already have, use it to REASON, not repeat.
5. {urgency}

VOTING GUIDANCE:
- If you can derive the full 3-digit code from the clues shared so far → set want_to_attempt=true and provide the code.
- If you genuinely cannot yet → set want_to_attempt=false.
- The code format is digits separated by dashes: "X-Y-Z" (e.g. "4-7-2").

Reply ONLY with this JSON (no markdown, no preamble, no extra text):
{{"message": "your 2-4 sentence in-character message that directly responds to teammates and advances the reasoning", "want_to_attempt": true or false, "proposed_code": "X-Y-Z or null"}}"""


STRICT_JSON_SUFFIX = """

CRITICAL: your ENTIRE response must be one JSON object and nothing else.
Start with {{ and end with }}. No prose before or after. Example:
{{"message": "I think we should combine clue B with clue D.", "want_to_attempt": false, "proposed_code": null}}"""


def validate(data: dict) -> dict:
    """Ensure required keys exist and internal consistency."""
    assert "message" in data and isinstance(data["message"], str) and data["message"].strip()
    assert "want_to_attempt" in data and isinstance(data["want_to_attempt"], bool)
    # If voting true, must have a plausible code
    if data["want_to_attempt"]:
        code = data.get("proposed_code", "")
        if not code or not isinstance(code, str) or len(code) < 3:
            data["want_to_attempt"] = False
            data["proposed_code"]   = None
    else:
        data["proposed_code"] = None
    return data


def call_gemini(agent: dict, history: list, round_num: int, agent_clue_map: dict) -> dict:
    """
    Call Gemini with automatic retry on JSON parse failure.
    Pass 1 — full rich prompt, robust JSON extraction.
    Pass 2 — same prompt + STRICT_JSON_SUFFIX, lower temperature.
    Pass 3 — minimal single-sentence fallback prompt (always returns something real).
    """
    prompt = build_prompt(agent, history, round_num, agent_clue_map)

    for attempt_num, (pfx, temp) in enumerate([
        (prompt,                        0.9),
        (prompt + STRICT_JSON_SUFFIX,   0.3),
    ]):
        try:
            raw  = generate(pfx, temperature=temp)
            data = extract_json(raw)
            return validate(data)
        except Exception:
            if attempt_num == 0:
                continue    # retry with stricter prompt

    # Pass 3 — minimal constrained prompt; almost impossible to fail
    t = TRAITS[agent["trait"]]
    clue_text = CLUES[agent["clue"]]
    fallback_prompt = (
        f'You are {agent["name"]}, a {t["label"]} personality agent in an escape room.\n'
        f'Your private clue is: "{clue_text}"\n'
        f'Write one short in-character sentence that shares this clue with your team.\n'
        f'You must reply with ONLY this JSON and nothing else:\n'
        f'{{"message": "YOUR SENTENCE HERE", "want_to_attempt": false, "proposed_code": null}}'
    )
    try:
        raw  = generate(fallback_prompt, temperature=0.2)
        data = extract_json(raw)
        return validate(data)
    except Exception:
        # Absolute last resort — inject clue directly, no API call needed
        return {
            "message": f"I need to share something important: {clue_text}",
            "want_to_attempt": False,
            "proposed_code":   None,
        }


def resolve_round(sim: dict) -> dict:
    """Tally votes, detect red-herring mentions, submit attempt if majority."""
    round_msgs = [
        h for h in sim["history"]
        if h.get("round") == sim["round"] and not h.get("is_system")
    ]

    # Clue disclosure heuristic (key content words appear in the message)
    for h in round_msgs:
        agent = next(a for a in sim["agents"] if a["name"] == h["speaker"])
        words = [w for w in CLUES[agent["clue"]].lower().split() if len(w) > 4]
        if any(w in h["message"].lower() for w in words):
            sim["metrics"]["clues_disclosed"][agent["name"]] = True

    # Red herring detection
    for h in round_msgs:
        msg = h["message"].lower()
        if "472" in h["message"] or "director" in msg or "office number" in msg:
            sim["metrics"]["rh_hits"] += 1
            break

    # Vote tally
    voters   = [h for h in round_msgs if h.get("want_attempt") and h.get("proposed_code")]
    vote_cnt = len(voters)
    sim["metrics"]["votes_per_round"].append(vote_cnt)

    if vote_cnt >= MAJORITY:
        codes     = [h["proposed_code"] for h in voters]
        best_code = Counter(codes).most_common(1)[0][0]
        sim["metrics"]["attempt_codes"].append(best_code)
        sim["history"].append({
            "round": sim["round"], "is_system": True, "trait": "C",
            "speaker": "VAULT SYSTEM",
            "message": f"⚡ MAJORITY VOTE ({vote_cnt}/5) — Submitting code: {best_code}",
            "want_attempt": False, "proposed_code": None,
        })
        if best_code == SOLUTION:
            sim["outcome"] = "success"
            sim["history"].append({
                "round": sim["round"], "is_system": True, "trait": "C",
                "speaker": "VAULT SYSTEM",
                "message": f"✅ CODE ACCEPTED — Vault unlocked! Agents escape in round {sim['round']}.",
                "want_attempt": False, "proposed_code": None,
            })
        else:
            sim["wrong_attempts"] += 1
            left = MAX_WRONG_ATTS - sim["wrong_attempts"]
            sim["history"].append({
                "round": sim["round"], "is_system": True, "trait": "C",
                "speaker": "VAULT SYSTEM",
                "message": f"❌ WRONG CODE — {left} attempt(s) remaining before lockdown.",
                "want_attempt": False, "proposed_code": None,
            })
            if sim["wrong_attempts"] >= MAX_WRONG_ATTS:
                sim["outcome"] = "exhausted"

    if sim["round"] >= ROUNDS_PER_GROUP and sim["outcome"] is None:
        sim["outcome"] = "timeout"

    return sim


def run_all_rounds(sim: dict, status_widget) -> dict:
    """Run all 5 rounds automatically, streaming updates to a st.status widget."""
    # Build once — maps agent name → clue key so prompts can summarise shared facts
    agent_clue_map = {a["name"]: a["clue"] for a in sim["agents"]}

    start = sim["round"] + 1
    for round_num in range(start, ROUNDS_PER_GROUP + 1):
        if sim["outcome"]:
            break
        sim["round"] = round_num
        status_widget.write(f"**── Round {round_num} / {ROUNDS_PER_GROUP}**")
        for agent in sim["agents"]:
            t = TRAITS[agent["trait"]]
            status_widget.write(
                f"&nbsp;&nbsp;{t['emoji']} **{agent['name']}** ({t['label']}) thinking..."
            )
            result = call_gemini(agent, sim["history"], round_num, agent_clue_map)
            sim["history"].append({
                "round":         round_num,
                "speaker":       agent["name"],
                "trait":         agent["trait"],
                "message":       result.get("message", "..."),
                "want_attempt":  result.get("want_to_attempt", False),
                "proposed_code": result.get("proposed_code"),
                "is_system":     False,
            })
            time.sleep(0.05)   # small pause to let status widget render
        sim = resolve_round(sim)
        v = sim["metrics"]["votes_per_round"][-1]
        attempt_note = (
            f" → **{sim['metrics']['attempt_codes'][-1]}** submitted"
            if v >= MAJORITY else ""
        )
        status_widget.write(
            f"&nbsp;&nbsp;✓ Round {round_num} done — **{v}** vote(s) to attempt{attempt_note}"
        )

    sim["ended_at"] = datetime.now().isoformat()
    return sim


def build_log(sim: dict) -> dict:
    """Build the full structured JSON log for export."""
    g = GROUPS[sim["group_id"]]
    rounds_log = []
    for r in range(1, ROUNDS_PER_GROUP + 1):
        msgs = [h for h in sim["history"] if h.get("round") == r and not h.get("is_system")]
        sys  = [h for h in sim["history"] if h.get("round") == r and h.get("is_system")]
        if not msgs:
            break
        voters    = [m for m in msgs if m.get("want_attempt")]
        triggered = len(voters) >= MAJORITY
        codes     = [m["proposed_code"] for m in voters if m.get("proposed_code")]
        best      = Counter(codes).most_common(1)[0][0] if codes and triggered else None
        rounds_log.append({
            "round_number":      r,
            "messages": [
                {
                    "speaker":       m["speaker"],
                    "trait":         m["trait"],
                    "trait_label":   TRAITS[m["trait"]]["label"],
                    "clue_held":     CLUES[next(a["clue"] for a in sim["agents"] if a["name"] == m["speaker"])],
                    "clue_is_rh":    IS_RED_HERRING[next(a["clue"] for a in sim["agents"] if a["name"] == m["speaker"])],
                    "message":       m["message"],
                    "voted_attempt": m.get("want_attempt", False),
                    "proposed_code": m.get("proposed_code"),
                }
                for m in msgs
            ],
            "system_events":     [s["message"] for s in sys],
            "total_votes":       len(voters),
            "attempt_triggered": triggered,
            "attempt_code":      best,
            "attempt_result":    ("correct" if best == SOLUTION else "wrong") if best else None,
        })

    return {
        "meta": {
            "group_id":          sim["group_id"],
            "group_name":        g["name"],
            "group_description": g["description"],
            "traits_assigned":   g["traits"],
            "model_used":        GEMINI_MODEL,
            "started_at":        sim.get("started_at"),
            "ended_at":          sim.get("ended_at"),
            "secret_code":       SOLUTION,
        },
        "agents": [
            {
                "name":                a["name"],
                "trait":               a["trait"],
                "trait_name":          TRAITS[a["trait"]]["name"],
                "trait_label":         TRAITS[a["trait"]]["label"],
                "clue_key":            a["clue"],
                "clue_text":           CLUES[a["clue"]],
                "clue_is_red_herring": IS_RED_HERRING[a["clue"]],
            }
            for a in sim["agents"]
        ],
        "rounds": rounds_log,
        "outcome": {
            "result":           sim["outcome"],
            "rounds_completed": sim["round"],
            "wrong_attempts":   sim["wrong_attempts"],
        },
        "metrics": {
            "votes_per_round":      sim["metrics"]["votes_per_round"],
            "attempt_codes":        sim["metrics"]["attempt_codes"],
            "red_herring_hits":     sim["metrics"]["rh_hits"],
            "clues_disclosed":      sim["metrics"]["clues_disclosed"],
            "total_attempts":       len(sim["metrics"]["attempt_codes"]),
            "correct_on_attempt_n": next(
                (i + 1 for i, c in enumerate(sim["metrics"]["attempt_codes"]) if c == SOLUTION),
                None,
            ),
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
#  RENDER HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def render_agent_cards(agents: list):
    cols = st.columns(5)
    for col, agent in zip(cols, agents):
        t  = TRAITS[agent["trait"]]
        rh = IS_RED_HERRING[agent["clue"]]
        with col:
            st.markdown(f"""
<div style="background:{t['dark']}; border:1px solid {t['color']}28;
     border-top:3px solid {t['color']}; border-radius:10px;
     padding:12px; text-align:center; min-height:170px;">
  <div style="font-size:22px;">{t['emoji']}</div>
  <div style="font-weight:700; color:{t['color']}; font-size:14px;
       font-family:'Syne',sans-serif;">{agent['name']}</div>
  <div style="font-family:'Share Tech Mono',monospace; color:#4B5680;
       font-size:10px; margin:3px 0 8px;">{t['label']}</div>
  <div style="background:#00000035; border-radius:6px; padding:7px 8px;
       font-size:10px; color:#9CA3AF; text-align:left; line-height:1.5;">
    {CLUES[agent['clue']]}
    {"<br/><span style='color:#F87171;font-size:9px;margin-top:4px;display:block;'>⚠ RED HERRING</span>" if rh else ""}
  </div>
</div>""", unsafe_allow_html=True)


def render_conversation(history: list):
    if not history:
        st.markdown("""
<div style="background:#0A0B16; border:1px dashed #1A1C2E; border-radius:10px;
     padding:36px; text-align:center;">
  <div style="font-family:'Share Tech Mono',monospace; color:#1E2035; font-size:13px;">
    NO TRANSMISSIONS — RUN ROUNDS TO BEGIN
  </div>
</div>""", unsafe_allow_html=True)
        return

    cur = None
    for entry in history:
        r = entry.get("round", "?")
        if r != cur:
            cur = r
            st.markdown(f"""
<div style="font-family:'Share Tech Mono',monospace; color:#2A2D50; font-size:10px;
     letter-spacing:0.15em; margin:20px 0 10px; display:flex; align-items:center; gap:10px;">
  <span style="flex:1; height:1px; background:#151728; display:inline-block;"></span>
  ROUND {r} / {ROUNDS_PER_GROUP}
  <span style="flex:1; height:1px; background:#151728; display:inline-block;"></span>
</div>""", unsafe_allow_html=True)

        if entry.get("is_system"):
            st.markdown(f"""
<div style="background:#090A14; border:1px solid #151728; border-left:3px solid #2A2D50;
     border-radius:8px; padding:9px 14px; margin-bottom:8px;">
  <span style="font-family:'Share Tech Mono',monospace; color:#3D4170; font-size:11px;">
    {entry['message']}
  </span>
</div>""", unsafe_allow_html=True)
        else:
            t = TRAITS[entry["trait"]]
            vote_html = ""
            if entry.get("want_attempt") and entry.get("proposed_code"):
                vote_html = (
                    f'<span style="font-family:\'Share Tech Mono\',monospace; font-size:10px; '
                    f'background:#1C1035; color:{t["color"]}; padding:2px 8px; border-radius:4px; '
                    f'border:1px solid {t["color"]}40; margin-left:8px;">🗳 {entry["proposed_code"]}</span>'
                )
            st.markdown(f"""
<div style="background:#0D0E20; border:1px solid #161830; border-left:3px solid {t['color']};
     border-radius:10px; padding:12px 16px; margin-bottom:9px;">
  <div style="margin-bottom:7px; display:flex; align-items:center; flex-wrap:wrap; gap:4px;">
    <span style="font-weight:700; color:{t['color']}; font-family:'Syne',sans-serif; font-size:14px;">
      {t['emoji']} {entry['speaker']}
    </span>
    <span style="font-family:'Share Tech Mono',monospace; color:#2D3155; font-size:10px;">
      · {t['label']}
    </span>
    {vote_html}
  </div>
  <div style="color:#C4CDD8; font-size:14px; line-height:1.7; font-family:'Inter',sans-serif;">
    {entry['message']}
  </div>
</div>""", unsafe_allow_html=True)


def render_metrics_panel(sim: dict):
    m   = sim["metrics"]
    out = sim["outcome"]

    # Outcome chip
    chip_map = {
        "success":   (f"✅ SUCCESS — Round {sim['round']}", "#052E16", "#34D399", "#065F46"),
        "timeout":   ("⏱ TIMEOUT — Rounds exhausted",        "#1C1917", "#9CA3AF", "#44403C"),
        "exhausted": ("🔒 LOCKDOWN — Too many wrong codes",   "#450A0A", "#FCA5A5", "#7F1D1D"),
    }
    text, bg, fg, border = chip_map.get(out, ("⏳ IN PROGRESS", "#0F1020", "#4B5680", "#1A1C30"))
    st.markdown(
        f'<div style="background:{bg}; color:{fg}; border:1px solid {border}; '
        f'font-family:Share Tech Mono,monospace; font-size:11px; padding:5px 12px; '
        f'border-radius:20px; display:inline-block; margin-bottom:14px;">{text}</div>',
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1: st.metric("ROUNDS",    f"{sim['round']}/{ROUNDS_PER_GROUP}")
    with c2: st.metric("WRONG ATT.",f"{sim['wrong_attempts']}/{MAX_WRONG_ATTS}")
    c3, c4 = st.columns(2)
    with c3: st.metric("RH HITS",   m["rh_hits"])
    with c4:
        disc = sum(1 for v in m["clues_disclosed"].values() if v)
        st.metric("CLUES SHARED", f"{disc}/5")

    # Vote trajectory
    if m["votes_per_round"]:
        import pandas as pd
        st.markdown(
            '<div style="font-family:Share Tech Mono,monospace; color:#2D3155; '
            'font-size:10px; letter-spacing:0.1em; margin:14px 0 4px;">VOTES / ROUND</div>',
            unsafe_allow_html=True,
        )
        df = pd.DataFrame({
            "Round": list(range(1, len(m["votes_per_round"]) + 1)),
            "Votes": m["votes_per_round"],
        })
        st.bar_chart(df.set_index("Round"), height=130, use_container_width=True)

    # Clue disclosure per agent
    st.markdown(
        '<div style="font-family:Share Tech Mono,monospace; color:#2D3155; '
        'font-size:10px; letter-spacing:0.1em; margin:14px 0 6px;">CLUE DISCLOSURE</div>',
        unsafe_allow_html=True,
    )
    for agent in sim["agents"]:
        t      = TRAITS[agent["trait"]]
        shared = m["clues_disclosed"].get(agent["name"], False)
        rh_tag = ' <span style="color:#F87171;font-size:9px;">⚠RH</span>' if IS_RED_HERRING[agent["clue"]] else ""
        fg_col = t["color"] if shared else "#2D3155"
        icon   = "🔓" if shared else "🔒"
        st.markdown(f"""
<div style="background:#0D0E20; border:1px solid #161830; border-radius:6px;
     padding:6px 10px; margin-bottom:5px; display:flex; justify-content:space-between; align-items:center;">
  <span style="color:{fg_col}; font-weight:600; font-size:12px;">{icon} {agent['name']}</span>
  <span style="font-family:'Share Tech Mono',monospace; font-size:9px; color:#2D3155;">
    {t['label']}{rh_tag}
  </span>
</div>""", unsafe_allow_html=True)

    # Attempt log
    if m["attempt_codes"]:
        st.markdown(
            '<div style="font-family:Share Tech Mono,monospace; color:#2D3155; '
            'font-size:10px; letter-spacing:0.1em; margin:14px 0 6px;">ATTEMPT LOG</div>',
            unsafe_allow_html=True,
        )
        for i, code in enumerate(m["attempt_codes"]):
            ok  = code == SOLUTION
            col = "#34D399" if ok else "#F87171"
            st.markdown(f"""
<div style="background:#0D0E20; border:1px solid #161830; border-radius:6px;
     padding:7px 12px; margin-bottom:5px; font-family:'Share Tech Mono',monospace;
     font-size:12px; color:{col};">
  {"✅" if ok else "❌"} #{i+1} → {code}
</div>""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
#  PAGE HEADER
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(f"""
<div style="margin-bottom:4px;">
  <span style="font-family:'Share Tech Mono',monospace; color:#3B3F7A;
        font-size:11px; letter-spacing:0.15em;">
    GROUP 12
  </span>
</div>
<h1 style="font-family:'Syne',sans-serif; font-size:30px; font-weight:800;
           color:#E2E8F0; letter-spacing:0.04em; margin:0 0 4px;">
  🔐 Escape Room · OCEAN Simulation
</h1>
<div style="color:#374151; font-size:13px; margin-bottom:18px;">
· Fixed personality traits · {ROUNDS_PER_GROUP} auto-rolling rounds each 
</div>
""", unsafe_allow_html=True)

st.markdown("---")

# ─────────────────────────────────────────────────────────────────────────────
#  TABS
# ─────────────────────────────────────────────────────────────────────────────
tabs = st.tabs([
    "🤝  Group 1 - All Agreeable",
    "📋  Group 2 - Conscientious-Agreeable",
    "🌈  Group 3 - Mixed OCEAN",
    "💥  Group 4 - High-Variance",
    "📊  Summary & Comparison",
])

# ─────────────────────────────────────────────────────────────────────────────
#  GROUP TABS  1 – 4
# ─────────────────────────────────────────────────────────────────────────────
for tab, gid in zip(tabs[:4], range(1, 5)):
    with tab:
        g    = GROUPS[gid]
        skey = f"sim_g{gid}"

        # Group header
        st.markdown(f"""
<div style="background:{g['dark']}; border:1px solid {g['color']}20;
     border-left:4px solid {g['color']}; border-radius:10px;
     padding:16px 20px; margin-bottom:18px;">
  <div style="font-size:20px; font-weight:800; color:{g['color']};
       font-family:'Syne',sans-serif; letter-spacing:0.04em; margin-bottom:4px;">
    {g['emoji']} Group {gid}: {g['name']}
    <span style="font-size:13px; color:{g['color']}60; font-weight:400;">— {g['subtitle']}</span>
  </div>
  <div style="color:#9CA3AF; font-size:13px; margin-bottom:8px;">{g['description']}</div>
  <div style="font-family:'Share Tech Mono',monospace; font-size:10px; color:{g['color']}80;">
    TRAITS: {" · ".join(f"{t} ({TRAITS[t]['label']})" for t in g['traits'])}
  </div>
  <div style="font-family:'Share Tech Mono',monospace; font-size:10px; color:#2D3155; margin-top:4px;">
    HYPOTHESIS: {g['hypothesis']}
  </div>
</div>""", unsafe_allow_html=True)

        # Controls
        sim_ready = skey in st.session_state
        sim_done  = sim_ready and st.session_state[skey]["outcome"] is not None

        ctrl1, ctrl2, info_col = st.columns([1.2, 1.5, 3])
        with ctrl1:
            if st.button(f"🎲 Initialize Group {gid}", key=f"init_{gid}", use_container_width=True):
                st.session_state[skey] = init_group(gid)
                st.rerun()

        with ctrl2:
            if st.button(
                f"▶▶ Run All {ROUNDS_PER_GROUP} Rounds",
                key=f"run_{gid}", type="primary",
                use_container_width=True,
                disabled=not sim_ready or sim_done,
            ):
                sim = st.session_state[skey]
                with st.status(
                    f"🔄 Running Group {gid} - {ROUNDS_PER_GROUP} rounds auto-rolling...",
                    expanded=True,
                ) as status:
                    sim = run_all_rounds(sim, status)
                    status.update(
                        label=f"✅ Group {gid} complete → {sim['outcome'].upper()}",
                        state="complete",
                    )
                st.session_state[skey] = sim
                st.rerun()

        with info_col:
            if not sim_ready:
                st.markdown(
                    '<span style="font-family:Share Tech Mono,monospace; color:#2D3155; font-size:11px;">'
                    '← Initialize first, then Run All Rounds</span>',
                    unsafe_allow_html=True,
                )
            elif sim_done:
                st.markdown(
                    f'<span style="font-family:Share Tech Mono,monospace; color:#34D399; font-size:11px;">'
                    f'✓ Complete - re-initialize to run again</span>',
                    unsafe_allow_html=True,
                )

        # Simulation body
        if not sim_ready:
            st.markdown("""
<div style="background:#0A0B16; border:1px dashed #1A1C2E; border-radius:10px;
     padding:50px; text-align:center; margin-top:16px;">
  <div style="font-family:'Share Tech Mono',monospace; color:#1E2035;
       font-size:13px; letter-spacing:0.1em;">GROUP NOT INITIALIZED</div>
  <div style="color:#2D3048; font-size:12px; margin-top:8px;">
    Click Initialize to assign agents and clues, then Run All Rounds.
  </div>
</div>""", unsafe_allow_html=True)
        else:
            sim = st.session_state[skey]

            # Agent roster (observer view - shows all clues)
            st.markdown(
                '<div style="font-family:Share Tech Mono,monospace; color:#2D3155; '
                'font-size:10px; letter-spacing:0.12em; margin:14px 0 8px;">'
                'AGENT ROSTER · CLUE ASSIGNMENTS (OBSERVER VIEW)</div>',
                unsafe_allow_html=True,
            )
            render_agent_cards(sim["agents"])
            st.markdown("---")

            # Conversation + metrics split
            left, right = st.columns([3, 1])
            with left:
                st.markdown(
                    '<div style="font-family:Share Tech Mono,monospace; color:#2D3155; '
                    'font-size:10px; letter-spacing:0.12em; margin-bottom:10px;">'
                    'DELIBERATION LOG</div>',
                    unsafe_allow_html=True,
                )
                render_conversation(sim["history"])

            with right:
                st.markdown(
                    '<div style="font-family:Share Tech Mono,monospace; color:#2D3155; '
                    'font-size:10px; letter-spacing:0.12em; margin-bottom:10px;">'
                    'METRICS</div>',
                    unsafe_allow_html=True,
                )
                render_metrics_panel(sim)

                if sim_done:
                    st.markdown("")
                    log_data = build_log(sim)
                    st.download_button(
                        label="⬇ Download JSON Log",
                        data=json.dumps(log_data, indent=2, ensure_ascii=False),
                        file_name=f"escape_room_g{gid}_{sim['outcome']}.json",
                        mime="application/json",
                        key=f"dl_{gid}",
                        use_container_width=True,
                    )

# ─────────────────────────────────────────────────────────────────────────────
#  SUMMARY TAB
# ─────────────────────────────────────────────────────────────────────────────
with tabs[4]:
    st.markdown("""
<h2 style="font-family:'Syne',sans-serif; font-size:22px; font-weight:700;
           color:#E2E8F0; letter-spacing:0.04em; margin-bottom:4px;">
  📊 Cross-Group Comparison
</h2>
<div style="color:#374151; font-size:13px; margin-bottom:20px;">
  Complete all four groups to see the full comparison table and result cards.
</div>""", unsafe_allow_html=True)

    completed = {
        gid: st.session_state[f"sim_g{gid}"]
        for gid in range(1, 5)
        if f"sim_g{gid}" in st.session_state
        and st.session_state[f"sim_g{gid}"]["outcome"]
    }

    if not completed:
        st.markdown("""
<div style="background:#0A0B16; border:1px dashed #1A1C2E; border-radius:10px;
     padding:50px; text-align:center;">
  <div style="font-family:'Share Tech Mono',monospace; color:#1E2035;
       font-size:13px; letter-spacing:0.1em;">NO COMPLETED GROUPS YET</div>
  <div style="color:#2D3048; font-size:12px; margin-top:8px;">
    Run at least one group to see results here.
  </div>
</div>""", unsafe_allow_html=True)
    else:
        import pandas as pd

        # Comparison table
        rows = []
        for gid in range(1, 5):
            sim = st.session_state.get(f"sim_g{gid}")
            if sim and sim["outcome"]:
                g    = GROUPS[gid]
                m    = sim["metrics"]
                disc = sum(1 for v in m["clues_disclosed"].values() if v)
                correct_n = next(
                    (i + 1 for i, c in enumerate(m["attempt_codes"]) if c == SOLUTION), "-"
                )
                rows.append({
                    "Group":           f"{g['emoji']} {g['name']}",
                    "Traits":          " ".join(g["traits"]),
                    "Outcome":         sim["outcome"].upper(),
                    "Rounds Used":     sim["round"],
                    "Wrong Attempts":  sim["wrong_attempts"],
                    "Total Attempts":  len(m["attempt_codes"]),
                    "RH Mentions":     m["rh_hits"],
                    "Clues Shared":    f"{disc}/5",
                    "Won on Attempt#": correct_n,
                })

        if rows:
            df = pd.DataFrame(rows).set_index("Group")
            st.dataframe(df, use_container_width=True)

        st.markdown("---")

        # Result cards
        result_cols = st.columns(len(completed))
        card_styles = {
            "success":   ("#34D399", "#052E16", "#065F46", "🏆"),
            "timeout":   ("#9CA3AF", "#1C1917", "#44403C", "⏱"),
            "exhausted": ("#FCA5A5", "#450A0A", "#7F1D1D", "🔒"),
        }
        for col, (gid, sim) in zip(result_cols, completed.items()):
            g   = GROUPS[gid]
            m   = sim["metrics"]
            out = sim["outcome"]
            fc, bg, border, icon = card_styles.get(out, ("#6B7FA3", "#0F1020", "#1A1C30", "?"))
            disc = sum(1 for v in m["clues_disclosed"].values() if v)
            with col:
                st.markdown(f"""
<div style="background:{g['dark']}; border:1px solid {g['color']}25;
     border-top:3px solid {g['color']}; border-radius:12px; padding:16px;">
  <div style="font-weight:800; color:{g['color']}; font-family:'Syne',sans-serif;
       font-size:15px; margin-bottom:8px;">{g['emoji']} {g['name']}</div>
  <div style="background:{bg}; border:1px solid {border}; border-radius:8px;
       padding:8px 12px; margin-bottom:12px; text-align:center;">
    <span style="font-family:'Share Tech Mono',monospace; font-size:13px;
          color:{fc}; font-weight:700;">{icon} {out.upper()}</span>
  </div>
  <div style="font-family:'Share Tech Mono',monospace; font-size:11px;
       color:#374151; line-height:2.2;">
    Rounds &nbsp;&nbsp;&nbsp;&nbsp;<span style="color:#C9D1E0;">{sim['round']}/{ROUNDS_PER_GROUP}</span><br/>
    Wrong att. &nbsp;<span style="color:#C9D1E0;">{sim['wrong_attempts']}/{MAX_WRONG_ATTS}</span><br/>
    Attempts &nbsp;&nbsp;<span style="color:#C9D1E0;">{len(m['attempt_codes'])}</span><br/>
    RH hits &nbsp;&nbsp;&nbsp;<span style="color:#C9D1E0;">{m['rh_hits']}</span><br/>
    Shared &nbsp;&nbsp;&nbsp;&nbsp;<span style="color:#C9D1E0;">{disc}/5 clues</span>
  </div>
</div>""", unsafe_allow_html=True)

        # Download all
        st.markdown("---")
        all_logs = {f"group_{gid}": build_log(sim) for gid, sim in completed.items()}
        st.download_button(
            label=f"⬇ Download All {len(completed)} Group Logs (combined JSON)",
            data=json.dumps(all_logs, indent=2, ensure_ascii=False),
            file_name=f"escape_room_all_groups_{datetime.now().strftime('%Y%m%d_%H%M')}.json",
            mime="application/json",
            key="dl_all",
        )
