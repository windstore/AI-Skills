# AI-Skills

一套可复制到软件项目中的中文 AI 编程规则，附带两个可以单独使用的 Skill。你可以让 AI 按项目约定修复缺陷、审查代码、维护跨会话的变更记录，或核验模型调用是否正确解析、重试和计费。

仓库内容为 Markdown，使用规则本身无需安装依赖、配置 API 密钥或调用付费服务。下文以 Codex 为例，其他能读取项目文件的工具也可以通过相对路径使用这些文档。

## 选哪一部分

| 如果你想…… | 从这里开始 | 预期结果 |
| --- | --- | --- |
| 在日常开发中统一修改范围、权限和验证标准 | [项目规则模板](Common-Skills/AGENTS.md) | Agent 按任务查阅对应工程约束，说明改动和验证结果 |
| 只做一次代码审计 | [修复与审计](Common-Skills/.agent-rules/bugfix-and-code-audit.md) | 按风险排序的发现、位置、证据、影响和修复方向，默认不改代码 |
| 让多次会话接续同一项开发工作 | [project-documentation](project-documentation/SKILL.md) | 可续接的变更记录、已核验的长期文档和可追溯的归档 |
| 接入模型，排查截断、解析失败或重复计费 | [ai-model-integration](Common-Skills/.agent-rules/ai-model-integration/SKILL.md) | 区分接口声明、实际请求、供应商回执和业务验收结果 |

**第一次使用**可以只下载仓库，打开一个能读取这些文件的会话，试试下面的只读任务。无需修改自己的项目。

> 读取 `Common-Skills/.agent-rules/ai-model-integration/SKILL.md`。假设生成服务已返回任务 ID，图片上传时网络中断。请给出恢复方案和最小测试清单，说明哪些信息仍需确认。只做分析，不调用外部服务，不改文件。

好的回答会区分“生成已完成”和“文件尚未保存”，说明如何查回原任务、从安全阶段续跑，以及如何验证只交付一次、只结算一次。

## 接入自己的项目

### 方式一：单独安装 Skill

在目标 Git 项目的 `.agents/skills/` 下放入需要的**完整目录**。保留目录名、`SKILL.md` 和同级的 `references/`。只复制入口文件会丢失详细规范。

| 仓库中的源目录 | 目标项目中的位置 |
| --- | --- |
| [project-documentation/](project-documentation/) | `.agents/skills/project-documentation/` |
| [Common-Skills/.agent-rules/ai-model-integration/](Common-Skills/.agent-rules/ai-model-integration/) | `.agents/skills/ai-model-integration/` |

以下命令适用于 macOS、Linux 或 Git Bash。从本仓库根目录运行，把 `../my-project` 换成已有项目的根目录。示例安装两个 Skill，只需要一个时删掉对应的另一行 `install_skill` 调用。已有同名目录会保留。

```sh
(
  set -eu
  target='../my-project'
  test -d "$target" || { echo "请先设置目标项目路径" >&2; exit 1; }
  install_skill() {
    src="$1"
    dest="$target/.agents/skills/${src##*/}"
    if [ -e "$dest" ] || [ -L "$dest" ]; then
      echo "已存在，跳过 $dest"
      return
    fi
    mkdir -p "$dest/references"
    cp "$src/SKILL.md" "$dest/"
    cp "$src"/references/*.md "$dest/references/"
  }
  install_skill project-documentation
  install_skill Common-Skills/.agent-rules/ai-model-integration
)
```

