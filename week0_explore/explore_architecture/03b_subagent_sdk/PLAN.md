# Plan: Move `play-mud` from filesystem discovery to `AgentDefinition`

## Context

`03b_subagent_sdk` is currently an exact copy of `03a_subagent_sdk`: a Claude Code
project where `.claude/agents/play-mud.md` is picked up automatically by Claude
Code's own filesystem convention for subagents. There is no driver code of our
own yet — the "loading" is entirely implicit, done by the Claude Code CLI
scanning `.claude/agents/*.md`.

The goal of `03b` is to explore the equivalent architecture using the
**Claude Agent SDK** directly, where the subagent is declared in code via
`AgentDefinition` instead of being discovered from a markdown file on disk.
That means we're not just editing existing driver code (there isn't any) —
we're introducing a small Python script that acts as the orchestrator/main
agent, and moving `play-mud.md`'s frontmatter + body into an `AgentDefinition`
inside that script.

## Changes

1. **Add the SDK dependency**
   - Add a `requirements.txt` (or note in a short README) pinning
     `claude-agent-sdk`.
   - Confirm it's installed in whatever environment we test with
     (`pip install claude-agent-sdk`).

2. **Create `main.py` at the `03b_subagent_sdk` root** — the new entry point,
   replacing "run Claude Code CLI in this directory":
   - Takes a goal as a CLI arg (e.g. `python3 main.py "find the bakery and list the menu"`).
   - Builds `ClaudeAgentOptions(...)` with:
     - `cwd` pinned to the project directory, so the subagent's relative
       paths (`scripts/mud.py`, `data/player.md`, `data/world.md`) resolve
       the same way they do today.
     - `agents={"play-mud": AgentDefinition(description=..., prompt=..., tools=[...])}`
       — `description` and `prompt` ported verbatim from
       `.claude/agents/play-mud.md`'s frontmatter `description:` and body;
       `tools` becomes the list `["Bash", "Read", "Write", "Edit"]` (parsed
       from the current comma-separated `tools:` frontmatter field).
     - A short top-level `system_prompt` for the orchestrating agent telling
       it to delegate any MUD interaction to the `play-mud` subagent.
   - Uses `ClaudeSDKClient` (async) to stream the run and print
     assistant/tool messages to stdout so the run is observable, matching
     how we watched the transcript in the `01`/`02` explorations.

3. **Retire the filesystem-based definition**
   - Delete `.claude/agents/play-mud.md` (and the now-empty `.claude/`
     directory) once its content has been copied into `main.py`, so this
     variant is provably not relying on filesystem discovery anymore.

4. **Leave untouched**
   - `scripts/mud.py` — unchanged, still the deterministic MUD connection
     script the subagent shells out to.
   - `data/player.md`, `data/world.md` — unchanged, still the memory files
     the subagent reads/writes.
   - `.gitignore` — unchanged (`scripts/.session*` already ignored); add
     `__pycache__/` if needed once `main.py` exists.

5. **Verify**
   - Run `python3 main.py "find the bakery and list the menu"` (same smoke
     test used for architecture #1/#2) against the running MUD on
     `localhost:4000` and confirm: the orchestrator delegates to the
     `play-mud` subagent, the subagent drives `scripts/mud.py` exactly as it
     did under Claude Code, and it reaches the bakery and reports the menu.

## Open questions before I start

- Model for the subagent: leave unset (inherits the main agent's model), or
  pin it explicitly (e.g. `haiku`) the way `AgentDefinition` allows?
- Should `main.py` stream full transcript output to stdout for inspection,
  or just print the final result?
