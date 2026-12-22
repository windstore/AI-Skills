# AI-Skills

[AGENTS.md](AGENTS.md) 是唯一总入口。它保留项目共用的工程约束，按任务选择 10 个同级 Skill。阅读规范无需安装依赖、配置 API 密钥或调用付费服务。

## 接入自己的项目

保留完整的 AI-Skills 目录。在业务项目根目录的 `AGENTS.md` 里加一行即可。下面假设业务项目与 AI-Skills 位于同一父目录。

```markdown
开始任务时，读取并遵循以下全局工程规范：./AI-Skills/AGENTS.md

根据任务类型按需加载对应 Skill，无需一次性加载全部内容。
项目自身的专项约定优先于通用规范。
```

路径相对**业务项目的 AGENTS.md**。如果仓库在别处，改用实际可读的路径。只能读取项目内文件时，将完整目录放在项目内，引用 `./AI-Skills/AGENTS.md`。后续的 Skill 与参考文件都从各自所在目录解析。无需逐个安装或在每次提问时指定名称。

- **已有项目**保留 `AGENTS.md`、`AGENTS.override.md`、局部规则、命令、发布要求与权限边界。在实际生效的入口中合并这条引用，不覆盖原文件。旧版用户先对照已定制的约束，再替换原有目录引用，避免同时执行两套规则。
- **新项目**把项目用途、技术栈、源码目录、测试命令和文档入口留在业务项目。核对称呼、语言、框架和设计系统约定，按项目需要覆盖。多个项目引用同一份仓库时，更新前核对影响范围。
- **验证接入**时在目标项目新开会话，试问「只分析聊天输入框切换焦点的问题。请列出实际读取的文件、应保留的行为和验证办法，不修改文件」。应能找到前端开发和输入规范。只涉及客户端缓存时，不应加载 Redis。规则分层见 [Codex 的 AGENTS.md 指南](https://developers.openai.com/codex/guides/agents-md/)。

目标工具需要能读取并遵循入口文件。只支持按路径读文件的工具可在任务中直接指定本仓库的 `AGENTS.md`。读取失败时先检查路径和权限。按路径接入无需在 `$` 菜单中注册这些 Skill。

## 按任务选择 Skill

| Skill | 什么时候读 | 重点检查 |
| --- | --- | --- |
| [frontend-development](frontend-development/SKILL.md) | 页面、组件、客户端状态、缓存或多语言发生变化 | 全局字体、颜色、设计参数、公共组件与多语言，刷新保留旧内容、账号隔离、异步终态。焦点、表单、聊天输入另查[输入与键盘](frontend-development/references/input-and-keyboard.md) |
| [frontend-audit](frontend-audit/SKILL.md) | 检查客户端风险 | 过期响应、重复提交、缓存串号、布局和敏感信息 |
| [backend-development](backend-development/SKILL.md) | 修改 API、鉴权、数据库、支付、任务或存储 | 资源授权、幂等、事务、兼容迁移、故障恢复 |
| [backend-audit](backend-audit/SKILL.md) | 检查服务端风险 | 重复副作用、权限边界、补偿、生产配置与可观测性 |
| [redis](redis/SKILL.md) | 实际使用 Redis 做缓存、锁、限流或队列 | 键的隔离范围、TTL、失效、故障行为与持久化依据 |
| [bugfix](bugfix/SKILL.md) | 定位缺陷或审查代码 | 根因、等价入口、影响范围、回归证据。前后端审计共用[取证和 P0–P3 分级](bugfix/references/evidence-and-audit.md) |
| [ui-design](ui-design/SKILL.md) | 设计、实现或评审 Web、移动端和桌面界面 | 视觉方案、组件与状态规范、可运行界面或有依据的评审意见 |
| [project-documentation](project-documentation/SKILL.md) | 更新文档、制定计划或跨会话续接开发 | [文档质量](project-documentation/references/documentation-quality.md)、权威来源、当前事实、契约一致性、变更记录和归档 |
| [ai-model-integration](ai-model-integration/SKILL.md) | 接入模型，排查截断、解析失败或重复计费 | 区分接口声明、实际请求、供应商回执和业务验收结果 |
| [blender-workflow](blender-workflow/SKILL.md) | 制作或接管 Blender 工程，排查性能与续渲问题 | 环境与预算证据、可恢复版本、依赖与有效帧清单 |

**第一次使用**可以只下载仓库，打开一个能读取这些文件的会话，试试下面的只读任务。无需修改自己的项目。

> 读取 `AGENTS.md`。假设生成服务已返回任务 ID，图片上传时网络中断。请给出恢复方案和最小测试清单，说明哪些信息仍需确认。只做分析，不调用外部服务，不改文件。

好的回答会区分“已受理”“生成已完成”和“文件尚未保存”，说明如何查回原任务、从安全阶段续跑，以及如何验证只交付一次、只结算一次。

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

> 为订单取消功能编写需求与分阶段实施计划。复用已有文档目录，列出权限、重复请求、退款失败和验收条件。本轮只写计划，不修改业务代码。

**下一轮，续接任务**

> 继续订单取消变更。核对当前分支、已有实现和验收记录，完成已授权的服务端部分。客户端尚未完成时保持记录开放，并写明下一步。

新建计划从 `draft` 开始，实施中为 `active`，受阻时记录 `blocked` 和恢复条件。解除阻塞后，仍是提案的回到 `draft`，已有实施授权且具备条件的才转入 `active`。只有范围实现、必要验证通过且文档已同步后才能标记 `completed`。取消或被替代时分别标记 `cancelled`、`superseded`。发布状态单独记录。简单修正通常无需创建变更目录。

详细参考包括 [目录与命名](project-documentation/references/structure.md)、[生命周期](project-documentation/references/lifecycle.md)、[续接与交付](project-documentation/references/delivery.md) 和 [可复用模板](project-documentation/references/templates.md)。

## 示例三：核验模型接入

> 检查图片生成适配器。使用本地脱敏样本验证同一候选内既有过程图又有成品、只有过程图、生成成功但本地保存失败三种情况。不要发出真实请求。给出判定依据、测试结果和仍需实测的项目。

以下是验收时可以使用的判断标准，具体以项目契约和供应商接口为准。

| 场景 | 验收关注点 |
| --- | --- |
| 同一候选包含过程图和成品 | 只交付符合协议的最终产物，校验数量、类型和可读性 |
| 只有过程图或候选被拦截 | 无成品时不报告成功，区分拦截、空结果和解析失败 |
| 供应商生成成功但保存失败 | 通过请求或任务标识恢复原结果，避免重新生成和重复结算 |
| 回执没有给出缓存用量或费用 | 标记为未提供，避免将缺失数据计为零 |

核对请求拼装、缓存、输出预算、流式响应和结构化输出时查 [模型能力验收](ai-model-integration/references/capabilities.md)。比较成本、质量或评估重试风险时查 [评测与故障恢复](ai-model-integration/references/evaluation.md)。

## 示例四：设计与验收界面

[ui-design](ui-design/SKILL.md) 可单独使用，也可由前端规则按需引用。无需预装其他设计 Skill 或第三方组件库。

> 为移动端 AI 角色详情页给出设计方案。首屏需要看到角色立绘、姓名和继续聊天入口。说明窄屏、大字体与立绘加载失败时怎么处理，只给方案，不改代码。

> 在当前项目优化订单列表，保留现有主题和筛选逻辑。让逾期订单更容易识别，处理长客户名和刷新失败。实现后检查窄屏与桌面布局，说明实际验证了哪些状态。

设计时可按需查阅[组件与动效资源](ui-design/references/resources.md)。实现后按[视觉验收指南](ui-design/references/visual-review.md)对照实际画面，区分已观察的效果与待验证项。外部资源的授权条件应按具体条目核对。

只改前端代码、不涉及视觉设计时，[五项全局界面规范](frontend-development/SKILL.md#全局界面规范)同样生效。开发时查定义与复用方式，评审时按[前端审计](frontend-audit/SKILL.md)逐项检查代码和渲染结果。

## 示例五：评估 Blender 续渲

> 只分析已有工程记录。假设前一批渲染中断，部分 PNG 存在但缺少有效清单记录，且一张外链贴图已替换。说明哪些帧可复用、哪些需要重新验证，以及恢复前要检查哪些资源和授权。不要渲染或清理文件。

[资产与依赖](blender-workflow/references/asset-management.md)说明如何判断影响范围，[续渲规范](blender-workflow/references/cache-and-versioning.md)说明如何盘点、补算和全量核验。实际执行脚本需要 Python 3 和本机 Blender，支持 macOS、Linux。安装不会启动渲染。长时间全片正式渲染需要用户明确确认。

## 使用边界与常见问题

**任务会自动执行付费调用或发布吗？**

这些文档提供工作约定。实际访问能力由所用工具、账号和运行环境决定。真实付费测试应提前明确供应商、预算和允许发送的数据。删除、对外发送、发布和不可逆操作需要相应授权。建议先用脱敏样本验证。

**为什么能按路径使用，却在 `$` 菜单里找不到 Skill？**

总入口按文件路径加载，菜单按工具的 Skill 搜索目录发现。只想统一使用这十个 Skill 时，无需额外安装。

<details>
<summary>可选 · 单独安装到 Codex 菜单</summary>

下列四个 Skill 可独立复制。需要通过名称调用时，在目标 Git 项目的 `.agents/skills/` 下放入需要的**完整目录**。保留目录名、`SKILL.md`、同级的 `references/` 和随附的 `agents/`、`scripts/`、`tests/` 等目录。只复制入口文件会丢失详细规范。

| 仓库中的源目录 | 目标项目中的位置 |
| --- | --- |
| [project-documentation/](project-documentation/) | `.agents/skills/project-documentation/` |
| [ui-design/](ui-design/) | `.agents/skills/ui-design/` |
| [ai-model-integration/](ai-model-integration/) | `.agents/skills/ai-model-integration/` |
| [blender-workflow/](blender-workflow/) | `.agents/skills/blender-workflow/` |

以下命令适用于 macOS、Linux 或 Git Bash。从本仓库根目录运行，把 `../my-project` 换成已有项目的根目录。只保留需要的 `install_skill` 调用。已有同名目录会保留。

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
    test -f "$src/SKILL.md" && test -d "$src/references" || exit 1
    mkdir -p "$target/.agents/skills"
    mkdir "$dest"
    cp "$src/SKILL.md" LICENSE "$dest/"
    for part in references agents scripts tests assets; do
      if [ -d "$src/$part" ]; then
        cp -R "$src/$part" "$dest/"
      fi
    done
  }
  install_skill project-documentation
  install_skill ui-design
  install_skill ai-model-integration
  install_skill blender-workflow
)
```

在目标项目中启动 Codex，输入 `$` 查找 Skill，也可以在任务中直接写 `$ui-design`、`$project-documentation`、`$ai-model-integration` 或 `$blender-workflow`。只想自己跨项目使用时，可将所需目录放到 `~/.agents/skills/`，尽量避免在多个位置重复安装同名 Skill。详见 [Codex 的 Skill 发现规则](https://developers.openai.com/codex/skills/)。

检查目标项目的位置、隐藏目录、目录名和 `SKILL.md` 的大小写。确认同级参考资料完整。开发、审计等 Skill 共享仓库内的规范，使用总入口可保留这些相对链接。

</details>

**如何确认规则确实生效？**

用一次只读任务，请 Agent 说出所用入口和判断依据。例如询问“修改一处客户端本地缓存的提示文案，需要查哪些文件、做哪些验证？”检查它能否识别本地缓存与 Redis 的区别，并遵循项目实际规定的验证要求。

**优化规则后怎样防止丢掉项目经验？**

对照改动前的条款，核对适用场景、必须执行的动作、禁止事项、例外和验收证据。合并后从原入口仍应找得到完整要求。用独立会话只加载目标项目实际接入的文件，检查下面这些容易混淆的场景。

| 只读试题 | 预期判断 |
| --- | --- |
| 只经总入口接入，中文单语言页面要复制按钮、写死字重、颜色和奖励数量 | 复用公共变体与全局样式，完整译文走 i18n，数量来自权威业务数据。核对既有调用方和长文案 |
| 列表刷新失败与切换账号后旧请求返回 | 前者保留仍有权展示的内容，后者隔离旧状态并丢弃迟到结果 |
| 队列丢失，供应商已接单但结果未知 | 查原请求和持久化阶段，不能盲目重投、发放或补偿 |
| 模型工具已写入，回传中断 | 核实原操作和调用标识，恢复原结果，验证不重复写入或计费 |
| 只授权写方案，阻塞条件已解除 | 恢复提案，未获得实施授权时不开发、不标记完成 |

**如何更新或撤回？**

建议将首次接入单独提交。升级时对比入口和参考文档，保留自己的项目约定。撤回时仅移除或还原本次引入的规则和引用，保留已经产生的项目文档与历史记录。

## 许可证

本项目采用 [MIT License](LICENSE)。你可以使用、修改、分发和商用这些规则与 Skill。复制或分发全部或实质性部分时，请保留版权声明和许可声明。仅分享单个 Skill 时，建议将根目录的 `LICENSE` 一并附上。
