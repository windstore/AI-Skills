# Backend Audit Rules

## Scope

本文件适用于 API、鉴权授权、数据库、支付/权益、异步任务、外部 provider、对象存储、Redis、日志、环境配置、mock、seed 和测试 fixture 的代码审计。

按 [公共审计规则](bugfix-and-code-audit.md#审计与输出) 取证、分级和报告。专项审计只查相关项，全量审计覆盖所有适用项。涉及 Redis 时查 [对应机制](redis.md)。关键日志缺失或任务无法恢复时，重点检查 P1 及以上影响。

## Audit Checklist

### API, Auth, and Validation

- 失败是否使用稳定错误码和结构化 details，是否把自然语言或 provider 原始字段暴露给客户端。
- 分页是否有边界、稳定排序和完整 cursor 语义。
- 鉴权与资源级授权是否分开；私有读取、写入、删除和签名 URL 签发是否校验归属。
- 外部输入是否验证类型、长度、枚举、数量、格式、归属和权限；SQL、命令、路径、URL、模板和 JSON 是否安全构造。
- 客户端传入的价格、余额、权益、身份、权限和业务状态是否被错误信任。

### Idempotency, Transactions, and Ledgers

- 高风险写操作是否定义幂等作用域、request hash、处理中和 replay 行为。
- 是否有数据库唯一约束、原子条件更新或锁兜底，而不是仅靠先查后写、Redis 或前端按钮。
- 并发唯一冲突后是否回滚本地事务并重读既有结果；可能已发生的外部副作用是否根据 attempt 或 provider ID 对账，避免重复执行。
- 资金、额度、权益、奖励和补偿是否在正确事务边界内，是否使用追加式流水和非负约束。
- webhook 是否同时做事件级与业务交易级去重，是否验签并二次查询权威状态。
- 是否混淆“渠道已付款”和“权益已到账”，到账失败是否保留补偿状态和告警。

### Async Jobs and Recovery

- 数据库是否保存权威任务状态，队列是否只承担触发/重试；payload 是否只携带稳定 ID 和非敏感字段。
- 是否处理数据库提交与首次入队之间的空隙；execution ID、attempt ID 和 queue job ID是否语义清楚。
- recovery 是否区分从未入队、仍在队列、队列终态不一致和执行超时。
- 对可能已调用不可逆 provider 的任务，是否存在盲目重投、重领或重复生成风险。
- provider request ID已创建后，轮询错误是否错误地创建第二个 provider task。
- provider 成功后的下载、处理、上传或审核失败是否只从安全阶段续跑，而不是再次调用 provider。
- 预占型业务的失败、阻断、超时、取消和队列异常是否幂等释放预占、退款或进入人工处理。

### Data, Cache, and Time

- 大表查询是否有分页、过滤和索引；是否存在 N+1、无边界 JOIN、`SELECT *` 或请求路径全表扫描。
- schema 变更是否通过 migration；上线后变更是否包含兼容、回滚和修复策略。
- 金额、余额和额度是否使用整数最小单位或精确 decimal，是否误用 float。
- Redis/客户端缓存是否错误成为权限、余额、权益、任务或删除状态的权威来源。
- 账号级业务时区是否被设备上报自动覆盖；周期、调度和幂等是否使用明确时区与时间锚点。
- 模板/配置默认值与实例运行时值是否混淆，后续模板更新是否意外回写既有实例。

### AI, Provider, and Storage

- 业务模块是否绕过统一 adapter/gateway，直接依赖 provider SDK 字段或原始状态。
- 固定指令与不可信运行时数据是否隔离，模型输出是否做 schema、白名单、长度、引用和权限校验。
- 自动重试/fallback 是否可能绕过安全阻断、重复扣费、切换语义或产生不可控成本。
- provider 日志是否保留 request ID、错误分类和 usage，同时避免完整 prompt、用户原文、私有 URL 和敏感 payload。
- 公共/私有对象存储是否由服务端决定；客户端是否能控制 bucket、可见性、对象 key 或签名 TTL。
- 上传是否只信任声明值，是否从真实对象做大小、MIME、解码和内容校验；大对象读取是否有边界。
- 删除是否先撤销访问和新 URL 签发，再做幂等物理清理。

### Configuration, Mock, Seed, and Observability

- 依据主规则检查业务配置的唯一来源和缺失处理，尤其是 provider、模型、超时、seed 和错误回退。历史价格、权益与规则能否按版本或快照复算。
- production 是否可能注册 mock 路由、测试 header、测试购买或读取测试 fixture；非法配置是否 fail closed。
- seed 是否幂等并区分基础数据与测试数据；破坏性命令是否会误伤非测试环境。
- 结构化日志是否包含稳定关联 ID、阶段、错误码和脱敏摘要；审计日志是否既可追溯又不保存敏感原文。
- health 是否轻量、只读、有超时且不改变业务状态；是否错误触发 retry、退款、删除或修复。

### Tests and Cleanliness

- 高风险改动是否覆盖成功、失败、重复、并发、无权限、部分成功、外部超时、补偿和恢复。
- 是否存在废弃 provider、旧状态、无必要兼容、临时脚本、未使用 DTO/service 或永不触发的 fallback。
- 抽象是否源于真实重复或一致性风险，还是只为了形式完整。
