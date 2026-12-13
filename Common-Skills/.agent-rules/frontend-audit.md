# Frontend Audit Rules

## Scope

本文件适用于客户端页面、组件、路由、状态管理、API client、缓存、i18n、媒体加载、mock 和测试代码审计。

按 [公共审计规则](bugfix-and-code-audit.md#审计与输出) 取证、分级和报告。专项审计只查相关项，全量审计覆盖所有适用项。核对目标平台和数据来源。重复提交、旧响应覆盖终态或用缓存做高风险决策时，重点检查 P1 及以上影响。

## Audit Checklist

### Contracts and User-Facing Copy

- 固定用户文案是否全部走 i18n，动态业务内容是否与固定文案分开。
- 业务判断是否只依赖稳定 code/status/enum/结构化字段。
- 错误码是否映射到正确展示级别和恢复动作，是否泄露服务端自然语言或 provider 内部细节。
- 输入长度、Unicode、枚举和格式限制是否与 API/数据库契约一致。

### Async State and Navigation

- 每个异步操作是否覆盖 pending、success、failure 和异常恢复；可取消、可重试操作是否遵循业务契约。
- pending 是否阻止重复提交、重复购买、重复领取或重复创建；失败后按钮是否恢复。
- 路由、用户或资源 scope 变化后，旧请求是否会污染新状态。
- 多来源返回目标是否限制为应用内部合法路径，认证恢复是否保留原业务上下文。

### Loading, Cache, and Pagination

- 读取型页面是否区分首次无数据 loading、empty、无缓存 failure、有数据刷新中和刷新失败。
- 后台刷新或分页失败是否保留已有内容、滚动位置和输入状态。
- cache key 是否包含所有结果维度，并按真实用户和资源 scope 隔离。
- 高风险业务是否错误地相信本地缓存、文件存在或旧权限状态。
- 账号切换是否先切换可见分区、废弃旧请求，避免上一用户内容闪现或旧响应回写。

### Optimistic Data and Polling

- optimistic 对象是否有稳定客户端 ID，是否与服务端 ID、业务请求 ID或任务 ID正确对账。
- 合并逻辑是否折叠所有匹配 identity，是否可能留下重复 placeholder。
- 终态是否优先于 pending/旧响应，对账删除是否同时写入持久层。
- 页面是否私自创建轮询定时器；统一 coordinator 是否批量请求、退避、后台暂停并在终态停止。
- 网络重试是否只刷新状态，还是错误地创建第二个业务任务。

### Media, Performance, and Layout

- 大列表是否虚拟化，分页是否有边界，组件是否一次性构建大量 item。
- 媒体是否有稳定尺寸、placeholder、渐进加载、失败状态和合适的解码尺寸。
- 文件缓存是否用稳定资源 identity + 内容版本/checksum + variant，而不是临时 URL；缓存命中是否绕过授权、删除或可见性检查。
- 对照前端规则的字体与布局约束，检查全局字体、fallback、语义 token、例外命名及组件内硬编码。
- 检查目标断点、动态字体、多语言长文案、键盘和 Safe Area。是否优先换行或重排，单行缩放是否有下限，关键信息是否完整，省略内容能否访问全文。

### Security, Privacy, and Runtime Data

- token、支付凭证、原始用户内容、私有 URL、缓存路径或敏感个人信息是否进入日志、埋点或普通本地存储。
- 私有缓存是否跨用户或跨资源 scope 复用；登出和账号切换后是否仍可见。
- 对照主规则检查客户端业务配置，关注静态对象、命名常量、服务端权威数据的本地副本和自行推导的 provider 状态。
- mock、fixture、demo、snapshot 和测试 header 是否被生产入口默认导入。
- API 失败是否用硬编码数据伪装成功。

### Tests and Cleanliness

- 高风险和竞态改动是否有对应测试，包括重复点击、重复 identity、stale response、权限失败和刷新失败。
- 是否存在已废弃分支、未使用参数、旧接口兼容、临时代码或永远不会触发的 fallback。
- 复用逻辑是否真正有多个消费者或高风险一致性要求，避免为单一用例过度抽象。
