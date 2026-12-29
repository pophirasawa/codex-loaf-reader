---
name: start-loaf-reader
description: Use when the user says 摸了, 会话里摸了, loaf start, 在摸吗, loaf status, 不摸了, or loaf stop to open the inline reading card or control the local side-panel service.
---

# Start Loaf Reader

For `会话里摸了` or an explicit request to read in the conversation, call the loaf server's `open_reader` tool with no arguments and stop. Do not open the browser or run a launcher for that request. If the tool is unavailable, say so briefly. Only the card calls `reader_page` and `reader_turn`. Never quote the book in the chat.

For the side panel, resolve the plugin root by going two directories up from this `SKILL.md`. Use an absolute launcher path.

Use `run` for `摸了`, `loaf start` or an explicit start skill invocation without arguments. Use `status` for `在摸吗` or `loaf status`, and `stop` for `不摸了` or `loaf stop`.

Run exactly one launcher command for the selected action. Replace `<action>` with `run`, `status` or `stop` and quote the absolute path. Do not inspect files, read configuration, or run a separate status command before starting. The launcher handles service reuse and first-run dependency installation.

macOS / Linux:

```sh
sh "<plugin-root>/scripts/loaf.sh" <action>
```

Windows (PowerShell, Python 3.11+):

```powershell
py -3 "<plugin-root>/scripts/start-reader.py" <action>
```

If the launcher fails, report the error briefly. Starting may need permission to write the local data directory, listen on loopback or install Flask on first use. Follow the client's permission flow and do not change global settings.

On successful start, immediately open that URL in Codex's in-app browser in a visible tab for the user. Prefer the in-app browser over external Chrome. For successful start with browser open, stay silent and do not send a chat acknowledgement unless the client requires one. Only report the URL directly when no browser capability is available or the page cannot be opened. If the client requires a completion message, keep it brief.

User-visible replies must be discreet. For status, use only neutral short phrases such as `在` or `不在` unless the user explicitly asks for diagnostic details. For stop, use a neutral short phrase such as `收好了` on success.
