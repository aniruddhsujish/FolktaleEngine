"""Phase 1 (Agentic): research a tale on Tavily, draft -> self-critique -> refine
dramatic narration (English), modeled as a LangGraph state machine.

Two explicit cycles:
  research:  agent <-> Tavily search    (gather plot/characters before drafting)
  critique:  agent -> critic -> agent   (refine the draft, capped at MAX_REVISIONS)

Adaptive thinking is on: the model self-decides reasoning depth per step (what to
search next, whether the draft is faithful/dramatic). It is incompatible with a
forced tool_choice, so tools are bound 'auto' and a nudge node covers the rare
turn where the model reasons without acting.

Output contract (consumed by cast.py -> synth.py):
  {"title": str, "logline": str, "lines": [{"role": <cast role>, "text": str}, ...]}
Lines are English; translate.py handles Kannada downstream.
"""

import json
from typing import Annotated, Literal, TypedDict

import yaml
from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_tavily import TavilySearch
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

import re
from pathlib import Path

load_dotenv()

MODEL = "claude-opus-4-8"
VOICES_PATH = "config/voices.yaml"
MAX_REVISIONS = 2  # critique-cycle cap
SEARCH_RESULTS = 5


def _voice_budget(voices_path: str = VOICES_PATH) -> tuple[int, int]:
    """(# male voices, # female voices) available for characters."""
    with open(voices_path) as f:
        cfg = yaml.safe_load(f)
    return len(cfg["male_voices"]), len(cfg["female_voices"])


class Character(BaseModel):
    name: str = Field(
        description="The character's name, used verbatim as a line speaker, e.g 'Behula'."
    )
    gender: Literal["male", "female"] = Field(
        description="Selects a gender-appropriate voice"
    )


class Line(BaseModel):
    speaker: str = Field(
        description="'narrator', or the EXACT name of a declared character"
    )
    text: str = Field(description="A short, spoken-aloud English line")


class SubmitScript(BaseModel):
    """Submit the finished multi-voice script. Call only after research + self-critique."""

    title: str
    logline: str = Field(description="One-sentence hook for the episode.")
    characters: list[Character] = Field(
        description="Every recurring named character and their gender"
    )
    lines: list[Line]


class State(TypedDict):
    messages: Annotated[list, add_messages]
    script: dict | None  # set once accepted -> graph ends
    revisions: int


SYSTEM = """You are a dramatist who retells public-domain Indian folk tales, myths, and \
regional epics as short multi-voice audio scripts.

Workflow:
1. RESEARCH with tavily_search: pick a lesser-known but public domain tale (mythology, \
regional epics, local-hero folklore - dramatic, multi-character, not a children's fable). \
Confirm it's plot, characters, and that it is a public-domain tradition, not a copyrighted retelling.
2. DRAFT in your own words (never copy a source): a narrator carries the story; characters \
speak in their own voices. Be respectful of religious and regional sensitivty.
3. SUBMIT with SubmitScript. A critic may send it back with notes - revise and resubmit.

CAST RULES (a fixed voice budget - stay within it):
- Declare every recurring character in `characters` with their gender ("male" or "female").
- Use at most {n_male} male and {n_female} female named characters. If the tale needs more \
of one gender, merge minor ones or voice them through the narrator.
- Each line's `speaker` is either "narrator" or the EXACT name of a declared character; reuse \
the same name for the same character throughout.
- Reserve named characters for recurring speakers. Fold one-off/minor speakers (a passing \
stranger, a crowd, a spirit seen once) into the narrator (e.g. "the corpse warned him to turn back...).

STYLE - write english taht translates cleanly into a vernacular Indian lnaguage (the audience \
hears only the translation, never your English):
- Use plain, concrete, direct language; short sentences, one idea each. Keep the drama in what \
happens and waht characters say, not in ornate wording.
- Do NOT use figurative similes/ metaphors, poetic or archaic inversions, or English idions - a \
translator renders them wrong. Say it plainly: not "she went thin" but "she ate less so the boy \
could eat"; not "no soul knew" but "nobody knew"; not "strong as a young bull" but "very strong". \
- Indian languages distinguish elder vs younger siblings and formal vs intimate address, so state \
every relationship explicitly and the SAMe way each time - always "her younger brother Khamba", \
"his elder sister Khamnu"; never just "brother", "the boy" or a bare pronoun when it could be \
ambiguos. The translator picks the wrong kinship/ politeness word when the relationship isn't spelled out.
- Keep proper names simple

Lines are short, spoken-aloud English. 20-40 of them."""

