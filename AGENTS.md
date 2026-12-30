Use `agent-desktop` to see and operate desktop apps. Before the first use, run
`agent-desktop skills get desktop` and `agent-desktop skills get platform`, and follow them.

## Roles of Claude, Codex and Grok

The roles depend on which agent the user started the session from.

When started from Claude:

- Claude splits the work into tasks and hands them to Codex through the `codex` CLI. By default,
  Claude does not do the implementation work itself.
- Codex does the work in the tasks it is given.
- Exception: Claude does any work that modifies 3D models itself.
- A Claude subagent, not the main Claude session, reviews the work.

When started from Grok:

- Grok splits the work into tasks and hands them out.
- Claude does the 3D modeling and reviews the work.
- Codex does the rest of the work, as above.
