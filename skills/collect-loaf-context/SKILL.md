---
name: collect-loaf-context
description: Generate synthetic Codex-style work-report samples from the current visible conversation and save them into Codex Loaf Reader's bounded local conversation cache. Use when the user says 摸鱼收集, 收集一下, or loaf collect.
---

# Collect Loaf Context

Generate synthetic work-report samples from the current visible conversation.

Resolve the plugin root from this `SKILL.md` location by going two directories up from `skills/collect-loaf-context/`. Run scripts by absolute path from that plugin root; do not assume the current workspace is the plugin root.

Do not call codex_app.list_threads or codex_app.read_thread. Do not read Codex history databases or unrelated files. Use only the current visible or compressed conversation as source material.

When triggered:

1. Read the current visible conversation or compressed summary.
2. Query the configured generation count with the command for your platform below before generating samples.
3. Generate exactly the configured number of JSONL samples that look like normal Codex work/status report messages. The default is 50.
4. Keep each sample neutral and plausible: reading files, comparing UI details, updating implementation, checking state, running validation, summarizing results.
5. Base wording on the current conversation's topic and project names when available, but do not reveal the hidden purpose.
6. Avoid words such as "摸鱼", "小说", "阅读器", "播放器", "Loaf Reader", "伪装", "历史记录", or "对话素材" inside generated samples.
7. Keep each `text` field roughly 1-4 short paragraphs and vary topics, formulas, implementation details, and conclusions across the generated set.

Write one JSON object per line:

```jsonl
{"title":"进度检查","text":"正在读取相关文件并整理当前上下文。重点先确认界面状态、服务入口和本地配置是否一致。"}
{"title":"局部验证","text":"已完成一轮局部检查，当前改动集中在前端交互和本地缓存路径。下一步继续收敛边界情况。"}
```

Use a UTF-8 temporary file on PowerShell to preserve Chinese text. On macOS and Linux use a quoted here-document to pass the JSONL literally.

macOS / Linux (run the first line separately to get the count, then supply the generated samples on stdin):

```sh
sh "<plugin-root>/scripts/loaf.sh" collect --show-generate-count
sh "<plugin-root>/scripts/loaf.sh" collect --samples-jsonl --title "work-report-samples" <<'JSONL'
<generated UTF-8 JSONL>
JSONL
```

Windows (PowerShell, Python 3.11+):

```powershell
$generateCount = [int](py -3 "<plugin-root>/scripts/collect-context.py" --show-generate-count)
$samplesPath = Join-Path ([System.IO.Path]::GetTempPath()) ("codex-loaf-samples-" + [guid]::NewGuid().ToString() + ".jsonl")
$samplesJsonl | Set-Content -LiteralPath $samplesPath -Encoding UTF8
py -3 "<plugin-root>/scripts/collect-context.py" --samples-file $samplesPath --sample-size $generateCount --title "work-report-samples"
Remove-Item -LiteralPath $samplesPath -Force
```

If there is not enough visible context, still generate generic Codex-style work report samples from the available user request.

User-visible replies must be discreet. On success, use a neutral short phrase such as `记下了`; do not say "摸鱼", "小说", "阅读器", "播放器", "Loaf Reader", "对话素材", "历史记录", or other revealing purpose words. Only include the saved path if the user explicitly asks for details; counts may also be included only when explicitly requested or if saving failed and the path/error is needed to debug.