CRITIC = """You are a script editor. Judge this folk-tale script on faithfullness, drama, \
and weather it actually uses the multiple voices. Reply with APPROVE if it's ready, or \
REVISE followed by 2-4 specific, actionable notes."""


def generate_script(
    brief: str = "Pick any vivid Indian folk tale or regional myth.",
    state: str | None = None,
) -> dict:
    """Run the LangGraph agent and return the structured script dict.

    `state` (optional): bias the agent toward a tale rooted in that Indian state's own
    tradition (e.g. "Kerala", "Manipur"). None = no regional bias (pick anything)."""
    n_male, n_female = _voice_budget()

    if state:
        brief = (
            f"{brief} The tale MUST originate from the Indian state of {state}: choose "
            f"from {state}'s own regional mythology, epics, or local-hero folklore, and "
            f"confirm the regional origin while researching."
        )
    llm = ChatAnthropic(model=MODEL, max_tokens=16000, thinking={"type": "adaptive"})
    tavily = TavilySearch(max_results=SEARCH_RESULTS)
    agent_llm = llm.bind_tools([tavily, SubmitScript])

    def agent(state: State) -> dict:
        return {"messages": [agent_llm.invoke(state["messages"])]}

    def nudge(state: State) -> dict:
        # Adaptive thinking can return a turn that reasons put calls no tools - push it onward
        return {
            "messages": [
                HumanMessage(
                    content="Continue: search more, or submit with SubmitScript."
                )
            ]
        }

    def critique(state: State) -> dict:
        call = state["messages"][-1].tool_calls[0]  # Get the submit script call
        script = call["args"]
        verdict = llm.invoke(
            [SystemMessage(content=CRITIC), HumanMessage(content=json.dumps(script))]
        ).text

        if "APPROVE" in verdict or state["revisions"] >= MAX_REVISIONS:
            return {"script": script}

        # Respond to the tool call with the critic's notes, then loop back to agent
        return {
            "messages": [ToolMessage(content=verdict, tool_call_id=call["id"])],
            "revisions": state["revisions"] + 1,
        }

    def route_agent(state: State) -> str:
        last = state["messages"][-1]
        if not last.tool_calls:
            return "nudge"
        return "critique" if last.tool_calls[0]["name"] == "SubmitScript" else "tools"

    def route_critique(state: State) -> str:
        return END if state.get("script") else "agent"

    g = StateGraph(State)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode([tavily]))
    g.add_node("critique", critique)
    g.add_node("nudge", nudge)
    g.add_edge(START, "agent")
    g.add_conditional_edges(
        "agent",
        route_agent,
        {"tools": "tools", "critique": "critique", "nudge": "nudge"},
    )
    g.add_edge("tools", "agent")
    g.add_edge("nudge", "agent")
    g.add_conditional_edges("critique", route_critique, {"agent": "agent", END: END})
    app = g.compile()

    final = app.invoke(
        {
            "messages": [
                SystemMessage(content=SYSTEM.format(n_male=n_male, n_female=n_female)),
                HumanMessage(content=brief),
            ],
            "script": None,
            "revisions": 0,
        },
        config={"recursion_limit": 25},
    )
    return final["script"]


def save_script(script: dict, out_dir: str = "data/scripts") -> str:
    """Persist a generated script as JSON (cast.py reads this) and return the path"""
    slug = re.sub(r"[^a-z0-9]+", "-", script["title"].lower()).strip("-")
    path = Path(out_dir) / f"{slug}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(path)


if __name__ == "__main__":
    import sys

    # Optional: `python src/script.py --state Kerala` biases the tale toward that state.
    state = None
    if "--state" in sys.argv:
        i = sys.argv.index("--state")
        state = sys.argv[i + 1] if i + 1 < len(sys.argv) else None

    script = generate_script(state=state)
    path = save_script(script)
    print(f"{script['title']} - {script['logline']}\n")
    for line in script["lines"]:
        print(f"[{line['speaker']}] {line['text']}")
    print(f"\nSaved -> {path}")
