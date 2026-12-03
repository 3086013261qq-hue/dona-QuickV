# v0.1.1-beta.1 安装、升级与回退

手机版上游仍是 Quick V 0.6.5，美化/等待策略版本独立编号。2026-11-27 已完成 beta.2 安卓全新在线安装与核心功能验收，见 testing.md 文首。本版是小范围流式等待实验，安卓新策略待验收；不重建运行环境，不合并 main。

## 手机操作

SillyDroid → 设置 → 内置终端，安卓 ARM64、Node.js 18+。从本版 README 或同包 commands.json 复制整条固定命令。每条命令在私有临时目录下载入口，核验写死的 SHA-256 后才执行；入口继续验证维护清单与完整二改 CJS。不要把 ZIP 作为酒馆数据导入包。

| 操作 | commands.json 键 | 前置步骤与结果 |
|---|---|---|
| 原版 0.6.5 / beta.2 升至本版 | install | 面板停止服务，核验静态指纹与已有环境，仅替换本次文件，然后重启酒馆 |
| 同版本更新 | install | 指纹已匹配时跳过，不下载完整 CJS 或运行环境 |
| 查看版本状态 | status | 返回原版、beta.2、本版或未知修改，不更改文件 |
| 本版回退 beta.2 | rollback | 先停服务，事务恢复 beta.2 精确静态源码，重启；保持配置和用户数据 |
| 本版或 beta.2 恢复原版 | restore | 先停服务，只还原原版静态文件并移除新增 dona 状态模块，重启 |
| 首次安装 | install | 沿用原版完整流程、原正式资源和所有安全检查；已有 beta.2 升级不进入此路径 |

各版本使用同一受管安装位置和原运行锁。本次没有新增第二后端或隔离目录。beta.2 原始 Release、安装包与 commands.json 保持不变。旧入口不认识新策略指纹，所以先用本版 rollback 恢复，再使用 beta.2 旧命令。

流式中途等待字段保存于原配置机制，回退时不删除/改写用户配置。beta.2 忽略新增字段；再次升级可继续使用保存值。各版本原有有效范围约束继续生效。

## 保留与失败处理

保留聊天、Google Key、Cookie、代理凭据、运行环境、Python site 和原配置。只对维护清单中逐项匹配的静态文件操作。未知修改、运行进程、环境摘要失败、坏路径或坏清单均停止，不回退安全校验。可捕获替换错误恢复操作前状态；断电/强杀中断仍待真机验证，混合指纹会拒绝继续覆盖。

## 酒馆助手

beta.2 现有脚本无需升级。本版提供固定标签导入 JSON，手机下载后在酒馆助手全局脚本库导入并手动启用。播报源码不变，不额外生成、不增加网络轮询。关闭并删除脚本可单独卸载，pagehide 清理自身；必要时刷新。不会删除原版提示或操作。

## 开发验证

```powershell
python tools/prepare_beta.py
python -m unittest discover -s tests -v
node --test tests/security.test.cjs tests/installer.test.cjs
python tests/browser_qa.py
python tests/cloud_qa.py
python tests/stream_browser_qa.py
python tools/audit_release.py
python tools/publish_release.py --preview
```

原始安装器只静态读取，不执行。`.local/release` 保留 beta.2 构建；`.local/release-011` 为新覆盖包；完整交付 `.local/beta-011`。这些目录不提交 Git。授权和第三方声明沿用原记录，本次没有运行环境归档、导出或镜像工作。
