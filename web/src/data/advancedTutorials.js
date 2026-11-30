// 进阶教程独立于入门技能树：原创导学内容，不调用 AI、不计入入门进度。
// 新增语言时按同一结构添加 packId 即可；没有配置的语言不渲染进阶区。
export const ADVANCED_TUTORIALS = {
  'html-css': {
    title: 'HTML / CSS 进阶教程',
    prerequisite: '完成入门主线后',
    summary: '从“能把页面做出来”，走向“能应对变化、维护主题，并照顾不同用户”。四个模块各解决一类真实问题，最后做一个综合项目收口。',
    note: '自学补充 · 不计入入门进度',
    modules: [
      {
        id: 'modern-layout',
        title: '现代布局与响应式',
        focus: '让布局适应内容，而不只是适应屏幕宽度',
        outcomes: [
          '理解内在尺寸与可用空间，减少写死宽度',
          '用 auto-fit / minmax() 做自适应卡片网格',
          '认识 Subgrid，并知道容器查询适合什么场景',
        ],
        lesson: [
          '入门布局常从“这个元素应该多宽”开始。进阶后先问另一个问题：内容最少需要多少空间，容器最多能给多少？Grid 的 minmax() 正是在表达这个范围。',
          '媒体查询根据视口调整页面；容器查询根据组件所在容器调整组件。把卡片、侧栏做成可复用模块时，后者通常更合适。Subgrid 则让子网格继续使用父网格的轨道，适合标题、正文、元信息需要跨卡片对齐的场景。',
        ],
        code: `.card-grid {
  display: grid;
  grid-template-columns:
    repeat(auto-fit, minmax(min(100%, 16rem), 1fr));
  gap: 1rem;
  container-type: inline-size;
}

@container (min-width: 42rem) {
  .card { grid-template-columns: 10rem 1fr; }
}`,
        practice: '把入门项目的卡片区改成自适应网格；再把卡片内部改成容器查询。逐步缩窄浏览器，记录布局从哪一档开始变化。',
        resources: [
          { label: 'MDN：Grid 布局', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/CSS_grid_layout' },
          { label: 'MDN：容器查询', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/CSS_containment/Container_queries' },
          { label: 'MDN：Subgrid', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/Guides/Grid_layout/Subgrid' },
        ],
      },
      {
        id: 'engineering-themes',
        title: 'CSS 工程与主题',
        focus: '让样式有秩序、可替换，而不是越补越乱',
        outcomes: [
          '用自定义属性组织颜色、间距、圆角等设计令牌',
          '用级联层明确基础样式、组件和工具的优先级',
          '理解作用域与嵌套，避免主题变量意外污染全局',
        ],
        lesson: [
          '设计令牌不是“把变量名写长”，而是给设计决定一个稳定名字。组件只消费 --space-3、--color-surface，不关心它今天是 12px 还是某种主题色。这样换主题时改的是少数入口。',
          '@layer 不只是分类工具，它会改变同一优先级样式的胜负顺序。先约定 reset、base、components、utilities 的层级，比反复加 !important 更可靠。嵌套能缩短选择器，但不要为了少写几行字制造过深、过强的选择器。',
        ],
        code: `@layer reset, base, components, utilities;

@layer base {
  :root {
    --space-3: 0.75rem;
    --surface: #fbf9f3;
    --text: #262219;
  }
}

@layer components {
  .panel {
    padding: var(--space-3);
    background: var(--surface);
    color: var(--text);
  }
}`,
        practice: '给现有项目抽出至少 8 个设计令牌，再实现浅色/深色两套主题。切换主题时检查正文、边框、焦点环和代码块，不只换背景色。',
        resources: [
          { label: 'MDN：自定义属性', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/--*' },
          { label: 'MDN：级联层', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/@layer' },
          { label: 'MDN：CSS 嵌套', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/CSS_nesting' },
        ],
      },
      {
        id: 'components-accessibility',
        title: '组件、表单与无障碍',
        focus: '让不同操作方式都能顺利完成同一件事',
        outcomes: [
          '用状态选择器处理选中、禁用、无效等组件状态',
          '优先使用原生表单控件，并补齐 label 与错误关联',
          '检查键盘焦点、焦点可见性、对比度和减少动态效果',
        ],
        lesson: [
          '组件状态最好来自真实语义：:checked 对应选中，:disabled 对应禁用，:focus-visible 对应键盘焦点。:has() 可以让父级响应内部状态，例如输入框聚焦时高亮整组字段；它是增强手段，基础样式和标签仍要正常工作。',
          '无障碍不是上线前加一遍 aria。先选对原生元素，再保证键盘能到达、能操作、能退出，最后才考虑 ARIA 补足原生语义无法表达的部分。错误提示要和输入框关联，不能只靠红色说明问题。',
        ],
        code: `.field:has(input:focus-visible) {
  border-color: var(--focus);
  box-shadow: 0 0 0 3px var(--focus-ring);
}

input:user-invalid {
  border-color: var(--error);
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    scroll-behavior: auto !important;
    transition-duration: 0.01ms !important;
  }
}`,
        practice: '给一个注册表单做完整键盘走查：只用 Tab、Shift+Tab、空格和回车完成填写；触发错误后，用屏幕阅读器或浏览器无障碍树确认提示能关联到字段。',
        resources: [
          { label: 'MDN：:has()', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/:has' },
          { label: 'MDN：表单与无障碍', url: 'https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Accessibility' },
          { label: 'MDN：:focus-visible', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/:focus-visible' },
        ],
      },
      {
        id: 'debug-compat-performance',
        title: '调试、兼容与性能',
        focus: '先定位真正瓶颈，再决定加什么技术',
        outcomes: [
          '用 DevTools 检查计算样式、布局和元素重叠',
          '用 @supports 与渐进增强处理浏览器能力差异',
          '识别常见的布局抖动、渲染阻塞与资源加载问题',
        ],
        lesson: [
          '样式“没生效”时，先看浏览器最终采用的计算样式，再检查选择器、继承和层叠顺序。布局不对时，检查盒模型、包含块和 Grid/Flex 轨道，不要一开始就盲目覆盖。',
          '兼容策略不是为每个浏览器写一套页面，而是先保证核心内容和操作可用，再用 @supports 增加增强效果。性能同样要先测量：减少无效重排、控制动画属性、避免过大的图片和不必要的字体文件，通常比堆叠“优化属性”更有效。',
        ],
        code: `@supports (grid-template-columns: subgrid) {
  .card-list { grid-template-columns: subgrid; }
}

@supports not (container-type: inline-size) {
  .card { padding: 1rem; }
}

@media (prefers-reduced-motion: reduce) {
  .reveal { opacity: 1; transform: none; }
}`,
        practice: '选一个页面用 DevTools 记录修改样式前后的布局变化；再用 Lighthouse 或 Performance 面板找出一项最值得修正的问题，保留修改前后的测量结果。',
        resources: [
          { label: 'MDN：@supports', url: 'https://developer.mozilla.org/zh-CN/docs/Web/CSS/@supports' },
          { label: 'MDN：调试 CSS', url: 'https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Styling_basics/Debugging_CSS' },
          { label: 'MDN：特性检测', url: 'https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Extensions/Testing/Feature_detection' },
          { label: 'MDN：测量 Web 性能', url: 'https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Extensions/Performance/Measuring_performance' },
        ],
      },
      {
        id: 'capstone',
        title: '综合项目：可维护的响应式组件页',
        focus: '把四个模块串成一份可以展示、可以继续扩展的作品',
        outcomes: [
          '完成卡片网格、筛选表单、主题切换和状态反馈',
          '用设计令牌与级联层组织样式',
          '通过桌面、手机、键盘和减少动态效果检查',
        ],
        lesson: [
          '项目不要追求功能数量。选择一组真实内容，例如书单、活动列表或作品集，把信息层级、布局适应、表单状态和主题系统做完整。',
          '先写最小可用版本，再逐项增加 Grid、容器查询、:has() 等增强。每加一种能力，都保留不支持它时的可用版本。最终能说清“为什么这样布局、为什么这样分层”，比堆新特性更重要。',
        ],
        code: `验收顺序：
1. 内容完整，窄屏不横向溢出
2. 卡片随容器变化，不依赖固定宽度
3. 表单有标签、错误关联和清晰焦点
4. 主题切换不遗漏边框与代码块
5. 动画尊重 reduced-motion`,
        practice: '从入门项目复制一份作为进阶版本，逐模块改造。提交前用桌面和手机各走一遍，再只用键盘完成主题切换与表单提交。',
        resources: [],
      },
    ],
  },
};

export const getAdvancedTutorial = (packId) => ADVANCED_TUTORIALS[packId] || null;
