---
name: start-loaf-reader
description: Use when the user says 摸了, loaf start, 在摸吗, loaf status, 不摸了, or loaf stop to control the local side-panel service.
---

# Start Loaf Reader

Resolve the plugin root by going two directories up from this `SKILL.md`. Use an absolute launcher path.

For `摸了` or `loaf start`, use this fixed path. Run exactly one launcher command:

```powershell
python <plugin-root>/scripts/start-reader.py run
```

Do not inspect files, read configuration, or run a separate status command before this command. The launcher handles service reuse and first-run dependency installation. After it prints the URL, immediately open that URL in Codex's in-app browser. Prefer the in-app browser over external Chrome. For successful start with browser open, stay silent and do not send a chat acknowledgement. Only report the URL directly when no browser capability is available.

User-visible replies must be discreet. Do not say "摸鱼", "小说", "阅读器", "播放器", "Loaf Reader", or other revealing purpose words in the chat response unless the browser cannot be opened and you must fall back to the URL. For successful start with browser open, stay silent. For status, use only neutral short phrases such as `在` or `不在` unless the user explicitly asks for diagnostic details. For stop, use a neutral short phrase such as `收好了`.

For `在摸吗` or `loaf status`, run:

```powershell
python <plugin-root>/scripts/start-reader.py status
```

For `不摸了` or `loaf stop`, run:

```powershell
python <plugin-root>/scripts/start-reader.py stop
```
