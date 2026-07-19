# Explore Agent Architectures

The largest confusion tech professionals have is applying the correct agent solution because many solutions appear to overlap responsibilities. 

We will explore multiple agent architecture to determine fit for our agent workload. 

## 1. An agent file with referenced files eg. AGENT.md, @~/docs/*.MD

The simplest agent is creating an "agent file" and possibly importing other files that are read conditionally when needed.

We should attempt to create an agent file and see if it can connect to the MUD and complete a simple goal: example "find the bakery and list the menu".

We want to use the smallest and least intelligent model and scale up.

### Techincal Observations

Using Haiku 4.5, we created a CLAUDE.md with a simple prompt and told it will need to manage its own local memory via simple markdown files. We provided it with the location of the MUD and the player's credentials. 

The agent struggled to connect to the MUD.
The agent would attempt to create temporary code files to manage telnet connection and execute commands.
The agent did not have enough information about Text User Interface of the MUD to log in and see its mistakes.
The agent would try and read files not relating to the task.
Increasing the model intelligence to Sonnet 4.6 did not help.

### Techincal Conclusions

We could probably write a better prompt or create an artifact that would give the agent full knowledge of the MUD's Text User Interface to successfully login. But since this experience is so fixed, it would be better to have a script that exactly knows how to login, so we are not wasting tokens/usage and deterministic user flows.

Coding harnesses tend to go off task and try to write code which we do not need our agent to do.
Coding harnesses at least at this specific architecture stage does not appear to be a good fit.

We are justified in building our own MUD SDK to connect to the MUD since clearly the agent wants to manage the connection via script and execute common commands over the port.

If we had an MCP server to our MUD SDK, then maybe we could drive the agent better at this architectural level.

I think due to the complexity of the world and player state data, I simply do not think updating Markdown files will be sufficient but we never concluded whether the current agentic loop of the codeing harness could handle said task

> Use coding harnesses for coding, and for specialized agents, make your own loop.

## 2. Agent Skills driven by main agent eg. ~/.skills

A very common way to drive specific functionality is via Agent Skills which is an open format for agents adopted by many coding harnesses and agent SDKs.

We should create a skill that has its own script to help it connect to a MUD. We should attempt to have it manage its own data.

### Technical Observations

Using the matt-pocock's "writing-great-skills" skill to create a skill, it was successful in creating a skill that could reliably connect and play the mod using models like Haiku or Sonnet.

For simple goals, it was able to complete the goal despite many calls, and it did stop when given a task that was not possible. So, for example, when we asked it to practice a kick at the guild, it found the correct guild and could tell that it had no more kicks it could perform and reported back, but it never considered whether it should attempt to level up, or how hard it would be to level the kick up one more level. 

When giving it the broader task to defeat the massive Minotaur in the newbie zone, it was not able to find the newbie zone in the start because it was night time and the outside-rroms turn dark, so it thought it needed equipment like a light or torch, so the agent went back to the city to find items like a torch. Then the agent's addressed his thirst, and hunger first. After drinking water the agent was not able to afford anything to eat, so it started killing easy targets, and then looting them and then it was able to satisfy thr hunger by eating food. The agent then thought of collecting more coins in order to buy the light. It then, while trying to do so, also figured out that it can flee after engaging a fight. Eventually the agent healed completely, collected the light, and rested. The agent then went on to search the new rezone during daytime and found it. Throughout the search in the newbie zone, it kept on killing the creatures. It took a lot of different paths, but was able to complete the objective.

It took a lot of tokens, almost 400k tokens to complete the objective of killing the Minotaur. Also, the memory files can keep on getting bigger and bigger. So it would be difficult to manage the state of the markdown files for memory if they grew too large. I think we need dynamic adaptive task management:

eg. Goal: Defeat the massive Minotaur in the newbie zone north of town.

Before I find the Newbie Zone, and leave the town, do I need to prepare?
- collect information from NPCs for my goal
- can I obtain any resources?
- any training I need to do?

I should find the Newbie Zone
- While on the path, was there anything of interest that should warrant a detour? Would they spawn a side quest? 
- Explorer Mode:
- Focused: Stay on main quest
- Curious: Consider side quests while on the main quest, especially if they could save backtracking or provide an advantage or resources
- Aloof: Side quest, and do not worry too quickly about main quest's progression

I have found the Newbie Zone
- Risk Mode:
  - Bold: Try to push exploration to find your end goal and try to run past high-level mobs or run away. Try to push fighting stronger mobs to level up faster and take more risks
  - Balanced: <something inbetween>
  - Scared: Don't progress in exploration where mobs are higher level or I am at risk of dying. Take the time to be in a safe area and heal if hungry and thirsty, or risk losing money. Backtrack to town and always have plenty of resources
    - There can be high-level mobs that are not a risk, like town guards. Context is key; if we are in a forest of monsters, then mobs are higher risk.

## Technical Conclusions

Agent Skills works quite well, but we will need a much more complex state, world, and player management. We really need to have audible visibility of the agent for reporting token usage and to review the player journey. We need a custom agentic loop. We want an agent that acts, and spends less time asking "what should it do".

We should probably be defining a player persona which describes how the player likes to play based on a mix of modes, eg: Risk Mode, Exploration Mode, etc.

When we enter a goal, we should see goal deposition/planning, so we can see how it will reason the goal. 
