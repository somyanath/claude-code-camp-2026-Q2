# Preweek Technical Documentation

## Technical Goal
I plan to understand what different kinds of agent architecture can we implement to solve a non-coding problem. In our case the problem was to create an agent that can play a MUD and then achieve a given goal on its own without any further instructions.

My aim is to understand the below examples of agent architectures that scale with effort:
- An agent file with a referenced file: sample agent.md, @~/docs/*.md
- Agent Skills driven by Main Agent. eg. ~/.skills
- Filesystem Subagent driven by a coding harness or coding agent SDK. eg. ~/subagents
- AI workflow automation platform eg. n8n
- Use a generic AI agent SDK that leverages plug and play generic AI packages
- Use low level first-party LLM SDKs and write our own agentic loop
- User REST APIs directly, write our own agentic loop
  - The agent pink loop is a model-driven orchestration with middleware problematic guidance
  - The agentic loop is code-driven orchestration


## Technical Uncertainity
I was unsure about the below things:

- As to how much hand-holding a coding harnesses agentic loop would need to solve a non-coding workflow.
- As to how the agent would be able to communicate with the MUD as there is no strict API
- In what kind of scenarios the agent would get stuck and would not be able to figure out a way ahead.
- Even if the agent is able to achieve the goal, how much efficient would the agent be in achieving the goal in terms of token usage and time taken
- As to which thinking mode of the LLMs and other intelligent parameters is sufficient enough to hold memory and drive decisions for work specific use-case

## Technical Hypotheses
- I think the agent will face issues in communicating with the MUD without an interface
- I assumed that all of the agent architecures would be able to achieve the goal

## Technical Observations
- An Agent.md could not connect to the MUD, it could produce scripts but it was unreliable in creating a connection to the MUD and needed knowledge of the deterministic TUI of the MUD
- Skills and Subagents performed accompanied with a script to manage the nc session. They were able to play the MUD, but maybe not efficiently
- The coding harness were able to achieve memory for achieving the task by using markdown files, but it produced brittle navigation instructions

```sh
To reach the **Newbie Zone** from Temple: Temple
- `north` to Altar
- `north` to Behind The Temple Altar
- `north` to Great Field
- `north` to Great Field
- `east` to to Newbiew Zone Entrance (strange structure room)
- `north` to to Enter corridor
```

## Technical Conclusions
- Skills and subagents are capable to driving the MUD
- We do need specialised memory for map navigation and world data
- We opened a new technical use-case of, if we should have our agent handle multiple sessions of multiple players, playing at the same time since so-op is a common factor in MUDs which we forgot to consider in our design
- We could not explore the n8n specialised loops due to technical restraints executing external scripts
- Emplementing our own specialised loops remain technical uncertain and will need to be explored in depth in Week 2

## Key Takeaway
When we have a specialized use case, like playing a MUD, we likely cannot leverage generic SDKs for agents because we need specialized tooling and agentic loops. 