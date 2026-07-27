# Codex Loaf Reader

一个本地优先的非官方 Codex 插件。它启动 Flask 服务，在浏览器侧栏中显示 Codex 风格的内容流，可混合播放本地书籍、合成工作报告和外部文本。

> [!IMPORTANT]
> 本项目与 OpenAI 没有隶属或背书关系。Codex 和 OpenAI 是其各自权利人的商标。

## 功能

- 通过 Codex skill 启动、查询或停止本地服务。
- 通过另一个 skill 生成中性的工作报告样本。
- 支持 TXT、Markdown、JSONL、EPUB 和未加密 MOBI。
- 独立记录每本书的章节、位置和百分比进度。
- 支持阅读、混播和工作流三种内容模式。
- 可调整工作内容与书籍内容的比例、输出节奏和书籍块样式。
- 中英文界面跟随浏览器语言，明暗主题跟随系统设置。
- 本地缓存默认最多 20MB、500 项，写入时自动裁剪。
- 提供带本地 token 的 `/api/send-text` 接口。

## 项目结构

```text
.
|-- .codex-plugin/plugin.json       # 插件清单
|-- assets/web/                     # 原生 HTML、CSS、JavaScript 前端
|-- scripts/
|   |-- loaf_reader/                # Flask 应用和领域逻辑
|   |-- start-reader.py             # 服务启动、状态和停止
|   |-- server.py                   # Flask 进程入口
|   |-- collect-context.py          # 工作报告样本写入工具
|   `-- check_public_release.py      # 隐私信息扫描
|-- skills/
|   |-- start-loaf-reader/          # 摸了 / 在摸吗 / 不摸了
|   `-- collect-loaf-context/       # 摸鱼收集 / 收集一下
|-- tests/                          # unittest 回归测试
|-- run.py                          # 手动运行入口
|-- requirements.txt
`-- LICENSE
```

后端模块按职责拆分：

| 模块 | 职责 |
| --- | --- |
| `app.py` | Flask 路由和运行时状态 |
| `config.py`、`storage.py` | 配置归一化和原子化本地存储 |
| `formats.py`、`chapters.py`、`books.py` | 文件解析、章节切分和书库扫描 |
| `playback_stream.py` | 书籍分块、游标推进和混播选择 |
| `fake_stream.py`、`default_stream.py` | 默认工作内容池 |
| `collected_stream.py` | 收集内容池的读取和加权选择 |
| `player.py` | 播放状态数据结构 |
| `security.py` | 本地 token 和文本脱敏 |

前端没有 Node.js 构建步骤，直接由 Flask 提供 `assets/web/` 中的静态文件。

## 要求

- Python 3.11 或更高版本。
- 安装插件时需要支持 plugins/skills 的 Codex 或 ChatGPT 客户端。
- 首次启动若当前 Python 没有 Flask，启动器会在应用数据目录创建独立 venv，并安装 `requirements.txt`。

## 安装为插件

1. 下载或克隆本仓库。
2. 在 Codex 中调用 `$plugin-creator`，要求它把当前文件夹加入个人 marketplace。
3. 刷新插件目录并安装 `Codex Loaf Reader`。
4. 在新任务中发送 `摸了`。

安装后必须保留 `.codex-plugin/`、`skills/`、`scripts/` 和 `assets/` 的相对目录结构。插件格式说明见 OpenAI 的 [Plugin packaging 文档](https://developers.openai.com/plugins/build/plugins)。

## 手动运行

Windows PowerShell：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run.py
```

macOS / Linux：

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python run.py
```

常用命令：

```bash
python run.py          # 启动或复用服务
python run.py status   # 查询状态
python run.py stop     # 停止服务
```

默认地址为 `http://127.0.0.1:8765/`。若端口被占用，启动器会选择后续可用端口。

## 触发词

| 指令 | 行为 |
| --- | --- |
| `摸了` | 启动或复用本地服务 |
| `在摸吗` | 查询服务状态 |
| `不摸了` | 停止服务 |
| `摸鱼收集` / `收集一下` | 生成并保存工作报告样本 |

网页暂停时输入 `不摸了` 也会退出服务。

## 界面控制

| 控件 | 作用 |
| --- | --- |
| 请求批准菜单 | 切换阅读、混播或工作流模式 |
| 模型版本 | 调整工作内容与书籍内容的比例 |
| 推理低/中/高/超高 | 调整思考等待和逐字速度 |
| 速度普通/快速 | 切换书籍块的分割线或高亮样式 |
| 停止/发送按钮 | 暂停或继续内容流 |
| 加号 | 导入文件、目录或切换书籍 |

书籍菜单支持名称搜索、章节切换和每本书独立的阅读进度。

## 书籍格式

- `.txt`
- `.md`
- `.jsonl`，每行形如 `{"title":"章节","text":"内容"}`
- `.epub`
- `.mobi`，仅支持未加密 PalmDOC/MOBI 文本

加密或带 DRM 的 MOBI 不受支持。请只导入你有权使用的内容。

## 本地数据

服务只监听 `127.0.0.1`，不会调用 OpenAI API，也不会上传书籍、进度或缓存。收集 skill 只根据当前任务可见内容生成样本，不读取其他任务、Codex 数据库或浏览器历史。

默认数据目录：

- Windows：`%USERPROFILE%\.codex-loaf-reader`
- macOS / Linux：`~/.codex-loaf-reader`

可用 `CODEX_LOAF_READER_HOME` 覆盖。目录包含配置、随机接口 token、书库索引、阅读进度、导入书籍、收集样本和首次运行创建的 Python 环境。

删除全部本地数据：

1. 运行 `python run.py stop` 或发送 `不摸了`。
2. 删除 `.codex-loaf-reader` 数据目录。
3. 卸载插件并删除仓库副本。

## 外部文本接口

`POST /api/send-text` 接受：

```json
{
  "source": "local-feed",
  "kind": "brief",
  "text": "要加入内容流的文本"
}
```

请求需要 `Authorization: Bearer <localToken>`。token 只保存在本地 `config.json`，`GET /api/config` 不会返回它。不要把 token 写入仓库、日志或截图。

## 开发

```bash
python -m unittest discover -v
python -m compileall -q scripts run.py
python scripts/check_public_release.py
```

发布前再运行：

```bash
python scripts/check_public_release.py --history
git diff --check
```

GitHub Actions 会在 Windows 和 Linux 上运行测试、编译检查和隐私扫描。提交改动时请保持功能聚焦，并为行为变化补充测试。安全问题请不要公开附带真实 token、私人路径或书籍内容。

## 许可证

[MIT](LICENSE)
