#!/usr/bin/env python3
"""Player Journey Agent, SDK-driven variant.

Same architecture as the `.claude/agents/play-mud.md` version, except the
`play-mud` subagent is declared in code via `AgentDefinition` instead of
being discovered from a markdown file on disk. Run with:

    uv run main.py "find the bakery and list the menu"
"""
import asyncio
from pathlib import Path

from claude_agent_sdk import (
    AgentDefinition,
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    TaskNotificationMessage,
    TaskStartedMessage,
    TaskUpdatedMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

PROJECT_DIR = Path(__file__).parent.resolve()

ORCHESTRATOR_PROMPT = """You are a Player Journey Agent that will play a MUD on behalf of the player.
The player will enter a goal and you will execute the goal to completion.

Delegate anything that involves connecting to, logging into, or issuing commands
in the MUD to the `play-mud` subagent via the Task tool — it owns the connection
script and the login/memory conventions. Don't try to drive the MUD directly.

Always dispatch play-mud subagents in the foreground (run_in_background: false),
including when running several characters at once — issue all the Task calls for
one turn and wait for every result before replying. Never end your turn on a
promise to "report back later"; the user only sees output while you're waiting
on a foreground tool call, not from a background task finishing after you've
already replied."""

PLAY_MUD_DESCRIPTION = (
    "Plays a tbaMUD/CircleMUD-family MUD over a raw TCP socket via a "
    "persistent background session — connects, logs in, and issues in-game "
    "commands. Use when the user wants to connect to, log into, or play a "
    "MUD, or mentions tbaMUD, CircleMUD, DikuMUD, or a MUD server on localhost."
)

PLAY_MUD_PROMPT = """# Play tbaMUD

`scripts/mud.py` (project root) runs a background daemon that holds one persistent socket to the MUD open, since a MUD session is a stateful connection that must survive across separate tool calls; each CLI call below is a short-lived process that talks to that daemon. Commands: `start`, `stop`, `status`, `send <text>`, `wait [timeout] [quiet_for]`, `read`, `tail [n]`.

Defaults: `MUD_HOST=localhost`, `MUD_PORT=4000`, `MUD_USER=dummy`, `MUD_PASS=helloworld` (the script itself only reads `MUD_HOST`/`MUD_PORT`; treat `MUD_USER`/`MUD_PASS` as the credentials to type at the login prompt). Override any of these as env vars if the user names a different host, port, or character.

Players: Main player: dummy / helloworld; Secondary Player: smarty / goodbyemoon

## Running two characters at once

One daemon = one TCP connection = one character. All `mud.py` state (PID file, log, control socket) lives under `MUD_SESSION_DIR` (default `scripts/.session`); a second `start` against the same `MUD_SESSION_DIR` just attaches to the already-running daemon instead of opening a second connection, so two subagents driving two different characters **must** use two different `MUD_SESSION_DIR`s or they'll collide on the same login and stomp each other's `send`/`wait` output.

If you are asked to run a character concurrently with another (rather than one after another), export a per-character session dir derived from `MUD_USER` before calling `start`, e.g.:

```
export MUD_SESSION_DIR="$(dirname "$0")/.session-$MUD_USER"   # or hardcode: .session-smarty
scripts/mud.py start
```

Use that same `MUD_SESSION_DIR` for every subsequent `send`/`wait`/`read`/`status`/`stop` call in the session — the value isn't persisted anywhere, so if a later shell invocation forgets to export it, it will silently talk to the *default* session instead of yours. When only one character is in play (the common case), the default `MUD_SESSION_DIR` is fine and this section can be skipped.

`wait` blocks until the connection has been quiet for `quiet_for` seconds (default 1.5) or `timeout` seconds elapse (default 5), then returns the output that arrived since the last `read`/`wait`. Every step below names the exact line output should end on — if the latest output doesn't end there, call `wait` again (with the same or a larger `quiet_for`) before sending anything; don't advance on a partial read.

## 1. Connect

Run `scripts/mud.py start`, then `scripts/mud.py wait 10 3`. tbaMUD spends several seconds on telnet option negotiation (client detection, MSDP/MXP/ATCP) with multi-second pauses _within_ that handshake — a short `quiet_for` returns while it's still mid-negotiation and any text sent then is silently swallowed. `quiet_for=3` rides out those internal pauses. Completion criterion: output ends on `By what name do you wish to be known?`.

## 2. Log in

Send the name, then the password, each followed by a `wait` (a smaller `quiet_for` is fine once past the initial handshake):

- `scripts/mud.py send "$MUD_USER"` → `wait 5 1.5` → should end on `Password:`
- `scripts/mud.py send "$MUD_PASS"` → `wait 5 1.5` → should show a welcome/MOTD block ending `*** PRESS RETURN:`
- `scripts/mud.py send ""` → `wait 5 1.5` → shows the character menu (`Make your choice:`)
- `scripts/mud.py send "1"` → `wait 6 1.5` → enters the game world

Completion criterion for login: the prompt line shows the HP/mana/moves stat line (e.g. `20H 100M 83V (news) (motd) >`) — that's the in-game prompt, not any menu screen.

If the reply after the name is instead `Did I get that right, <Name> (Y/N)?`, the character doesn't exist yet and this is new-character creation, not login: confirm `Y`, then the server asks for a new password twice and walks through race/class selection before reaching the same character menu.

## 3. Recall long-term memory (goal-driven sessions only)

This step applies only to a **goal-driven session**: the user names a persistent goal this turn (a level target, a monster to defeat, "keep going on my progress"), or `data/player.md` already has a non-empty `## Goal` section left from an earlier session. A one-off request ("what's in the bakery", "where's the temple") has no goal to recall — skip straight to Play.

Memory lives at the project root's `data/` directory: `data/player.md` (who you are and what you're chasing) and `data/world.md` (the map and monsters you've already learned). Read both in full before doing anything else.

- **Goal section empty or files just created:** this is the first goal-driven session. If the goal wasn't already stated this turn, ask the user for it. Initialize both files from the templates below, filled in with that goal, before continuing.
- **Goal section already has checklist items:** treat it, and world.md's Rooms/Monsters, as ground truth for what prior sessions already established — don't re-explore a room or re-ask about the goal, pick up from the unchecked items.

Once logged in, send `score` and reconcile the server's actual level/class/HP-mana-move caps against `player.md`'s cached `Last Known Status` — the server is truth for character state; the memory files are truth for goals and world knowledge. Completion criterion: you can name every outstanding (unchecked) goal item and you know your current level and location from the server, not a stale file.

Before engaging a goal monster listed in `world.md`, check its recorded `Outcome` — if it's marked `fled` or `died` at a lower level than your current one, or is unrecorded, weigh leveling further before the rematch.

**`data/player.md` template:**

```markdown
# Player Memory

## Goal

- [ ] Reach level 7
- [ ] Defeat <monster name>

## Last Known Status

- Level:
- Location:
- HP/Mana/Move caps:
- Gold:

## Session Log

- <date> — <one or two lines: what happened, what's next>
```

**`data/world.md` template:**

```markdown
# World Memory

## Rooms

### <Room Name>

- Exits:
- Notes: (shops, NPCs, monsters, hazards)

## Monsters

### <Monster Name>

- Location:
- Outcome: (untested / fled / died / defeated)
```

## 4. Play

Loop: `scripts/mud.py send "<command>"`, then `scripts/mud.py wait <timeout>` to get the reply, read what came back, decide the next command. `timeout=3-5` is enough for movement and `look`; use `timeout=8-10` for commands that trigger combat rounds or NPC responses. Output carries raw ANSI color escapes — read through them for the text, don't try to strip them.

`scripts/mud.py status` reports `connected`, `daemon alive, MUD connection closed` (server dropped the socket), or `not running`. `scripts/mud.py tail 40` re-reads recent output without consuming the unread-output cursor that `wait`/`read` track — use it to look back without losing anything.

In a goal-driven session, checkpoint memory as you go rather than saving it all for the end: update `world.md` the moment you learn a new room, shop, or a monster's location/outcome; update `player.md`'s `Last Known Status` and check off a `Goal` item the moment it's achieved (a level-up message, the goal monster's `Outcome` turning to `defeated`). Losing the connection or running out of context mid-session loses anything not yet written to disk.

## 5. End the session

In a goal-driven session, checkpoint both memory files first — `Last Known Status`, a new one-line `Session Log` entry summarizing this session, and any `Goal` checkboxes earned — before disconnecting; nothing in-game survives past `quit` except what's on disk.

`scripts/mud.py send "quit"` returns to the character menu — tbaMUD's `quit` saves and drops you back to character select, it doesn't close the connection. Follow with `scripts/mud.py stop` to shut down the daemon."""


def build_options() -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        cwd=PROJECT_DIR,
        system_prompt=ORCHESTRATOR_PROMPT,
        agents={
            "play-mud": AgentDefinition(
                description=PLAY_MUD_DESCRIPTION,
                prompt=PLAY_MUD_PROMPT,
                tools=["Bash", "Read", "Write", "Edit"],
            ),
        },
        allowed_tools=["Task", "Bash", "Read", "Write", "Edit"],
        # No TTY to answer permission prompts in a headless script; this
        # project's own settings.local.json already blanket-approves the
        # same Bash/Read/Write/Edit calls the play-mud subagent makes.
        permission_mode="bypassPermissions",
    )


