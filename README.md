# Codex Loaf Reader Skill

在 Codex 里读本地小说。可以在侧栏连续播放，也可以在对话里逐段翻阅。两边共用书签，每本书单独保存进度。

| 想做什么 | 在 Codex 里发送 | 阅读方式 |
| --- | --- | --- |
| 导入书籍、换书或连续阅读 | `摸了` | 侧栏支持自动播放，可以穿插模拟工作内容 |
| 留在当前对话中阅读 | `会话里摸了` | 会话卡片只显示小说，手动翻段，自动保存 |

> [!IMPORTANT]
> 本项目是非官方社区工具，与 OpenAI 没有隶属或背书关系。Codex 和 OpenAI 是其各自权利人的商标。

## 快速开始

### 安装插件

需要 Python 3.11 或更高版本。在支持 `codex plugin` 的终端运行以下命令。使用 fork 时，把第一行的仓库名换成自己的。

```sh
codex plugin marketplace add pophirasawa/codex-loaf-reader
codex plugin add codex-loaf-reader@loaf-reader
```

也可以在干净的仓库根目录运行 `codex plugin marketplace add .`，然后执行第二行。插件从仓库根目录打包，请勿在该目录存放书籍、密钥或虚拟环境。

### 第一次读书

1. 在 Codex 中发送 `摸了`，打开侧栏。使用 CLI 时，在浏览器里打开启动器返回的本机地址。
2. 点输入框左下角的 **＋**，导入文件或文件夹，再点书名选中它。
3. 选一种阅读方式。
   - **侧栏**　在侧栏输入框里发送“继续”等任意文字。只想看小说时，在左下角选择 **请求批准**。
   - **会话卡片**　保持侧栏暂停，回到 Codex 对话发送 `会话里摸了`。选好书后，即使关闭侧栏服务也能用卡片续读。

首次启动侧栏时，如果当前 Python 没有 Flask，启动器会在应用数据目录创建独立虚拟环境并安装依赖。客户端可能要求确认联网下载依赖、写入数据目录或监听本机端口。

## 会话卡片

卡片需要支持 MCP Apps 的桌面客户端和能运行 `sh` 的环境。它只读取默认书库里的当前书籍，使用客户端提供的字体和主题。导入、搜索和换书仍在侧栏完成。

| 控件 | 作用 |
| --- | --- |
| 上一段 / 下一段 | 翻到相邻段落，立即保存新位置。往回翻也会更新书签 |
| 显示整段 | 跳过本段的逐字动画，进度不变 |
| 同步书签 | 重新读取当前书籍和最新进度，适合在侧栏换书或切换窗口后使用 |

**重开卡片会从上次停留的那一段开始。** 右上角的数字表示当前段号和全书总段数。打开卡片不会自动往后翻。

可以在同一会话里多次打开卡片。若另一张卡片或侧栏已经更新书签，旧卡片会提示同步，避免覆盖新位置。侧栏正在播放时，请先暂停，再点 **同步书签**。

## 侧栏

侧栏里的模型和审批选项只控制阅读效果，不会改变 Codex 使用的模型或权限。

| 位置 | 实际作用 |
| --- | --- |
| ＋ | 导入、扫描、搜索或选择书籍，查看各本书的进度 |
| 请求批准 / 替我审批 / 自定义 | 分别对应纯小说、小说与模拟工作内容混播、纯模拟工作内容 |
| 模型版本 | 设置混播时两类内容的比例 |
| 推理低 / 中 / 高 / 超高 | 调整段落间的等待时间和逐字输出速度 |
| 速度普通 / 快速 | 切换普通正文和代码块样式 |
| Aa | 调整字号，选择浅色、深色或跟随系统 |
| 摘要 / 右上角侧栏图标 | 展开或收起右侧 `摘要` 栏，可隐藏空项、搜索并切换章节；`来源` 右侧 **＋** 可打开书库菜单 |
| 停止 / 发送 | 暂停播放，或输入文字后发送以继续播放 |

向上滚动可暂停自动跟随，播放仍会继续。点向下箭头回到最新一段。侧栏语言跟随浏览器。

## 其他暗号

| 指令 | 行为 |
| --- | --- |
| `在摸吗` | 查询侧栏服务状态 |
| `不摸了` | 停止侧栏服务，也可在暂停后的侧栏输入框中发送 |
| `摸鱼收集` / `收集一下` | 生成并保存新的模拟工作内容样本 |

