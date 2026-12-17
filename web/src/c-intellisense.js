// C 代码区轻量智能提示：关键字、标准库函数、头文件、当前文件标识符与常用模板。
// 不做语义分析（没有 clangd），但能覆盖零基础写 C 时最常用的补全需求。

const KEYWORDS = [
  'auto', 'break', 'case', 'char', 'const', 'continue', 'default', 'do', 'double',
  'else', 'enum', 'extern', 'float', 'for', 'goto', 'if', 'inline', 'int', 'long',
  'register', 'restrict', 'return', 'short', 'signed', 'sizeof', 'static', 'struct',
  'switch', 'typedef', 'union', 'unsigned', 'void', 'volatile', 'while', 'NULL',
];

const DIRECTIVES = ['include', 'define', 'ifdef', 'ifndef', 'endif', 'pragma'];

const HEADERS = [
  ['stdio.h', '标准输入输出：printf / scanf / fopen'],
  ['stdlib.h', 'malloc / free / exit / rand'],
  ['string.h', 'strlen / strcpy / strcmp / memcpy'],
  ['math.h', 'sqrt / pow / fabs（编译可能需 -lm）'],
  ['ctype.h', 'isalpha / isdigit / toupper'],
  ['stdbool.h', 'bool / true / false'],
  ['limits.h', 'INT_MAX / CHAR_BIT 等整数极限'],
  ['time.h', 'time / clock / 时间函数'],
  ['assert.h', 'assert 断言'],
];

const STD = [
  ['printf', 'int printf(const char *fmt, ...)', '按格式输出到屏幕'],
  ['scanf', 'int scanf(const char *fmt, ...)', '按格式读入（参数要传地址）'],
  ['puts', 'int puts(const char *s)', '输出字符串并换行'],
  ['putchar', 'int putchar(int c)', '输出一个字符'],
  ['getchar', 'int getchar(void)', '读入一个字符'],
  ['fgets', 'char *fgets(char *s, int size, FILE *fp)', '安全读入一行'],
  ['fprintf', 'int fprintf(FILE *fp, const char *fmt, ...)', '按格式写入文件'],
  ['fopen', 'FILE *fopen(const char *path, const char *mode)', '打开文件'],
  ['fclose', 'int fclose(FILE *fp)', '关闭文件'],
  ['fread', 'size_t fread(void *p, size_t size, size_t n, FILE *fp)', '按块读取'],
  ['fwrite', 'size_t fwrite(const void *p, size_t size, size_t n, FILE *fp)', '按块写入'],
  ['malloc', 'void *malloc(size_t size)', '向堆申请内存，失败返回 NULL'],
  ['calloc', 'void *calloc(size_t n, size_t size)', '申请并清零'],
  ['realloc', 'void *realloc(void *p, size_t size)', '调整已申请内存大小'],
  ['free', 'void free(void *p)', '释放堆内存'],
  ['exit', 'void exit(int status)', '结束程序'],
  ['atoi', 'int atoi(const char *s)', '字符串转整数'],
  ['atof', 'double atof(const char *s)', '字符串转小数'],
  ['rand', 'int rand(void)', '生成伪随机数'],
  ['srand', 'void srand(unsigned seed)', '设置随机种子'],
  ['abs', 'int abs(int x)', '整数绝对值'],
  ['qsort', 'void qsort(void *base, size_t n, size_t size, int (*cmp)(const void *, const void *))', '快速排序'],
  ['strlen', 'size_t strlen(const char *s)', '字符串长度（不含结尾 \\0）'],
  ['strcpy', 'char *strcpy(char *dst, const char *src)', '复制字符串'],
  ['strncpy', 'char *strncpy(char *dst, const char *src, size_t n)', '限定长度复制'],
  ['strcat', 'char *strcat(char *dst, const char *src)', '拼接字符串'],
  ['strcmp', 'int strcmp(const char *a, const char *b)', '比较字符串，相等返回 0'],
  ['strncmp', 'int strncmp(const char *a, const char *b, size_t n)', '比较前 n 个字符'],
  ['strchr', 'char *strchr(const char *s, int c)', '查找字符首次出现位置'],
  ['strstr', 'char *strstr(const char *s, const char *sub)', '查找子串'],
  ['memcpy', 'void *memcpy(void *dst, const void *src, size_t n)', '按字节复制'],
  ['memset', 'void *memset(void *p, int v, size_t n)', '按字节填充'],
  ['sprintf', 'int sprintf(char *buf, const char *fmt, ...)', '按格式写入字符串'],
  ['sscanf', 'int sscanf(const char *s, const char *fmt, ...)', '从字符串按格式读取'],
  ['sqrt', 'double sqrt(double x)', '平方根'],
  ['pow', 'double pow(double x, double y)', '幂运算'],
  ['fabs', 'double fabs(double x)', '小数绝对值'],
  ['floor', 'double floor(double x)', '向下取整'],
  ['ceil', 'double ceil(double x)', '向上取整'],
];

