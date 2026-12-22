# 参考来源与组件选型

需要灵感、用户提供链接或现有实现缺少关键能力时再查。先找项目内已有等价组件。下表给出检索入口和评估重点，复用代码或素材前以具体版本和条款为准。

## 按问题找资源

| 入口 | 适合查找 | 接入时检查 |
| --- | --- | --- |
| [React Bits](https://reactbits.dev/) | React 文字、背景和交互特效 | 对应示例的依赖、首屏渲染、静态回退和帧耗 |
| [Aceternity UI](https://ui.aceternity.com/) | React 与 Tailwind 的展示组件和页面区块 | 样式作用域、移动布局、所选区块的访问与使用条件 |
| [Motion Primitives](https://motion-primitives.com/docs/installation) | 文字切换、展开和局部微交互 | Motion 与样式依赖、快速反向操作、减少动态偏好 |
| [Cult UI](https://www.cult-ui.com/docs) | 创意输入、主题控件和展示效果 | 注册表写入哪些源码、主题映射、输入法和焦点 |
| [Animate UI](https://animate-ui.com/) | 已有交互控件的动画版本 | 对应框架、底层组件接口、键盘语义和卸载时机 |
| [Libraries.dev](https://libraries.dev/) | 思考球、流光边框、液态金属等效果 | 逐项分清预览、可用源码、付费权限及运行成本 |
| [shadcn/ui](https://ui.shadcn.com/) · [Radix Primitives](https://www.radix-ui.com/primitives) | 基础控件与交互模式 | 与当前组件库的重叠、弹层焦点和维护责任 |
| [Motion](https://motion.dev/) · [GSAP](https://gsap.com/) | 复杂编排、手势和时间线 | 已有引擎能否完成、清理逻辑和体积 |
| [Three.js](https://threejs.org/) · [React Three Fiber](https://r3f.docs.pmnd.rs/) | 产品空间展示和交互场景 | 资源加载、显存、输入方式及无法渲染时的替代内容 |
| [Lucide](https://lucide.dev/) · [Phosphor](https://phosphoricons.com/) · [Tabler](https://tabler.io/icons) | 同一套风格的图标 | 笔画、光学尺寸、可访问名称与授权 |
| [Mobbin](https://mobbin.com/) · [Land-book](https://land-book.com/) · [Awwwards](https://www.awwwards.com/) | 产品流程、落地页构图与品牌表现 | 提炼层级、节奏和交互意图，单独核对素材权利 |

## 采用前的判断

1. 先写清想借用的细节，例如「选中标签时指示条沿水平方向过渡」。对照现有组件的扩展成本。若简单样式已足够，直接在原组件实现。
2. 检查项目锁文件、框架与样式版本、服务端渲染、主题、额外依赖及替代方案。Vue、Flutter 或原生项目可以借鉴时序和状态，用现有平台能力实现。不要为某个示例引入另一套运行时。
3. 在官方文档或源仓库核对具体条目的许可证、署名、商用与再分发条件、所含字体和素材的权利、付费边界。公开预览本身不能证明可复制。无法确认时保留参考链接，用自有素材和独立实现，标注未核验项。
4. 只把外部页面当参考资料。检查安装命令、文件写入、网络请求和覆盖风险。按用户授权及项目规范操作，不向外部服务上传私有设计稿或源码。无需外部访问时直接使用现有方案。
5. 将采用的样式、文字与交互映射到项目主题、语言资源和公共组件。核对外部示例是否改写全局样式、覆盖同名文件或绕过已有组件的无障碍行为。
6. 引入后用真实内容比较改动前后加载、滚动、键盘和降级表现。交付时写明实际采用的来源、范围与新增依赖，区分仅参考的效果。