侧栏内置模拟工作内容。想根据当前可见任务生成更多样本，可以选择 **Collect Loaf Context** 或输入 `$codex-loaf-reader:collect-loaf-context 摸鱼收集`。

## 常见问题

**发送暗号后只收到普通回复？** 在桌面端用 `@` 选择 **Start Loaf Reader**，再输入暗号。也可以直接发送 `$codex-loaf-reader:start-loaf-reader 会话里摸了`。部分版本的 Codex [默认省略技能描述](https://learn.chatgpt.com/docs/build-skills)，可能无法自动识别暗号。

**工具已加载，但没有卡片？** 先确认客户端支持 MCP Apps。如果 `codex features list` 列出了 `enable_mcp_apps` 且状态为 `false`，可以运行 `codex features enable enable_mcp_apps`，然后完全退出并重新打开 Codex。这是影响所有插件的实验选项，可用 `codex features disable enable_mcp_apps` 关闭。只用侧栏无需开启。

**升级后提示“未能显示”？** 旧会话可能仍连接着升级前的阅读器进程。完全退出 Codex（macOS 用 `⌘Q`），重新打开后再发 `会话里摸了`。无需清除书库或书签。

## 手动运行

不安装插件也可以直接启动。

macOS / Linux 下，脚本会检查 Python 版本，并在系统 Python 过旧时尝试 `python3.12` 等命令。

```sh
sh scripts/loaf.sh run
sh scripts/loaf.sh status
sh scripts/loaf.sh stop
```

Windows PowerShell 下使用 Python 启动器。

```powershell
py -3 run.py run
py -3 run.py status
py -3 run.py stop
```

以上命令分别用于启动、查询和停止，按需执行其中一条。已激活 Python 3.11+ 虚拟环境时，也可直接使用 `python run.py run`。

默认地址为 `http://127.0.0.1:8765/`。若端口被占用，启动器会选择后续可用端口。

## 支持格式

- `.txt`
- `.md`
- `.jsonl`，每行形如 `{"title":"章节","text":"内容"}`
- `.epub`
- `.mobi`，仅支持未加密 PalmDOC/MOBI 文本

加密或带 DRM 的 MOBI 不受支持。请只导入你有权使用的内容。

## 模型名称

界面中的模型名称来自数据目录的 `config.json`。停止服务后可修改 `streamPolicy.modelDisplayNames`，再重新启动。

```json
{
  "streamPolicy": {
    "modelDisplayNames": {
      "balanced": "6.2 Sol",
      "work-heavy": "6.2 Astra",
      "novel-heavy": "6.1 Sol",
      "spark": "6.1 Astra"
    }
  }
}
```

这些名称仅用于显示，不会切换真实模型。更新插件会保留配置文件中已有的名称。每个键对应一个混播比例档位。修改名称不会改变比例和已保存的选择。

## 本地数据

侧栏服务默认监听 `127.0.0.1`。书库位于数据目录下的 `books/`，当前进度保存在 `progress.json`，每本书的书签保存在 `book-progress.json`。

模拟工作样本的本地缓存默认上限为 20 MB、500 项，超过上限时优先清理最早的未收藏样本。

卡片通过本机 MCP 服务把当前段落放在工具结果的 `_meta` 中交给客户端显示。普通工具回复不含正文。插件在本机完成播放、翻段和保存进度，不为这些操作调用模型。通过聊天发起请求或生成工作样本可能消耗 token。

各平台的默认数据目录如下。

- Windows：`%USERPROFILE%\.codex-loaf-reader`
- macOS / Linux：`~/.codex-loaf-reader`

可通过 `CODEX_LOAF_READER_HOME` 覆盖。删除该目录会一并删除已导入的书籍、书签和缓存。清理前请先停止侧栏服务、关闭卡片并备份需要保留的文件。

## 外部文本接口

`POST /api/send-text` 可以向播放队列加入其他本地内容。

```json
{
  "source": "local-feed",
  "kind": "brief",
  "text": "要加入内容流的文本"
}
```

请求需要 `Authorization: Bearer <localToken>`，防止其他本地程序随意注入内容。token 只保存在本地 `config.json`，`GET /api/config` 不会返回它。

## 许可证

[MIT](LICENSE)
