# Context Handoff

为 Codex 的长会话记录上下文压缩次数，并在需要时整理任务状态、生成交接包、创建接续会话。

支持 Windows 和 macOS。Skill 和安装说明使用中文，安装程序使用 Python 标准库，Hook 使用 PowerShell 7。

## 如何工作

| 同一会话的压缩次数 | 未完成复杂任务的处理 |
| --- | --- |
| 第 1 次 | 继续工作，记录关键决定与验证结果 |
| 第 2 次 | 重整目标、方案、约束、文件状态、待办和验证结果 |
| 第 3 次及以后 | 生成交接包，按安装时选择的模式创建接续会话 |

安装时选择一种模式：

- **确认后交接（默认）**：生成交接包，得到用户明确确认后再创建接续会话。
- **自动交接**：安装者持续授权自动创建接续会话，在同一项目和本地工作目录继续原任务。

普通问答、已完成任务和交接机制维护不强制触发交接。接续会话不创建 worktree，原会话保持未归档；原任务的 Git、部署等授权边界继续有效。

## 安装

需要 Python 3.9+、PowerShell 7，以及支持本地压缩事件 Hook 和本地 Skill 的 Codex 客户端。

在[本仓库页面](https://github.com/DpWongDp/context-handoff)选择 **Code → Download ZIP**，解压后进入包含 `install.py` 的目录。也可以克隆：

```sh
git clone https://github.com/DpWongDp/context-handoff.git
cd context-handoff
```

Windows：

```powershell
python -X utf8 .\install.py
```

macOS：

```sh
python3 install.py
```

安装器检测 PowerShell、询问交接模式、备份并合并已有 Hook 配置。安装后重新加载 Codex，审核并信任新增 Hook。

PowerShell 安装、自定义目录、旧版本迁移、切换模式及卸载方法见 [中文安装说明](安装说明.md)。

## 让 Codex 帮你安装

把以下请求发给 Codex：

> 请从 https://github.com/DpWongDp/context-handoff 安装 Context Handoff。先阅读 README 和安装说明，再运行完整安装器。我选择“确认后交接”模式。请核实本机依赖和客户端能力，并保留现有 Hook 配置。

需要自动交接时，把最后的模式改为“自动交接”，即表示你授权在满足条件时创建接续会话。

**完整安装包含 Skill 和 Hook 两部分。** 通用 Skill 安装工具仅复制 `payload/SKILL.md` 时，不会自动注册 Hook，也不会产生压缩计数；请按上面的完整安装方式操作。仅装过 Skill 的用户应先按安装说明处理同名目录冲突。

## 交接包内容

1. 最终目标与验收标准。
2. 已确认和已否决的方案及原因。
3. 不可违反的约束。
4. 已修改的文件及当前状态。
5. 未完成事项与下一步。
6. 已知风险和验证结果。
7. 接续会话启动指令，包括项目、工作目录、分支及需要先读取的文件。

## 能力边界与验证

“第 2 次整理、第 3 次交接”是本项目采用的工作策略，并非模型准确率的科学阈值。

自动创建接续会话依赖客户端提供项目查询、会话创建和进度查询工具。缺少这些工具时，Skill 返回可复制的交接包。手动压缩后若没有新的模型回合，Hook 不会自行唤醒会话。

当前已在 Windows 上通过安装、配置合并、重复安装、模式切换、模拟压缩和异常计数检查。macOS 命令的引号构造与解析已检查，尚未完成 Mac 真机和客户端端到端验证。

运行本地测试（需要 PowerShell 7）：

```sh
python3 test_package.py
```

Windows 使用 `python -X utf8 test_package.py`。测试写入临时目录，不创建真实接续会话。

## 反馈与贡献

可通过仓库 Issues 报告问题，通过 Pull Request 提交改动。请附操作系统、Python/PowerShell 版本、Codex 客户端类型、复现步骤和脱敏后的错误信息。

不要上传实际交接包、会话记录、个人配置或配置备份。这些文件可能含项目内容和私人路径。

仓库文件：`install.py` 为安装器，`payload/` 为安装内容，`test_package.py` 为临时目录测试。

## 许可证

采用 [MIT License](LICENSE)，允许使用、修改和再分发，须保留许可证及版权声明。