在目标项目中启动 Codex，输入 `$` 查找 Skill，也可以在任务中直接写 `$project-documentation` 或 `$ai-model-integration`。只想自己跨项目使用时，可将所需目录放到 `~/.agents/skills/`，尽量避免在多个位置重复安装同名 Skill。详见 [Codex 的 Skill 发现规则](https://developers.openai.com/codex/skills/)。

### 方式二：接入项目规则

将 [Common-Skills/](Common-Skills/) 中的 `AGENTS.md` 和隐藏目录 `.agent-rules/` 放在目标项目的同一层，通常是仓库根目录。只复制这两项，无需复制整个仓库或任何系统隐藏文件。

```text
my-project/
├── AGENTS.md
├── .agent-rules/
│   ├── bugfix-and-code-audit.md
│   ├── frontend.md、frontend-input.md、frontend-audit.md
│   ├── backend.md、backend-audit.md、redis.md
│   ├── documentation.md
│   └── ai-model-integration/
│       ├── SKILL.md
│       └── references/
└── .agents/skills/                  # 可选，按名称调用的 Skill
    └── project-documentation/
        ├── SKILL.md
        └── references/
```

- **已有项目规则**。先对比现有 `AGENTS.md`、`AGENTS.override.md` 和局部约定，只合并需要的章节。保留原有命令、发布要求和权限边界。同名文件先比较，避免整目录覆盖。
- **新项目**。补充项目用途、技术栈、源码目录、测试命令和文档入口。检查称呼、语言、框架和设计系统要求是否适合团队。移除不适用的专项文件时，同步调整入口及交叉链接。
- **同时使用两种方式**。`.agent-rules/` 由模板中的相对链接引导读取，`.agents/skills/` 用于 Codex 发现 Skill。模板已经能按路径读取模型接入规范。若要按名称调用它，可把该目录移到 `.agents/skills/`，再把目标项目 `AGENTS.md` 中的链接更新为 `.agents/skills/ai-model-integration/SKILL.md`，只维护一份。

修改规则后，在目标项目目录开启新会话，请 Agent 说明当前生效的项目约束和文件来源。规则分层与覆盖方式见 [Codex 的 AGENTS.md 指南](https://developers.openai.com/codex/guides/agents-md/)。

### 方式三：按路径引用

对不支持 Skill 自动发现的工具，可把需要的目录放在工具能读到的位置，在任务中写出入口文件的实际路径，并要求按入口中的相对链接读取相关章节。不要假定工具能读取工作区外的文件。

## 专项规则索引

| 文件 | 什么时候读 | 重点检查 |
| --- | --- | --- |
| [修复与审计](Common-Skills/.agent-rules/bugfix-and-code-audit.md) | 定位缺陷或审查代码 | 根因、等价入口、影响范围、回归证据、P0–P3 分级 |
| [前端](Common-Skills/.agent-rules/frontend.md) | 页面、组件、客户端状态、缓存或多语言发生变化 | 刷新保留旧内容、账号隔离、异步终态、设计规范 |
| [输入交互](Common-Skills/.agent-rules/frontend-input.md) | 焦点、软键盘、表单、聊天输入 | 输入法组合文字、关联控件、键盘与无障碍；Flutter 实现仅用于 Flutter |
| [前端审计](Common-Skills/.agent-rules/frontend-audit.md) | 检查客户端风险 | 过期响应、重复提交、缓存串号、布局和敏感信息 |
| [后端](Common-Skills/.agent-rules/backend.md) | 修改 API、鉴权、数据库、支付、任务或存储 | 资源授权、幂等、事务、兼容迁移、故障恢复 |
| [后端审计](Common-Skills/.agent-rules/backend-audit.md) | 检查服务端风险 | 重复副作用、权限边界、补偿、生产配置与可观测性 |
| [Redis](Common-Skills/.agent-rules/redis.md) | 实际使用 Redis 做缓存、锁、限流或队列 | 键的隔离范围、TTL、失效、故障行为与持久化依据 |
| [文档质量](Common-Skills/.agent-rules/documentation.md) | 更新规格、接口、数据或运维文档 | 权威来源、当前事实、契约一致性、历史记录边界 |

## 示例一：修复与审计

**只审计**。适合先确认问题是否存在。

> 审计订单列表切换账号后的数据隔离。检查缓存分区和旧请求回写，只报告有证据的发现。列出文件位置、触发条件、影响和最小修复方向。未验证的风险单列，不修改文件。

**授权修复**。适合问题目标已明确的任务。

> 修复账号切换后偶尔闪现上一账号订单的问题。保留同一账号刷新失败时已有的内容。请验证旧请求晚到、缓存命中和刷新失败三个场景，说明实际运行的测试和剩余风险。

如果项目使用的是客户端内存缓存，只需检查客户端状态和缓存隔离。只有链路实际涉及 Redis，才需要再读 Redis 专项规则。

## 示例二：维护项目文档

`project-documentation` 将已核验的当前行为、正在推进的工作和历史决策分开。已有项目沿用已确认的结构。新项目可按需采用下面的布局。

| 默认路径 | 内容 |
| --- | --- |
| `docs/README.md` | 文档入口、适用基线和各主题的权威来源 |
| `docs/reference/` | 已实现的功能、架构、接口、数据、开发和运维说明 |
| `docs/changes/YYYY-MM-DD-topic/` | 活动变更的目标、验收、进展、证据和下一步 |
| `docs/archive/changes/YYYY/` | 按关闭年份归档的变更，保留原变更标识 |
| `docs/decisions/NNNN-topic.md` | 重要架构决策、取舍和长期影响 |

**第一轮，写计划**

> $project-documentation 为订单取消功能编写需求与分阶段实施计划。复用已有文档目录，列出权限、重复请求、退款失败和验收条件。本轮只写计划，不修改业务代码。

**下一轮，续接任务**

> $project-documentation 继续订单取消变更。核对当前分支、已有实现和验收记录，完成已授权的服务端部分。客户端尚未完成时保持记录开放，并写明下一步。

新建计划从 `draft` 开始，实施中为 `active`，受阻时记录 `blocked` 和恢复条件。只有范围实现、必要验证通过且文档已同步后才能标记 `completed`。取消或被替代时分别标记 `cancelled`、`superseded`。发布状态单独记录。简单修正通常无需创建变更目录。

详细参考包括 [目录与命名](project-documentation/references/structure.md)、[生命周期](project-documentation/references/lifecycle.md)、[续接与交付](project-documentation/references/delivery.md) 和 [可复用模板](project-documentation/references/templates.md)。

## 示例三：核验模型接入

> $ai-model-integration 检查图片生成适配器。使用本地脱敏样本验证同一候选内既有过程图又有成品、只有过程图、生成成功但本地保存失败三种情况。不要发出真实请求。给出判定依据、测试结果和仍需实测的项目。

以下是验收时可以使用的判断标准，具体以项目契约和供应商接口为准。

| 场景 | 验收关注点 |
| --- | --- |
| 同一候选包含过程图和成品 | 只交付符合协议的最终产物，校验数量、类型和可读性 |
| 只有过程图或候选被拦截 | 无成品时不报告成功，区分拦截、空结果和解析失败 |
| 供应商生成成功但保存失败 | 通过请求或任务标识恢复原结果，避免重新生成和重复结算 |
| 回执没有给出缓存用量或费用 | 标记为未提供，避免将缺失数据计为零 |

核对请求拼装、缓存、输出预算、流式响应和结构化输出时查 [模型能力验收](Common-Skills/.agent-rules/ai-model-integration/references/capabilities.md)。比较成本、质量或评估重试风险时查 [评测与故障恢复](Common-Skills/.agent-rules/ai-model-integration/references/evaluation.md)。

## 使用边界与常见问题

**任务会自动执行付费调用或发布吗？**

这些文档提供工作约定。实际访问能力由所用工具、账号和运行环境决定。真实付费测试应提前明确供应商、预算和允许发送的数据。删除、对外发送、发布和不可逆操作需要相应授权。建议先用脱敏样本验证。

**为什么只复制了仓库，工具却找不到 Skill？**

检查目标项目的位置、隐藏目录、目录名和 `SKILL.md` 的大小写。确认 `references/` 在同一目录。若按路径可读但按名称找不到，核对 `.agents/skills/` 的位置和当前工作目录，再开启新会话。

**如何确认规则确实生效？**

用一次只读任务，请 Agent 说出所用入口和判断依据。例如询问“修改一处客户端本地缓存的提示文案，需要查哪些文件、做哪些验证？”检查它能否识别本地缓存与 Redis 的区别，并遵循项目实际规定的验证要求。

**如何更新或撤回？**

建议将首次接入单独提交。升级时对比入口和参考文档，保留自己的项目约定。撤回时仅移除或还原本次引入的规则和引用，保留已经产生的项目文档与历史记录。

## 许可证

本项目采用 [MIT License](LICENSE)。你可以使用、修改、分发和商用这些规则与 Skill。复制或分发全部或实质性部分时，请保留版权声明和许可声明。仅分享单个 Skill 时，建议将根目录的 `LICENSE` 一并附上。