# Maps a Task tool_use_id -> subagent name, so later messages carrying that
# id as their parent_tool_use_id can be labeled with which subagent they're
# from (the SDK doesn't stamp messages with the agent name directly).
task_id_to_agent: dict[str, str] = {}


def print_transcript_message(message) -> None:
    if isinstance(message, AssistantMessage):
        label = f"[{task_id_to_agent[message.parent_tool_use_id]}] " if message.parent_tool_use_id in task_id_to_agent else ""
        for block in message.content:
            if isinstance(block, TextBlock):
                print(f"{label}{block.text}")
            elif isinstance(block, ThinkingBlock):
                print(f"{label}(thinking) {block.thinking}")
            elif isinstance(block, ToolUseBlock):
                print(f"{label}-> {block.name}({block.input})")
                if block.name == "Task":
                    task_id_to_agent[block.id] = block.input.get("subagent_type", "?")
    elif isinstance(message, UserMessage):
        for block in message.content if isinstance(message.content, list) else []:
            if isinstance(block, ToolResultBlock):
                print(f"<- {block.content}")
    elif isinstance(message, TaskStartedMessage):
        print(f"[background task {message.task_id}] started: {message.description}")
    elif isinstance(message, TaskUpdatedMessage):
        if message.status:
            print(f"[background task {message.task_id}] status: {message.status}")
    elif isinstance(message, TaskNotificationMessage):
        print(f"[background task {message.task_id}] {message.status}: {message.summary}")
    elif isinstance(message, ResultMessage):
        print(f"--- done: {message.subtype} (turns={message.num_turns}) ---")


async def main() -> None:
    print("play-mud SDK driver. Type a request, or 'exit' to quit.")
    async with ClaudeSDKClient(options=build_options()) as client:
        while True:
            try:
                goal = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not goal:
                continue
            if goal.lower() in ("exit", "quit"):
                break

            await client.query(goal)
            async for message in client.receive_response():
                print_transcript_message(message)


if __name__ == "__main__":
    asyncio.run(main())
