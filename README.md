# dona-QuickV

**beta.2 已于 2026-11-27 完成安卓全新安装与核心功能验收。** 当前 `v0.1.1-beta.1` 是流式等待策略实验版，待新的安卓实测，不合并 main。旧 README 的开发端资源 403 是发布前记录，不代表手机验收失败。依据见[真机验收记录](docs/testing.md)。

## 项目介绍与署名

基于手机版 Quick V **0.6.5**，保留绒绒设计的明日方舟风管理面板「快速 V 0.6.5 · dona美化」和独立「dona快V · 战术播报」。本次只调整流式等待与对应参数，不修改认证、转发、429 退避、重试次数、续传或其他业务功能。

PC 参考：[bad-woman/vertex2openai](https://github.com/bad-woman/vertex2openai)，MIT `Copyright (c) 2025 gzzhongqi`。手机版保留 `author: Quick V` 与许可证，不推测手机作者身份。公开二改授权由仓库所有者确认并留存。详见[版权与授权](docs/third-party-notices.md)。

## 适用环境与版本选择

安卓 ARM64 的 **SillyDroid → 设置 → 内置终端**，Node.js 18+，先正常启动酒馆。不要用 Windows、Termux 或酒馆 ZIP 数据导入执行安装。

| 版本 | 下载入口 | 验收情况 |
|---|---|---|
| 已验收 beta.2 | [v0.1.0-beta.2](https://github.com/3086013261qq-hue/dona-QuickV/releases/tag/v0.1.0-beta.2) · [原安装/检查/恢复命令](docs/commands-beta.2.json) | 全新安装、面板、连接生成、播报核心流程真机通过 |
| 流式等待实验版 | [v0.1.1-beta.1](https://github.com/3086013261qq-hue/dona-QuickV/releases/tag/v0.1.1-beta.1) | 本次自动化结果见测试文档；新策略真机待验收 |

旧标签、安装包和安装命令保留，不追踪 main/latest。实验版沿用现有安装目录，通过静态指纹识别升级或回退；每次切换先停止快速 V，再重启酒馆。

## 安装与从 beta.2 升级

**已装 beta.2 或原版 0.6.5：**在快速 V 面板停止服务，等待退出，在内置终端执行整条命令：

```sh
(umask 077; dona_tmp=$(/system/bin/toybox mktemp -d) && "$TERMUX_CURL_BIN" --fail --location --proto "=https" --proto-redir "=https" --connect-timeout 15 --max-time 120 --max-filesize 15282 -o "$dona_tmp/install.cjs" https://github.com/3086013261qq-hue/dona-QuickV/releases/download/v0.1.1-beta.1/install-dona.cjs && printf "%s  %s\n" 7212a0968bf2469b860c64b86f4c269ba228bf79674123df50080e42acb16d2f "$dona_tmp/install.cjs" | /system/bin/toybox sha256sum -c - && node "$dona_tmp/install.cjs" install)
```

先校验固定入口 SHA-256，再校验完整安装器和维护清单。识别 beta.2 后只事务替换已知静态文件，**不下载运行环境或 Python 依赖**，保留配置、凭据和聊天；同版跳过，额外本机修改则停止。完成后重启酒馆。

**首次安装：**同一命令沿用原版完整安装流程及全部校验，运行资源仍来自原作者；beta.2 的此路径已由用户真机验收。实验版等待策略另待实测。本次没有重建或重新分发运行环境，没有把外部资源下载作为已有用户升级的前置条件。

等待参数：首段/非流单次默认 **120 秒**，保留原范围；流式有效内容间空闲默认 **300 秒**，可调 **30～600 秒**；真流整轮默认及最大 **900 秒**，包含本轮重试与等待。心跳不延长空闲预算。429 退避、`Retry-After`、最多两次额外重试保持原实现，默认仍额外重试一次。

## 酒馆助手播报

已有 beta.2 播报**无需更新**。新安装可下载[导入 JSON](https://github.com/3086013261qq-hue/dona-QuickV/releases/download/v0.1.1-beta.1/dona-broadcast.tavern-helper.json)，到 **酒馆助手 → 脚本库 → 全局脚本 → 导入**选择文件，再启用「dona快V · 战术播报」。不用复制整份 JavaScript。

固定 CDN：[JSON](https://cdn.jsdelivr.net/gh/3086013261qq-hue/dona-QuickV@v0.1.1-beta.1/frontend/broadcast/imports/v0.1.1-beta.1.json)。它使用固定版本 GitHub + jsDelivr，一次启用下载并校验一次，无更新轮询；播报源码、真实重试与 Token 统计沿用已验收实现。官方导入器使用文件选择，不承诺所有版本可粘贴 URL 导入。

## 更新与状态检查

再次执行 install 命令即可检查并升级到该固定版本，同版不替换。只查看状态：

```sh
(umask 077; dona_tmp=$(/system/bin/toybox mktemp -d) && "$TERMUX_CURL_BIN" --fail --location --proto "=https" --proto-redir "=https" --connect-timeout 15 --max-time 120 --max-filesize 15282 -o "$dona_tmp/install.cjs" https://github.com/3086013261qq-hue/dona-QuickV/releases/download/v0.1.1-beta.1/install-dona.cjs && printf "%s  %s\n" 7212a0968bf2469b860c64b86f4c269ba228bf79674123df50080e42acb16d2f "$dona_tmp/install.cjs" | /system/bin/toybox sha256sum -c - && node "$dona_tmp/install.cjs" status)
```

## 回退与卸载

**恢复已验收 beta.2：**先停止快速 V，执行以下命令，然后重启酒馆。此命令恢复 beta.2 的精确静态指纹，保留配置、凭据、聊天、运行环境和播报。

```sh
(umask 077; dona_tmp=$(/system/bin/toybox mktemp -d) && "$TERMUX_CURL_BIN" --fail --location --proto "=https" --proto-redir "=https" --connect-timeout 15 --max-time 120 --max-filesize 15282 -o "$dona_tmp/install.cjs" https://github.com/3086013261qq-hue/dona-QuickV/releases/download/v0.1.1-beta.1/install-dona.cjs && printf "%s  %s\n" 7212a0968bf2469b860c64b86f4c269ba228bf79674123df50080e42acb16d2f "$dona_tmp/install.cjs" | /system/bin/toybox sha256sum -c - && node "$dona_tmp/install.cjs" rollback)
```

恢复后可继续使用[beta.2 原命令](docs/commands-beta.2.json)，以后也可再次执行实验版 install。不要直接用旧安装命令覆盖仍处于实验版的文件。

**恢复原版 Quick V 0.6.5：**停止服务后执行，重启酒馆：

```sh
(umask 077; dona_tmp=$(/system/bin/toybox mktemp -d) && "$TERMUX_CURL_BIN" --fail --location --proto "=https" --proto-redir "=https" --connect-timeout 15 --max-time 120 --max-filesize 15282 -o "$dona_tmp/install.cjs" https://github.com/3086013261qq-hue/dona-QuickV/releases/download/v0.1.1-beta.1/install-dona.cjs && printf "%s  %s\n" 7212a0968bf2469b860c64b86f4c269ba228bf79674123df50080e42acb16d2f "$dona_tmp/install.cjs" | /system/bin/toybox sha256sum -c - && node "$dona_tmp/install.cjs" restore)
```

此操作只恢复已知静态文件并移除 dona 新增状态模块，不删除整个酒馆目录。播报可在酒馆助手单独关闭/删除，必要时刷新。可捕获的替换失败自动恢复操作前文件；断电和安卓强杀恢复仍待实测。

## 常见问题

- **提示仍在运行：**从快速 V 面板停止并等待退出，不要删除运行锁。
- **文件存在额外修改：**为保护本机改动停止，保留现场检查；不要强行覆盖。
- **SHA-256 不符：**重新下载对应固定版本，不关闭校验。
- **首次打开 Not Found：**安装后重启酒馆并刷新页面；beta.2 真机曾首次出现后正常加载。
- **全新安装资源 HTTP 403：**属于首次安装的作者下载源访问问题，不能用皮肤覆盖解决。开发端历史记录见[资源说明](docs/resources.md)，不代表所有手机网络不可用；已有 beta.2 的本次增量升级不走这条下载路径。
- **断网后未自动接上：**原版续传依赖相同请求身份及事件游标；本次不新增自动重发或生成请求。已输出后的失败不会因本次修改自动重生成。

[测试记录与待验收事项](docs/testing.md) · [安装详情](docs/installation.md) · [更新日志](docs/release-notes.md)。开发：`python tools/prepare_beta.py`、`python tools/audit_release.py`。原始安装器与解包物不进 Git，获授权二改产物通过 Releases 分发。
