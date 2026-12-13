# Frontend Input and Keyboard Rules

## Scope

本文件适用于 Web、移动端和桌面客户端中的输入框、表单、搜索框、焦点、输入法和输入区关联控件。软键盘和滚动收键盘规则只适用于存在屏幕键盘的目标端。

## Source of Truth

- 依据当前项目的组件封装、状态管理、i18n 和测试约定。仅在目标平台有软键盘时检查收键盘行为，Flutter API 仅适用于 Flutter。
- 字段长度、格式和稳定错误码以数据库 schema、API contract 和对应 feature spec 为准。

## Focus and Keyboard Behavior

- 移动端输入框获得焦点后，用户触摸输入区外部必须释放该输入框焦点并收起软键盘。
- 页面、列表、表单或搜索结果开始拖动时，默认释放当前输入焦点并收起软键盘。
- 从一个输入框切换到另一个输入框时只转移焦点，保持软键盘连接，避免键盘闪退后重新弹起。
- `done`、`search`、`send` 等键盘动作按业务语义处理；完成编辑的动作应释放焦点，多行聊天输入的换行不能误收键盘。
- 路由离开、关闭弹层、提交、保存、确认、返回、打开媒体选择或进入其他业务流程时，允许随焦点释放收起键盘。
- Flutter 中使用失焦操作结束编辑。仅调用 `SystemChannels.textInput.hide()` 会残留焦点，可能导致键盘意外重弹。

## Associated Controls

- 将发送、清空、增删输入值、随机生成等连续编辑控件纳入对应输入区域。Flutter 使用 `TextFieldTapRegion` 或等价机制，显式 `groupId` 与目标输入框一致。仅需隔离不同输入组时分配不同值，验证切换不闪退重弹。
- 聊天发送按钮点击后保持输入焦点和软键盘，方便连续聊天；附件、媒体快捷入口和其他离开文本输入语境的操作不纳入输入区域。
- 搜索清空、自定义值添加和修改当前字段内容的轻量控件点击后保持焦点，除非产品流程明确要求结束编辑。
- 提交、保存、Done、关闭、返回和页面级操作不纳入输入区域。

## Implementation Rules

- 在应用或共享组件层统一处理外部失焦和滚动收键盘，避免逐页重复手势处理。仅标记真正的关联控件。
- Flutter 采用统一收键盘基线时，覆盖 `EditableTextTapOutsideIntent`，对 intent 携带的 `FocusNode` 调用 `unfocus()`。滚动用 `ScrollConfiguration` 或 `keyboardDismissBehavior`，避免手势竞争。
- 新输入框遵循前端的长度、i18n、极端文本、窄屏与稳定字段规则。

## IME and Accessibility

- 中文、日文、韩文等 IME 正在 composing 时，不得通过重建 controller、强制截断或错误转移焦点中断候选输入。
- 焦点转移和收起键盘不能吞掉按钮原本的点击、语义或键盘提交事件。
- 关联控件必须保留正确的 Semantics、禁用状态和可点击范围；没有可见文本标签的图标控件应提供 Tooltip 或平台等价说明。

## Verification

- 通用输入治理覆盖外部触摸、拖动失焦、关联控件保焦和输入框切换。局部改动验证对应交互。
- 聊天发送及多行换行、搜索清空、添加自定义值和随机生成保持焦点。提交、保存、关闭、返回及外部点击按业务语义结束编辑或释放焦点。
- Flutter Widget 测试优先断言 `FocusNode` 和 text input connection 状态，避免依赖系统键盘像素表现。
