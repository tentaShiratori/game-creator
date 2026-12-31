Use `agent-desktop` to see and operate desktop apps. Before the first use, run
`agent-desktop skills get desktop` and `agent-desktop skills get platform`, and follow them.

## Roles of Claude, Codex and Grok

The roles depend on which agent the user started the session from. In both cases, Grok
generates the images; see "Image generation" below.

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

## Image generation

Grok generates all images (concept art, reference sheets, illustrations), whichever agent started
the session. Codex and Claude do not generate them, and do not substitute SVG or code-drawn
pictures. This does not change 3D models: Claude makes those.

Write the instructions to a Markdown file, then run this from the repository root:

```powershell
grok --prompt-file <prompt.md> --always-approve --tools 'read_file,GenerateImage' --deny 'Bash' --no-subagents --output-format plain
```

- On this Windows setup, `grok` is a PowerShell script (`%LOCALAPPDATA%\cursor-agent\grok.ps1`).
  Call it from PowerShell (`pwsh`); Git Bash does not find it.
- A headless run cannot show an approval prompt, so image generation is refused without
  `--always-approve`. `--tools` and `--deny` limit Grok to reading files and generating images.
  Never use `--always-approve` without that restriction.
- Run it in the background and do other work meanwhile.

In the prompt file:

- Name each reference image by its repository path and say what it is for.
- Describe the picture in English. When editing an image, state what must stay unchanged.
- List the distinguishing features that must be right (e.g. exactly two horns, one broken).
- Ask Grok to compare the result with these conditions, and limit the retries (e.g. two).
- Tell Grok to report failure rather than draw the picture with code.
- Ask for the path of the single best image.

After generation:

- Grok writes JPGs under `~/.grok/agent-host/projects/<project>/assets/` and reports the path. With
  the tools above it cannot copy or convert files, so the calling agent copies the chosen image into
  the repository under a new name. Never overwrite an existing image.
- The calling agent opens the image and checks it against the design settings before reporting.
