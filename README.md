# Codex Loaf Reader Skill

一个伪装成 Codex 对话界面的本地摸鱼阅读插件。

它会在浏览器侧栏中播放本地小说，并穿插看起来正在工作的合成内容。书籍、进度和内容缓存都留在本机，播放过程不调用模型，也不消耗 token。

> [!IMPORTANT]
> 本项目是非官方社区工具，与 OpenAI 没有隶属或背书关系。Codex 和 OpenAI 是其各自权利人的商标。

## 快速开始

需要 Python 3.11 或更高版本。使用 ChatGPT 桌面版里的 Codex 可以直接在内置浏览器中阅读。单独使用 CLI 时，请在浏览器中打开启动器返回的本机地址。

### 安装插件

在支持 `codex plugin` 的终端执行以下命令。使用 fork 时，把第一行的仓库名替换为自己的。

```sh
codex plugin marketplace add pophirasawa/codex-loaf-reader
codex plugin add codex-loaf-reader@loaf-reader
```

也可以在干净的仓库根目录运行 `codex plugin marketplace add .`，然后执行第二行。插件从仓库根目录打包，请勿在该目录存放书籍、密钥或虚拟环境。

新建对话，在桌面端用 `@` 选择 **Start Loaf Reader**，或在 CLI 输入 `$codex-loaf-reader:start-loaf-reader 摸了`。也可直接尝试下方暗号。Codex CLI 0.176.0 起[默认省略技能描述](https://learn.chatgpt.com/docs/build-skills)，只输入暗号时可能无法自动选中技能。遇到这种情况，直接选择对应技能即可，无需修改全局设置。

首次启动时，如果当前 Python 没有 Flask，启动器会在应用数据目录创建独立虚拟环境并自动安装依赖。客户端可能要求确认联网下载依赖、写入数据目录或监听本机端口。播放本地书籍无需联网。

## 暗号

| 指令 | 行为 |
| --- | --- |
| `摸了` | 启动或复用本地服务 |
| `在摸吗` | 查询服务状态 |
| `不摸了` | 停止服务 |
| `摸鱼收集` / `收集一下` | 生成并保存新的工作内容样本 |

收集功能可手动选择 **Collect Loaf Context** 或输入 `$codex-loaf-reader:collect-loaf-context 摸鱼收集`。生成样本会使用模型。

网页暂停时输入 `不摸了` 也会退出服务。

## 怎么摸

点击输入框左侧的加号导入书籍或选择当前书籍，然后发送任意内容开始播放。

| Codex 风格控件 | 实际作用 |
| --- | --- |
| 请求批准菜单 | 切换纯小说、小说混播或纯工作内容 |
| 模型版本 | 调整工作内容与小说内容的混播比例 |
| 推理低/中/高/超高 | 调整等待时间和逐字输出速度 |
| 速度普通/快速 | 切换小说段落的分割线或高亮样式 |
| 停止/发送按钮 | 暂停或继续播放 |

书籍菜单支持名称搜索、章节切换和每本书独立的阅读进度。页面语言跟随浏览器，明暗主题跟随系统设置。

## 功能

- 支持 TXT、Markdown、JSONL、EPUB 和未加密 MOBI。
- 独立记录每本书的章节、位置和百分比进度。
- 工作内容池由安全词库生成，不包含真实对话或私人路径。
- 收集 skill 可根据当前可见任务生成更多中性工作内容。
- 本地缓存默认最多 20MB、500 项，超出时自动裁剪。
- 可通过本地接口接入行情、报告等其他文本源。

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

界面中的模型名称来自数据目录的 `config.json`。停止服务后可修改 `streamPolicy.modelDisplayNames`，再重新启动：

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

服务只监听 `127.0.0.1`，不会上传书籍、进度或缓存，也不会读取其他任务、Codex 数据库或浏览器历史。

默认数据目录：

- Windows：`%USERPROFILE%\.codex-loaf-reader`
- macOS / Linux：`~/.codex-loaf-reader`

可通过 `CODEX_LOAF_READER_HOME` 覆盖。停止服务并删除该目录即可清除全部本地数据。

## 外部文本接口

`POST /api/send-text` 可以向播放队列加入其他本地内容：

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