const SNIPPETS = [
  { label: 'main', detail: '主函数模板', documentation: '每个 C 程序的入口', insertText: 'int main(void) {\n  ${0}\n  return 0;\n}' },
  { label: 'printf', detail: 'printf 输出模板', documentation: '格式化输出到屏幕', insertText: 'printf("${1:%d}\\n", ${2:value});' },
  { label: 'scanf', detail: 'scanf 读入模板', documentation: '按格式读入，变量前要加 &', insertText: 'scanf("${1:%d}", &${2:value});' },
  { label: 'for', detail: 'for 循环模板', documentation: '计数循环', insertText: 'for (int ${1:i} = 0; ${1:i} < ${2:n}; ${1:i}++) {\n  ${0}\n}' },
  { label: 'while', detail: 'while 循环模板', documentation: '条件循环', insertText: 'while (${1:condition}) {\n  ${0}\n}' },
  { label: 'if', detail: 'if 分支模板', documentation: '条件判断', insertText: 'if (${1:condition}) {\n  ${0}\n}' },
  { label: 'ifelse', detail: 'if / else 模板', documentation: '二选一分支', insertText: 'if (${1:condition}) {\n  ${2}\n} else {\n  ${0}\n}' },
  { label: 'struct', detail: 'struct 定义模板', documentation: '定义结构体', insertText: 'struct ${1:Name} {\n  ${0}\n};' },
];

const PRIORITY = { snippet: 0, keyword: 1, directive: 1, header: 1, function: 2, variable: 3 };

function kindOf(kind) {
  return {
    snippet: 'Snippet',
    keyword: 'Keyword',
    directive: 'Keyword',
    header: 'File',
    function: 'Function',
    variable: 'Variable',
  }[kind] || 'Text';
}

export function cCompletions(text, lineBefore) {
  const trimmed = lineBefore.trimStart();
  const items = [];
  const seen = new Set();
  const add = (item) => {
    if (seen.has(item.label)) return;
    seen.add(item.label);
    items.push({ ...item, kindName: kindOf(item.kind), sortText: `${PRIORITY[item.kind] ?? 9}${item.label}` });
  };

  // 头文件补全：#include <...
  if (/^#\s*include\s*[<"][^>"]*$/.test(trimmed)) {
    for (const [h, doc] of HEADERS) add({ label: h, kind: 'header', detail: '标准头文件', documentation: doc, insertText: h });
    return items;
  }
  // 预处理指令补全：# + 字母
  if (/^#\s*[A-Za-z]*$/.test(trimmed)) {
    for (const d of DIRECTIVES) add({ label: d, kind: 'directive', detail: '#预处理指令', documentation: `#${d}`, insertText: d });
    return items;
  }

  for (const s of SNIPPETS) {
    add({ label: s.label, kind: 'snippet', detail: s.detail, documentation: s.documentation, insertText: s.insertText, snippet: true });
  }
  for (const k of KEYWORDS) {
    add({ label: k, kind: 'keyword', detail: 'C 关键字', insertText: k });
  }
  for (const [name, sig, doc] of STD) {
    add({ label: name, kind: 'function', detail: sig, documentation: doc, insertText: name });
  }
  // 当前文件里出现过的标识符（变量名/函数名）
  const words = new Set(text.match(/\b[A-Za-z_][A-Za-z0-9_]*\b/g) || []);
  for (const w of words) {
    if (w.length < 2) continue;
    add({ label: w, kind: 'variable', detail: '当前文件中的名字', insertText: w });
  }
  return items;
}

let installed = new Set();

export function installCIntellisense(monaco) {
  for (const lang of ['c', 'cpp']) {
    if (installed.has(lang)) continue;
    installed.add(lang);
    monaco.languages.registerCompletionItemProvider(lang, {
      triggerCharacters: ['#', '<', '"', '_'],
      provideCompletionItems(model, position) {
        const word = model.getWordUntilPosition(position);
        const line = model.getLineContent(position.lineNumber);
        const lineBefore = line.slice(0, position.column - 1);
        const range = new monaco.Range(position.lineNumber, word.startColumn, position.lineNumber, word.endColumn);
        const items = cCompletions(model.getValue(), lineBefore).map((it) => {
          const kind = monaco.languages.CompletionItemKind[it.kindName] ?? monaco.languages.CompletionItemKind.Text;
          const out = {
            label: it.label,
            kind,
            detail: it.detail,
            documentation: it.documentation,
            insertText: it.insertText,
            sortText: it.sortText,
            range,
          };
          if (it.snippet) out.insertTextRules = monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet;
          return out;
        });
        return { suggestions: items };
      },
    });
  }
}
