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
  javascript: {
    title: 'JavaScript 进阶教程',
    prerequisite: '完成入门主线后',
    summary: '入门课刻意只讲语言本身；进阶部分补上浏览器这条主线：DOM、事件、表单、网络与存储，再用正则、迭代器与 Proxy 补语言深处，最后做一个可交互清单页。章节划分参考《现代 JavaScript 教程》的「浏览器：文档，事件，接口」与「其他文章」，讲解为原创中文导学，不搬运原文。',
    note: '自学补充 · 不计入入门进度',
    sourceNote: '原创导学 · 章节结构参考《现代 JavaScript 教程》，延伸阅读附原文与 MDN',
    modules: [
      {
        id: 'browser-dom',
        title: '浏览器与 DOM',
        focus: '把页面看成一棵可查询、可修改的节点树',
        outcomes: [
          '看懂 DOM 树与节点类型，能用 querySelector 精确定位',
          '会创建、插入、移动、删除节点',
          '区分 textContent 与 innerHTML，改样式优先切 class',
        ],
        lesson: [
          '入门时 JS 只跑在 Node，没有页面。浏览器里 JS 的第一步不是算数，而是拿到页面这张“节点树”。document 是入口，元素、文本、注释都是节点；日常操作的对象基本是元素。',
          '查询优先用 querySelector / querySelectorAll（CSS 选择器）；写文本用 textContent（不会被当成 HTML 解析），只有确实要插 HTML 时才用 innerHTML。改样式优先切 class，而不是堆 style 属性；批量插入先用 DocumentFragment 拼好，再一次性挂到页面上。',
        ],
        code: `const list = document.querySelector('#todo-list');

const item = document.createElement('li');
item.className = 'todo-item';
item.textContent = '买牛奶';
list.append(item);

const frag = document.createDocumentFragment();
for (const text of ['读书', '跑步']) {
  const li = document.createElement('li');
  li.textContent = text;
  frag.append(li);
}
list.append(frag);`,
        practice: '打开任意网页，在 Console 里用 querySelector 找到页面标题和第一个链接；改标题文字，再给它加一个 class。刷新页面确认改动消失，理解 DOM 改动只存在当前页面。',
        resources: [
          { label: '现代 JS 教程：DOM 树', url: 'https://zh.javascript.info/dom-nodes' },
          { label: '现代 JS 教程：搜索元素', url: 'https://zh.javascript.info/searching-elements-dom' },
          { label: '现代 JS 教程：修改文档', url: 'https://zh.javascript.info/modifying-document' },
          { label: 'MDN：DOM 简介', url: 'https://developer.mozilla.org/zh-CN/docs/Web/API/Document_Object_Model/Introduction' },
        ],
      },
      {
        id: 'events-delegation',
        title: '事件、冒泡与委托',
        focus: '让页面响应用户，而不是靠轮询猜状态',
        outcomes: [
          '会用 addEventListener 绑定与移除事件',
          '理解冒泡与捕获，能解释为什么点按钮也触发外层',
          '用事件委托处理动态列表，分清 preventDefault 与 stopPropagation',
        ],
        lesson: [
          '事件不是“点击那一刻执行”，而是浏览器把发生的事打包成事件对象，沿 DOM 树传播。默认从目标往上冒泡，所以外层监听器也会收到；捕获阶段方向相反。理解传播顺序，才能解释“为什么点一下触发了两次”。',
          '列表项经常动态增删，逐个绑定容易漏。把监听器挂在父容器上，用 event.target.closest(\'li\') 找到真正被点的项，就是事件委托。preventDefault 阻止浏览器默认行为（比如提交表单、点链接跳转），stopPropagation 阻止事件继续传播，两者解决的问题不同，不要混用。',
        ],
        code: `document.querySelector('#todo-list').addEventListener('click', (event) => {
  const item = event.target.closest('li');
  if (!item) return;
  item.classList.toggle('done');
});

document.querySelector('#todo-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const input = event.currentTarget.elements.title;
  if (!input.value.trim()) return;
  // 在这里创建并插入新条目
});`,
        practice: '给清单加“删除”按钮：按钮写在 li 里，但监听器只挂在 ul 上；点击后移除对应 li，并在 Console 按顺序打印事件经过的节点，验证冒泡。',
        resources: [
          { label: '现代 JS 教程：浏览器事件简介', url: 'https://zh.javascript.info/introduction-browser-events' },
          { label: '现代 JS 教程：冒泡和捕获', url: 'https://zh.javascript.info/bubbling-and-capturing' },
          { label: '现代 JS 教程：事件委托', url: 'https://zh.javascript.info/event-delegation' },
          { label: 'MDN：事件简介', url: 'https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Scripting/Events' },
        ],
      },
      {
        id: 'forms-lifecycle',
        title: '表单与页面生命周期',
        focus: '把用户输入稳稳接住，并在正确的时机初始化',
        outcomes: [
          '读取表单控件值，理解 input / change / submit 的触发差异',
          '用原生约束校验加自定义提示，阻止无效提交',
          '知道 DOMContentLoaded 与 load 的区别，脚本放对位置',
        ],
        lesson: [
          '表单是浏览器原生能力：required、type="email" 等约束先由浏览器检查，JS 只补它表达不了的部分。input 在每次输入时触发，change 在值确定后触发；提交事件里先 preventDefault，再统一校验，避免页面跳走。',
          '脚本执行时页面可能还没解析完。把 script 放在 body 末尾，或用 defer；需要等 DOM 就监听 DOMContentLoaded，等图片等资源用 load。不要在 DOMContentLoaded 里做耗时同步操作，那会把首屏卡住。',
        ],
        code: `const form = document.querySelector('#signup');

form.addEventListener('submit', (event) => {
  event.preventDefault();
  const { email, agree } = form.elements;

  if (!email.checkValidity()) {
    email.reportValidity();
    return;
  }
  if (!agree.checked) {
    alert('请先同意条款');
    return;
  }
  console.log('提交', email.value);
});`,
        practice: '做一个两字段表单（邮箱 + 同意条款）：邮箱格式交给 HTML 约束，条款交给 JS 校验；提交成功后清空表单并在页面显示成功提示。用 DevTools 的 Network 面板确认没有真的发请求。',
        resources: [
          { label: '现代 JS 教程：表单属性和方法', url: 'https://zh.javascript.info/form-elements' },
          { label: '现代 JS 教程：表单提交', url: 'https://zh.javascript.info/forms-submit' },
          { label: '现代 JS 教程：change / input 事件', url: 'https://zh.javascript.info/events-change-input' },
          { label: '现代 JS 教程：页面生命周期', url: 'https://zh.javascript.info/onload-ondomcontentloaded' },
        ],
      },
      {
        id: 'network-storage',
        title: '网络请求与浏览器存储',
        focus: '从本地数据走向真实数据，并让数据在刷新后还在',
        outcomes: [
          '用 fetch 发 GET / POST，检查 res.ok 并解析 JSON',
          '处理加载、失败与中止，不让错误静默吞掉',
          '用 localStorage 存少量数据，知道它只存字符串、按源隔离',
        ],
        lesson: [
          'fetch 只在网络层失败时 reject；404、500 仍然是“成功返回”，必须自己检查 res.ok。解析 JSON 前先看内容类型；写请求记得设置 Content-Type，并把对象序列化成字符串。',
          'localStorage 简单、同步、容量约 5MB，只适合少量非敏感数据；它按源隔离，刷新和重开浏览器都在。存对象要 JSON.stringify，读出来要 parse 并容错。不要把令牌、密码之类敏感信息放进去。',
        ],
        code: `async function loadTodos() {
  const res = await fetch('/api/todos');
  if (!res.ok) throw new Error('HTTP ' + res.status);
  return res.json();
}

function saveDraft(todos) {
  localStorage.setItem('todos-draft', JSON.stringify(todos));
}

const draft = JSON.parse(localStorage.getItem('todos-draft') || '[]');`,
        practice: '用一个返回 JSON 的公开接口或本地文件拉一组数据，渲染成列表；把结果缓存到 localStorage，刷新时先显示缓存、再请求更新，失败时给出提示。',
        resources: [
          { label: '现代 JS 教程：Fetch', url: 'https://zh.javascript.info/fetch' },
          { label: '现代 JS 教程：Fetch 跨源请求', url: 'https://zh.javascript.info/fetch-crossorigin' },
          { label: '现代 JS 教程：LocalStorage', url: 'https://zh.javascript.info/localstorage' },
          { label: 'MDN：Fetch API', url: 'https://developer.mozilla.org/zh-CN/docs/Web/API/Fetch_API' },
        ],
      },
      {
        id: 'language-deep',
        title: '语言深水区：正则、迭代器与 Proxy',
        focus: '处理文本与抽象结构时，少写重复循环',
        outcomes: [
          '会写常用正则，用 test / match / replace，知道贪婪与分组',
          '理解可迭代协议，能写 generator 分步产出',
          '知道 Proxy 能拦截读写，Reflect 提供配套默认行为',
        ],
        lesson: [
          '正则不是“万能查找”，先明确要匹配的边界和失败情况。test 只回答有没有，match 取结果，replace 做替换；量词默认贪婪，需要时用 ? 变惰性。复杂表达式先用小样本验证，再放进业务代码。',
          '可迭代对象让 for...of 和展开语法工作；generator 用 function* 和 yield 把一次计算拆成多步。Proxy 包住对象，在 get / set 时插入逻辑，适合做校验、日志或响应式；Reflect 提供对应的默认行为，避免手写陷阱。',
        ],
        code: `const re = /(\\d{4})-(\\d{2})-(\\d{2})/;
const m = '2026-12-10'.match(re);
console.log(m[1], m[2], m[3]);

function* countdown(n) {
  while (n > 0) yield n--;
}
console.log([...countdown(3)]); // [3, 2, 1]

const safe = new Proxy({}, {
  set(target, key, value) {
    if (typeof value !== 'number') throw new TypeError('只接受数字');
    return Reflect.set(target, key, value);
  },
});`,
        practice: '写一个表单校验器：用正则检查手机号或日期，用 generator 生成一组测试输入，用 Proxy 包住表单数据并在写入时拒绝空字符串。先列测试用例，再写实现。',
        resources: [
          { label: '现代 JS 教程：正则表达式', url: 'https://zh.javascript.info/regular-expressions' },
          { label: '现代 JS 教程：Generator', url: 'https://zh.javascript.info/generators' },
          { label: '现代 JS 教程：Proxy 和 Reflect', url: 'https://zh.javascript.info/proxy' },
          { label: 'MDN：迭代协议', url: 'https://developer.mozilla.org/zh-CN/docs/Web/JavaScript/Reference/Iteration_protocols' },
        ],
      },
      {
        id: 'capstone-todo',
        title: '综合项目：可交互清单页',
        focus: '把 DOM、事件、表单、存储和语言工具串成一个能用的页面',
        outcomes: [
          '完成增删改查、筛选、空状态与错误提示',
          '数据变化后同步 localStorage，刷新不丢',
          '用 DevTools 断点定位问题，能说清每层职责',
        ],
        lesson: [
          '项目不求功能多，求闭环：输入 → 列表 → 完成/删除 → 持久化 → 刷新恢复。先写数据层（数组 + 存储），再写渲染函数，最后接事件；每次数据变化只调用一个 render，避免 DOM 和状态各改各的。',
          '把代码拆成 store（读写与持久化）、view（渲染）、events（绑定）三块；出错时先看 Console 和断点，不要靠反复刷新猜。完成后用键盘走一遍，确认按钮可聚焦、回车可提交。',
        ],
        code: `const store = {
  items: JSON.parse(localStorage.getItem('todos') || '[]'),
  save() {
    localStorage.setItem('todos', JSON.stringify(this.items));
  },
  add(title) {
    this.items.push({ id: Date.now(), title, done: false });
    this.save();
  },
  toggle(id) {
    const item = this.items.find((x) => x.id === id);
    if (item) { item.done = !item.done; this.save(); }
  },
  remove(id) {
    this.items = this.items.filter((x) => x.id !== id);
    this.save();
  },
};`,
        practice: '从零做一个清单页：支持添加、勾选完成、删除、按状态筛选、刷新恢复，数据为空时显示空状态。完成后用 DevTools 断点跟踪一次“添加”流程，记录数据从输入到存储经过的函数。',
        resources: [
          { label: '现代 JS 教程：Document 章节', url: 'https://zh.javascript.info/document' },
          { label: '现代 JS 教程：浏览器存储', url: 'https://zh.javascript.info/data-storage' },
          { label: 'MDN：客户端存储', url: 'https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Extensions/Client-side_APIs/Client-side_storage' },
          { label: 'MDN：调试 JavaScript', url: 'https://developer.mozilla.org/zh-CN/docs/Learn_web_development/Core/Scripting/Debugging_JavaScript' },
        ],
      },
    ],
  },
};

export const getAdvancedTutorial = (packId) => ADVANCED_TUTORIALS[packId] || null;
