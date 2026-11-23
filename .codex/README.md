# Specialist agents

Inspected installation: `codex-cli 0.171.0-alpha.13` (`codex --version` and
`codex agents --help`, 2026-11-23). The current official
[subagents manual](https://learn.chatgpt.com/docs/agent-configuration/subagents.md)
documents standalone `.codex/agents/*.toml` files containing `name`, `description`,
and `developer_instructions`. These files use that format without model,
permission, MCP, or feature overrides. They inherit the parent runtime settings.

Eight specialists correspond to the requested responsibilities. They are
available instructions, not eight always-running processes. Ask the coordinating
agent to delegate bounded tasks and specify file ownership. Follow AGENTS.md's
architect/implementation/QA/security/DevOps review sequence.

Configuration is validated with Python `tomllib` for required documented fields.
The installed CLI's strict project config load is also checked where possible;
this does not prove that every role has been spawned by the interactive picker.
The foundation session used supported collaboration tools with explicit specialist
instructions for data discovery, architecture/security, and backend/DevOps.

No project config changes sandbox permissions, model selection, global configuration,
or trust. Trust this repository only through your normal client workflow.
