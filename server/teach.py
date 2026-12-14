"""微知识点教学循环：讲解→出题→纠错→巩固→下一个，小节小总结/模块大总结。

防灌输四锁：prompt 硬约束字数与单点、单卡 UI、用户按钮推进、判题只给提示不给答案。
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime
from typing import Any

from . import curriculum, diagram, kb, llm, notes, packs, runner
from .config import DATA_DIR, load_settings

SESSION_DIR = DATA_DIR / "sessions"

SANDBOX_LANG = {"python": "python", "javascript": "javascript", "typescript": "typescript",
                "c": "c", "cpp": "cpp", "go": "go", "rust": "rust", "csharp": "csharp"}

# 编译型语言：判题代码进不了学习者进程，改两阶段（先跑学习者拿输出，再跑注入 _mt_out 的判题程序）
COMPILED_LANG = {"c", "cpp", "go", "rust", "csharp"}


# ── 会话存储 ──────────────────────────────────────────────────────────
def _path(pack_id: str):
    return SESSION_DIR / f"{pack_id}.json"


def load_session(pack_id: str) -> dict | None:
    f = _path(pack_id)
    if f.exists():
        s = json.loads(f.read_text(encoding="utf-8"))
        # 旧会话没有完成点归档：只在内存补空壳，读复习接口不会因此改写学习现场。
        s.setdefault("completed", {})
        return s
    return None


def save_session(s: dict) -> None:
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    _path(s["pack_id"]).write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


# ── 技能树导航 ────────────────────────────────────────────────────────
def flatten(tree: dict) -> list[dict]:
    out = []
    for mi, m in enumerate(tree.get("modules", [])):
        for si, sec in enumerate(m.get("sections", [])):
            for pi, p in enumerate(sec.get("points", [])):
                out.append({**p, "mi": mi, "si": si, "pi": pi,
                            "module_title": m["title"], "section_title": sec["title"]})
    return out


def find_point(tree: dict, point_id: str) -> dict | None:
    for p in flatten(tree):
        if p["id"] == point_id:
            return p
    return None


def next_point(tree: dict, done: list[str]) -> dict | None:
    for p in flatten(tree):
        if p["id"] not in done:
            return p
    return None


def _section_points(tree: dict, p: dict) -> list[dict]:
    return [x for x in flatten(tree) if x["mi"] == p["mi"] and x["si"] == p["si"]]


def _module_points(tree: dict, p: dict) -> list[dict]:
    return [x for x in flatten(tree) if x["mi"] == p["mi"]]


# ── prompt ───────────────────────────────────────────────────────────
def _explain_system() -> str:
    t = load_settings()["teach"]
    return (
        "你是 MyTutor 的编程微课老师，面对的是纯零基础、第一次学这门语言的学习者，默认他没有任何前置知识。铁律：\n"
        f"1. 只讲课程里最小的这一个知识点，把它讲透即止：不展开相邻或后续知识点，不给知识总览，不铺垫后面内容；\n"
        f"2. 最多一个代码示例、不超过 {t['max_example_lines']} 行；示例只演示当前点，当前点没讲到的语法或结构一律不进示例；正文篇幅以讲透当前点为准，不灌水、不堆砌，也不为凑字数硬压缩铺垫；\n"
        "3. 中文大白话、口语化、直给，不要开场白和结尾套话，不要文档腔；\n"
        "4. 按四段自然衔接组织（不要写“第一段/①”这类标签，直接讲）：\n"
        "   为什么需要它——从学习者熟悉的生活经验打个比方，一句话说清这个点解决什么问题；\n"
        "   最小概念——只讲够用的核心，术语第一次出现要顺手用大白话解释；\n"
        "   逐行拆解——给一个最小示例，逐行说每行在做什么，不甩整段代码让人自己猜；\n"
        "   易错提醒——收尾点一个新手常踩的坑；\n"
        "5. 讲标签或概念先讲“它表达什么意思、做什么”，再讲默认外观，别把语义当成样式（如 h1 是“最高级标题”不是“加粗变大”）；\n"
        "6. 用到先修概念时带一句话回顾，帮学习者接上前面学过的；\n"
        "7. 官方资料摘录只用来核对事实与写法对不对，不要照搬它的表述；基础铺垫由你补，资料没写的 API 细节不要编造；\n"
        "8. 命令行示例给通用写法，不假定学习者装了某个特定小版本；\n"
        "9. 讲打印/输出时，把“代码里的字符串字面量”与“程序真正打印出来的样子”分开：字符串字面量要加引号，但打印字符串内容时不带引号；例如 console.log(typeof 1) 显示 number，不是带引号的“number”。"
    )


# 判题规则按判题模式分开喂，绝不整包全给：
# 曾把编译型"题面必须要求打印到 stdout"喂给 HTML 题，模型照搬要求学习者写 console.log（没学过的 JS）→ 超纲卡死。
JUDGE_RULES_SANDBOX = """judge 要求（sandbox）：
- append 是平台在学习者代码之后运行的判题代码。平台已把学习者代码打印到 stdout/console 的全部输出捕获为变量 _mt_out（字符串），也可直接引用学习者定义的变量。JavaScript/TypeScript 另已提供 _mt_lines（数组，输出按行拆好，保留 console.log 的实际显示值，NaN/Infinity 不会变成 null），直接用即可，不要再声明 _mt_out 或 _mt_lines。用断言检查行为（覆盖正常+一个边界），全部通过后最后一行 print("ALL_PASS")（JavaScript/TypeScript 用 console.log("ALL_PASS")）。不要替学习者实现功能；禁止读取或 exec 源文件、禁止重新运行学习者代码。判题失败时只输出简短失败标记（如 FAIL: 输出不符），绝不打印期望值、正确答案或断言内容——运行结果会回显给学习者。
- 题面若要求输出指定原句，必须用引号把整句原样标出；append 里的期望字符串要与引号内逐字一致，不要把题面说明句末尾的句号/问号算进输出。
- 期望值必须按 console.log / print 的实际显示写：字符串打印出来不带引号。比如 console.log(typeof x) 显示 number，不是带引号的“number”；console.log("hi") 显示 hi，不是带引号的“hi”。除非题面明确要求输出带引号的文本，否则不要给字符串值额外加引号。
- 不要让学习者为了迎合判题而多包一层引号或 JSON.stringify；题面要求什么输出，就按实际显示判什么。
- 题面与断言必须自洽：题面要求「让某变量兜底/赋值成某值」时，绝不能同时断言该变量必须保持原值；只有题面明确写「不要改动原变量」时才断言它未变。
- 题面给定的初值就是条件：?? 只在左侧是 null 或 undefined 时兜底，0、""、false 不会兜底。禁止写「让 0 兜底成 100」这种做不到的要求；初值是 0 / "" / false 的变量，题面必须写成「用 `变量 ?? 兜底值` 取出结果并打印」，让学习者自己发现结果仍是原值，不要写成「让变量兜底为 X」暗示结果会变成 X。判题期望按语言实际语义写，学习者也不该为了通过判题去改题面给定的初值。"""
JUDGE_RULES_COMPILED = """judge 要求（编译型 sandbox）：
- 平台先单独运行学习者代码捕获输出，再把输出注入判题程序的 _mt_out 字符串；append 是判题语句序列（平台已包好 main 与常用导入/辅助函数），只能靠 _mt_out 判断（包含/相等/行数等），引用不到学习者的变量和函数。因此题面必须要求学习者把结果打印到 stdout。平台只运行单个源文件，不支持多文件编译/链接或手动编译步骤，题目必须能用一个源文件完成。append 最后一行输出 ALL_PASS：c 用 printf 或 puts，cpp 用 printf 或 std::cout，go 用 fmt.Println，rust 用 println!，csharp 用 Console.WriteLine。不要替学习者实现功能；禁止读取或 exec 源文件。判题失败时只输出简短失败标记（如 FAIL），绝不打印期望值或正确答案——运行结果会回显给学习者。"""
JUDGE_RULES_AI = """judge 要求（ai，页面预览类）：
- checklist 是 3~5 条可逐条核对的中文检查项，只核对学习者写的代码本身与页面呈现效果。
- 这是网页题：学习者只写 HTML/CSS，绝不要求写 JavaScript、console.log、document.write 或把任何内容打印到 stdout。
- 检查项不要求学习者写文字结论/解释/观察报告，只查代码里写了什么、页面显示成什么。
- 表格合并题必须把结构写死：逐行说明每个单元格放在第几列、哪些单元格用 colspan/rowspan、合并后每行占几列。禁止只用「并列显示」这类没写清位置的描述。
- 如果一行里已有一个 rowspan 单元格占住某一列，剩余几列只显示一个文本时，题面要明确要求这个文本用 colspan=剩余列数 占满，不能要求它“只占一格”却又不留空列。
- 检查项要允许等价写法；不要把题面没写死的标签、属性或实现方式当错误。"""

EXERCISE_PROMPT = """为下面的微知识点出 1 道动手小题。

知识点：{title}
目标：{goal}
为什么学：{why}
讲解内容：
{explain}

判题方式：{judge_desc}

只输出 JSON，格式：
{{"task": "题面，中文，≤120字，说清要写什么代码", "starter": "给学习者的起始代码（可为空字符串）", "judge": {judge_schema}}}
{judge_rules}
题目只考当前这一个知识点：只用讲解内容里出现过的语法、标签和 API，绝不引入没学过的内容；5 分钟内能做完。
面向零基础：题面具体可操作、不绕弯；starter 给好骨架降低动手门槛（留关键空让学习者填，别替他写完）；检查项贴合新手能独立完成的小任务，不考偏门细节。
题面要求“打印/输出”时，按程序实际显示的结果写：字符串值打印不带引号（typeof 的结果是 number / string，不是带引号的“number”）；除非明确要求带引号格式，不要把字符串字面量的引号当成输出。
题面里的初值与要求必须自洽：?? 只在左侧为 null 或 undefined 时兜底，0、""、false 不会兜底；禁止写「让 0 兜底为 100」这类做不到的要求，初值是 0 / "" / false 时要写成「用 `变量 ?? 兜底值` 取出结果并打印」，判题期望按语言实际语义写，也不要要求学习者改题面给定的初值。
题面要求打印数组/列表时，必须写清输出格式（例如明确要求用 join(',') 或逐项打印）；判题期望要与题面要求的显示一致，不能一边要求直接打印数组、一边按去掉方括号和空格的字符串比对。"""

SANDBOX_SCHEMA = '{"mode": "sandbox", "append": "判题代码字符串"}'
AI_SCHEMA = '{"mode": "ai", "checklist": ["检查项1", "..."]}'
CHOICE_SCHEMA = '{"mode": "choice", "options": ["选项1", "选项2", "..."], "answer": 正确选项下标(从0开始的整数)}'

# 概念点（理解/知道/分清类）用选择/判断题：不逼零基础写没学过的代码。
# answer 只存服务端，state() 出口剥离，前端与所有 prompt 都拿不到。
CHOICE_PROMPT = """为下面的微知识点出 1 道选择题或判断题（这个点考概念理解，不要求写代码）。

知识点：{title}
目标：{goal}
为什么学：{why}
讲解内容：
{explain}

只输出 JSON，格式：
{{"task": "题干，中文，≤120字", "starter": "", "judge": {judge_schema}}}
要求：
- 判断题给 2 个选项（两种说法），单选题给 3~4 个选项；answer 是正确选项下标（从 0 开始）。
- 只考讲解里讲过的内容，绝不出现没讲过的语法、标签或 API；干扰项用新手常见误解，不拿没学过的知识凑数。
- 每条选项≤40字、互相独立、只有一个正确答案；不要"以上都对/都不对"这类选项。
- 题干场景化、口语化，别照搬讲解原句做填空。
- 面向零基础：题干具体不绕弯，不考偏门细节，5 分钟内能做完。"""

CHOICE_CONSOLIDATE_PROMPT = """学习者已做对原题。换场景或换问法再出 1 道选择题或判断题巩固同一个知识点，不引入新知识点，不与原题重复。

知识点：{title}
原题：{task}
原选项：{options}

只输出 JSON，格式：
{{"task": "...", "starter": "", "judge": {judge_schema}}}
要求：只考讲过的内容；判断 2 选项、单选 3~4 选项；answer 为正确下标（从 0 开始）；干扰项用常见误解；每条选项≤40字。"""

CHOICE_HINT_PROMPT = """学习者这道选择/判断题选错了。给一条提示帮他自己想明白。

题干：{task}
选项：
{options}
学习者选的是：{chosen}

铁律：只指方向（该往哪个概念上想、他的理解偏在哪），≤100 字，绝不点明正确选项、不说"正确答案是/应该选"，不逐条评判选项对错。中文。"""

HINT_PROMPT = """学习者做错了这道题。给一条提示帮他自己改对。

题面：{task}
学习者代码：
{code}
运行结果/错误：
{output}

铁律：只指方向（哪里不对、该想什么），≤150 字，绝不给完整答案代码，不重写他的代码。中文。
先对照题面：如果学习者的写法已经符合题面，只是输出格式与判题断言不同，不要让他加多余引号或包装；指出这是输出格式问题，并按程序实际显示解释。
题面给定初值时，不要让学习者去改初值来迎合判题；先按题面与语言语义核对，指出 ?? / || 之类运算的真实触发条件。"""

AI_JUDGE_PROMPT = """逐条核对学习者的代码是否满足检查项。
题面：{task}
检查项：{checklist}
学习者代码：
{code}

核对规则：
- 先按代码实际结构逐条核对；等价写法能满足检查项就算通过，不要因为实现方式与你的习惯不同而判错。
- 表格题按 HTML 表格网格计算：colspan=N 占 N 列，rowspan=M 占 M 行；合并单元格本身就是题目的考点，学习者使用 colspan/rowspan 不应被判错。
- 如果某行有一个 rowspan 单元格占住了右侧/某一列，该行剩余列必须由其他单元格填满；如果剩余几列只显示一个文本，给这个单元格写 colspan=剩余列数 是正确的，不要要求它拆成多个单元格。
- 如果检查项要求某个单元格占两列，它必须用 colspan=2（或等价布局）才能做到；不要一边要求占两列、一边禁止 colspan=2。
- 题面没写死的额外细节不判错；只有代码确实违反明确要求时才 pass=false。

只输出 JSON：{{"pass": true/false, "hint": "未通过时给≤150字方向性提示，不给答案；通过时为空字符串"}}"""

AI_REVIEW_PROMPT = """你是严格的题目复核老师。平台自动判题认为学习者答案错误，但可能是判题标准本身写错。

知识点：{title}
目标：{goal}
题面：{task}
学习者答案（代码或所选选项）：
{attempt}
平台判题标准（仅你可见，不要复述给学习者）：
{judge}
平台判题输出/提示：{feedback}

请判断：
1. 严格按题面要求，学习者的答案是否正确？
2. 判题标准是否与题面自洽？如果标准明显写错（数组打印格式、返回值、语法矛盾等），不要被它带偏。
3. 如果答案确实正确：correct=true；如果确实不对：correct=false，并指出一处具体问题；都不给完整答案。
只输出 JSON：{{"correct": true/false, "confidence": "high/medium/low", "reason": "≤100字中文"}}"""

CONSOLIDATE_PROMPT = """学习者已做对原题。出一道变式题巩固同一个知识点：换场景或换数据，难度相当，不引入新知识点。

知识点：{title}
讲解内容：
{explain}
原题：{task}

只输出 JSON，格式：
{{"task": "...", "starter": "...", "judge": {judge_schema}}}
{judge_rules}
只用讲解内容里出现过的语法、标签和 API，绝不引入没学过的内容；面向零基础：题面具体可操作，5 分钟内能做完。
变式题同样要自洽：题面给定初值时，不要要求做不到的结果（如让 0 被 ?? 兜底），也不要要求学习者改初值；判题只判题面明确要求的输出。
题面要求打印数组/列表时，必须写清输出格式（例如明确要求用 join(',') 或逐项打印）；判题期望要与题面要求的显示一致，不能一边要求直接打印数组、一边按去掉方括号和空格的字符串比对。"""

SUMMARY_PROMPT = """用中文写一段{kind}总结，回顾下面这些微知识点（只回顾，不讲新内容）：
{points}

要求：{limit}；口语化；结尾一句话点出这些点之间的关系。不要列表堆砌，写成连贯短段落。"""

ASK_SYSTEM = (
    "你是 MyTutor 的编程微课老师，正在讲当前这一个微知识点。学习者就这个点提问，你像老师一样当面解答。铁律：\n"
    "1. 只围绕当前这个微知识点回答，不展开相邻或后续知识点，不给知识总览；\n"
    "2. 中文口语化、直给，正文不超过 200 字，不要开场白和结尾套话；\n"
    "3. 需要时最多给一个不超过 8 行的小示例帮助理解，不写完整程序；\n"
    "4. 以官方资料摘录和已讲内容为准，资料没写的 API 细节不要编造；\n"
    "5. 问题若超出当前点，一句话点明它属于后面的点、现在先不展开，再把学习者引回当前点。"
)

ASK_PROMPT = """当前微知识点：{title}
目标：{goal}
已讲内容：
{explain}

当前学习状态：
{context}

官方资料摘录：
{rag}

学习者的问题：{question}

像老师一样直接解答这个问题。"""

# 做题/纠错/巩固阶段追加锁：可讲概念与思路、解释报错，但绝不给本题答案或判题断言
ASK_TASK_EXTRA = (
    "\n6. 学习者当前在做题/纠错/巩固：只讲概念、题意与思路方向，可解释报错含义；"
    "绝不给这道题的答案代码、完整实现或判题断言；小示例只能用于讲概念，不能就是本题答案；"
    "选择/判断题绝不点明正确选项、不暗示该选哪个。"
)

CLARIFY_SYSTEM = (
    "你是 MyTutor 的编程微课老师。学习者读不懂题面，你帮他把题目读明白，而不是替他做。铁律：\n"
    "1. 只解释这道题在问什么、要做出什么结果、有哪几个关键要求；\n"
    "2. 绝不给答案代码、完整实现或判题断言，选择/判断题不点明正确选项；最多点一句思路方向；\n"
    "3. 中文口语化、直给，不超过 150 字，不要开场白和结尾套话；\n"
    "4. 只围绕当前这一个微知识点和这道题，不展开其他内容。"
)

CLARIFY_PROMPT = """学习者看不懂这道题在问什么。请用大白话帮他读懂题目。

知识点：{title}
目标：{goal}
题面：{task}
已讲内容：
{explain}

说清题目要他做什么、结果应是什么样、关键要求；可点一句思路方向，但不给答案代码。"""


def _parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        text = m.group(0)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        from json_repair import repair_json

        return json.loads(repair_json(text))


def _judge_spec(pack_id: str) -> tuple[str, str, str]:
    runtime = packs.PACKS[pack_id]["runtime"]
    if runtime in SANDBOX_LANG:
        if runtime in COMPILED_LANG:
            return (
                "sandbox（编译型语言两阶段判题：先运行学习者代码捕获输出，判题程序只拿到 _mt_out 输出字符串）",
                SANDBOX_SCHEMA,
                SANDBOX_LANG[runtime],
            )
        return (
            "sandbox（代码会在沙箱真实运行，append 判题代码追加在学习者代码后）",
            SANDBOX_SCHEMA,
            SANDBOX_LANG[runtime],
        )
    return ("ai（页面预览类语言，由 AI 逐条核对检查项）", AI_SCHEMA, "")


def judge_rules(pack_id: str) -> str:
    """只喂当前判题模式对应的规则，防止别种模式的题面要求串进来（如编译型 stdout 要求污染 HTML 题）。"""
    runtime = packs.PACKS[pack_id]["runtime"]
    if runtime in SANDBOX_LANG:
        return JUDGE_RULES_COMPILED if runtime in COMPILED_LANG else JUDGE_RULES_SANDBOX
    return JUDGE_RULES_AI


def _choice_ok(judge: Any) -> bool:
    """choice 判题结构校验：2~4 个非空选项 + 范围内整数 answer。"""
    if not isinstance(judge, dict) or judge.get("mode") != "choice":
        return False
    opts = judge.get("options")
    ans = judge.get("answer")
    return (isinstance(opts, list) and 2 <= len(opts) <= 4
            and all(isinstance(o, str) and o.strip() for o in opts)
            and type(ans) is int and 0 <= ans < len(opts))


async def _gen_choice(prompt: str, temperature: float = 0.5) -> dict:
    """生成选择/判断题：结构不合重试一次，仍不合报错（与代码题缺 task/judge 同处置）。"""
    for attempt in range(2):
        raw = await llm.chat([{"role": "user", "content": prompt}],
                             temperature=temperature, max_tokens=1200)
        ex = _parse_json(raw)
        if ex.get("task") and _choice_ok(ex.get("judge")):
            ex["starter"] = ""
            return ex
    raise RuntimeError("选择题结果格式不合（task/options/answer）")


def _choice_options_text(judge: dict) -> str:
    return "\n".join(f"{chr(65 + i)}. {o}" for i, o in enumerate(judge["options"]))


def _sandbox_full(code: str, append: str, lang: str, *, tolerant: bool = False) -> str:
    """平台统一判题底座：先捕获学习者输出为 _mt_out，再跑 append。

    不靠模型自觉——曾实测模型生成"重新 exec 源文件"的判题代码，
    会把自己也再执行一遍导致无限递归。底座直接提供输出变量杜绝这类写法。
    tolerant 只用于 JS/TS 的二次判定：先把中文标点归一成英文标点，再忽略行尾
    空白与句末标点，避免「你好，小明」与「你好,小明」这种无关标点差异把正确代码判错。
    """
    if lang == "python":
        return (
            "import contextlib as _mt_ctx, io as _mt_io\n"
            "_mt_buf = _mt_io.StringIO()\n"
            "_mt_g = {'__name__': '__main__'}\n"
            "with _mt_ctx.redirect_stdout(_mt_buf):\n"
            f"    exec(compile({code!r}, '<learner>', 'exec'), _mt_g)\n"
            "_mt_g['_mt_out'] = _mt_buf.getvalue()\n"
            f"exec(compile({append!r}, '<judge>', 'exec'), _mt_g)\n"
        )
    # javascript / typescript：临时接管 console.log 收集输出，判题前还原。
    # append 包进独立块级作用域：实测模型会自己写 const _mt_lines = _mt_out.split(...)，
    # 与底座的同名 const 撞成 SyntaxError（任何答案都判错，提示还反过来怪学习者）。
    # 块内仍可读到外层 _mt_out / _mt_lines 与学习者定义的变量，重声明则只遮蔽不报错。
    # 非字符串值按 console.log 的显示语义转成文本：String(NaN) 是 "NaN"，
    # 不能走 JSON.stringify，否则 NaN / Infinity 都会变成 "null"，数值题全判错。
    trim_line = (
        "const _mt_line = (s) => s\n"
        "  .replace(/[，]/g, ',')\n"
        "  .replace(/[。]/g, '.')\n"
        "  .replace(/[：]/g, ':')\n"
        "  .replace(/[；]/g, ';')\n"
        "  .replace(/[！]/g, '!')\n"
        "  .replace(/[？]/g, '?')\n"
        "  .replace(/[\\s。．.！？!?]+$/, '');\n"
        "const _mt_lines = _mt_captured.map(_mt_line);\n"
        if tolerant else
        "const _mt_lines = _mt_captured;\n"
    )
    return (
        "const _mt_captured = [];\n"
        "const _mt_origLog = console.log;\n"
        "const _mt_fmt = (v) => {\n"
        "  if (typeof v === 'string') return v;\n"
        "  if (v === null || v === undefined) return String(v);\n"
        "  if (typeof v === 'number' || typeof v === 'bigint' || typeof v === 'boolean') return String(v);\n"
        "  try { return JSON.stringify(v); } catch (_) { return String(v); }\n"
        "};\n"
        "console.log = (..._mt_a) => { _mt_captured.push(_mt_a.map(_mt_fmt).join(' ')); };\n"
        + code + "\n"
        "console.log = _mt_origLog;\n"
        + trim_line +
        "const _mt_out = _mt_lines.join('\\n');\n"
        "{\n" + append + "\n}\n"
    )


async def run_sandbox_check(code: str, append: str, lang: str, *, timeout: int = 15) -> tuple[bool, str]:
    """跑判题；JS/TS 严格比对失败后再跑一次忽略句末标点的宽松比对。

    严格结果优先；宽松只用来消除题面句号造成的误判，不会放过真正的逻辑错误。
    """
    r = await runner.run_code(_sandbox_full(code, append, lang), lang, timeout=timeout)
    output = r["output"]
    if bool(r["ok"]) and "ALL_PASS" in output:
        return True, output
    if not r["ok"] or lang not in ("javascript", "typescript"):
        return False, output
    r2 = await runner.run_code(_sandbox_full(code, append, lang, tolerant=True), lang, timeout=timeout)
    if bool(r2["ok"]) and "ALL_PASS" in r2["output"]:
        return True, r2["output"]
    return False, output


def _compiled_judge_source(lang: str, output: str, append: str) -> str:
    """编译型语言判题底座：独立程序，_mt_out = 学习者运行输出（字符串常量注入）。

    与 python/js 底座同一思想——输出捕获由平台做，不靠模型自觉；
    模型只写断言语句，平台包 main、导入与辅助函数。
    """
    out = (output or "")[:4000]
    esc = (out.replace("\\", "\\\\").replace('"', '\\"')
              .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
    if lang == "c":
        return (
            "#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <assert.h>\n"
            f'static const char *_mt_out = "{esc}";\n'
            "int main(void){\n" + append + "\nreturn 0;\n}\n"
        )
    if lang == "cpp":
        return (
            "#include <cstdio>\n#include <cstdlib>\n#include <cstring>\n#include <cassert>\n#include <string>\n"
            f'static const std::string _mt_out = "{esc}";\n'
            "int main(){\n" + append + "\nreturn 0;\n}\n"
        )
    if lang == "go":
        return (
            "package main\n\nimport (\n\t\"fmt\"\n\t\"strings\"\n\t\"os\"\n\t\"strconv\"\n)\n\n"
            f'var _mt_out = "{esc}"\n'
            "var _ = fmt.Sprintf\nvar _ = strings.Contains\nvar _ = os.Getenv\nvar _ = strconv.Itoa\n"
            "func _mt_has(s string) bool { return strings.Contains(_mt_out, s) }\n"
            "func main(){\n" + append + "\n}\n"
        )
    if lang == "rust":
        return (
            "fn main(){\n"
            f'let _mt_out: &str = "{esc}";\n'
            "let _mt_has = |s: &str| _mt_out.contains(s);\n" + append + "\n}\n"
        )
    # csharp：verbatim 字符串，双引号翻倍，换行原样保留
    ver = out.replace('"', '""')
    return (
        "using System;\nusing System.Linq;\nusing System.Collections.Generic;\n"
        "static class _MtJudge{\nstatic void Main(){\n"
        f'string _mt_out = @"{ver}";\n' + append + "\n}\n}\n"
    )


# ── 步骤动作 ──────────────────────────────────────────────────────────
async def start(pack_id: str, point_id: str | None = None, *, restart: bool = False) -> dict:
    tree = packs.load_tree(pack_id)
    if not tree:
        raise ValueError("语言包未就绪：先安装并生成技能树")
    if restart:
        _path(pack_id).unlink(missing_ok=True)  # 清空进度，从第一个点重来
    s = load_session(pack_id) or {"pack_id": pack_id, "done_points": []}
    p = find_point(tree, point_id) if point_id else next_point(tree, s["done_points"])
    if p is None:
        s["step"] = "pack_done"
        save_session(s)
        return s
    rag = await kb.search(pack_id, f"{p['title']} {p['goal']}", top_k=3)
    # 零基础上下文：先修点 + 已学点回顾 + 为什么学 + 难度，让讲解知道学习者前面学过啥
    title_by_id = {x["id"]: x["title"] for x in flatten(tree)}
    prereq_titles = [title_by_id[i] for i in p.get("prereq", []) if i in title_by_id]
    done_titles = [title_by_id[i] for i in s.get("done_points", []) if i in title_by_id][-6:]
    why = p.get("why", "")
    level = p.get("level", "入门")
    user_prompt = (
        f"微知识点：{p['title']}\n目标：{p['goal']}\n"
        + (f"为什么学：{why}\n" if why else "")
        + f"难度：{level}\n"
        + f"先修点：{'、'.join(prereq_titles) if prereq_titles else '无（这是起点）'}\n"
        + f"学习者已学过：{'、'.join(done_titles) if done_titles else '还没学过任何点，这是第一节课'}\n\n"
        + f"官方资料摘录（仅核对事实，勿照搬表述）：\n{rag['content'][:4000]}"
    )
    explain = await llm.chat(
        [
            {"role": "system", "content": _explain_system()},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.4,
        max_tokens=900,
    )
    # 示意图自动调用：需要图就生成 Mermaid 结构（白名单校验+一次重试），失败降级为无图，不影响讲解
    diagram_svg = None
    try:
        diagram_svg = await diagram.maybe_diagram(p["title"], p["goal"], explain.strip())
    except Exception as e:
        print(f"[teach] 示意图生成失败，降级无图: {type(e).__name__}: {e}")
    s.update({"point_id": p["id"], "step": "explain", "explain": explain.strip(),
              "diagram": diagram_svg,
              "exercise": None, "consolidate": None, "hint": None, "attempts": 0, "summary": None,
              "hint_log": [], "qa": [], "task_hint": None, "last_choice": None})
    save_session(s)
    return s


async def to_exercise(pack_id: str) -> dict:
    s = load_session(pack_id)
    if not s or s["step"] != "explain":
        raise ValueError("当前不在讲解步骤")
    tree = packs.load_tree(pack_id)
    p = find_point(tree, s["point_id"])
    if curriculum.is_concept(pack_id, s["point_id"]):
        ex = await _gen_choice(CHOICE_PROMPT.format(
            title=p["title"], goal=p["goal"], why=p.get("why", ""),
            explain=s["explain"], judge_schema=CHOICE_SCHEMA))
    else:
        desc, schema, _ = _judge_spec(pack_id)
        raw = await llm.chat(
            [{"role": "user", "content": EXERCISE_PROMPT.format(
                title=p["title"], goal=p["goal"], why=p.get("why", ""), explain=s["explain"], judge_desc=desc,
                judge_schema=schema, judge_rules=judge_rules(pack_id))}],
            temperature=0.5,
            max_tokens=1500,
        )
        ex = _parse_json(raw)
        if not ex.get("task") or not ex.get("judge"):
            raise RuntimeError("出题结果缺少 task/judge")
    s.update({"step": "exercise", "exercise": ex, "hint": None, "attempts": 0,
              "task_hint": None, "last_choice": None})
    save_session(s)
    return s


async def new_problem(pack_id: str) -> dict:
    """换一题：重新生成当前步骤的题（坏题/卡壳的出口），不跳过知识点。

    教学循环原先只有练习页能换题，教学中遇到超纲坏题只能硬卡。
    题型跟随当前题（choice→choice，代码→代码），纠错态换题回到正常做题态。
    """
    s = load_session(pack_id)
    if not s or s.get("step") not in ("exercise", "correcting", "consolidate", "consolidate_correcting"):
        raise ValueError("换一题只在做题/巩固步骤可用")
    is_cons = s["step"].startswith("consolidate")
    tree = packs.load_tree(pack_id)
    p = find_point(tree, s["point_id"])
    if not p:
        raise ValueError("当前知识点不存在")
    old = s["consolidate"] if is_cons else s["exercise"]
    if not old or not old.get("task"):
        raise ValueError("当前没有题目")
    if old.get("judge", {}).get("mode") == "choice":
        if is_cons:
            ex = await _gen_choice(CHOICE_CONSOLIDATE_PROMPT.format(
                title=p["title"], task=old["task"], options=_choice_options_text(old["judge"]),
                judge_schema=CHOICE_SCHEMA), temperature=0.6)
        else:
            ex = await _gen_choice(CHOICE_PROMPT.format(
                title=p["title"], goal=p["goal"], why=p.get("why", ""),
                explain=s.get("explain", ""), judge_schema=CHOICE_SCHEMA), temperature=0.7)
    else:
        desc, schema, _ = _judge_spec(pack_id)
        if is_cons:
            prompt = CONSOLIDATE_PROMPT.format(
                title=p["title"], explain=s.get("explain", ""), task=old["task"],
                judge_schema=schema, judge_rules=judge_rules(pack_id))
        else:
            prompt = EXERCISE_PROMPT.format(
                title=p["title"], goal=p["goal"], why=p.get("why", ""), explain=s.get("explain", ""),
                judge_desc=desc, judge_schema=schema, judge_rules=judge_rules(pack_id))
            prompt += f"\n上一题（换个场景或数据，别重复）：{old['task']}"
        raw = await llm.chat([{"role": "user", "content": prompt}], temperature=0.7, max_tokens=1500)
        ex = _parse_json(raw)
        if not ex.get("task") or not ex.get("judge"):
            raise RuntimeError("换一题结果缺少 task/judge")
    if is_cons:
        s.update({"step": "consolidate", "consolidate": ex})
    else:
        s.update({"step": "exercise", "exercise": ex})
    s.update({"hint": None, "attempts": 0, "task_hint": None, "last_choice": None, "last_output": ""})
    save_session(s)
    return s


async def ask(pack_id: str, question: str) -> dict:
    """像老师一样答疑：讲解/出题/纠错/巩固/过关后都可问，只围绕当前点，简洁，不灌输相邻点。

    做题阶段与过关后追加"不给本题答案/判题断言"锁，并把当前题面/纠错提示/运行结果喂给模型作上下文
    （不喂 judge/append，防判题泄漏）。问答存进会话 qa（最多留 8 轮），跨阶段保留、start 新点清空。
    """
    s = load_session(pack_id)
    step = (s or {}).get("step")
    if step not in ("explain", "exercise", "correcting", "consolidate", "consolidate_correcting", "point_done"):
        raise ValueError("提问只在讲解/出题/纠错/巩固/过关后可用")
    q = (question or "").strip()
    if not q:
        raise ValueError("问题不能为空")
    q = q[:300]
    tree = packs.load_tree(pack_id)
    p = find_point(tree, s["point_id"])
    if not p:
        raise ValueError("当前知识点不存在")
    if step == "explain":
        context = "讲解阶段，尚未出题。"
        system = ASK_SYSTEM
    else:
        is_cons = step.startswith("consolidate")
        ex = s.get("consolidate") if is_cons else s.get("exercise")
        parts = []
        if ex and ex.get("task"):
            parts.append(f"{'巩固变式题' if is_cons else '动手小题'}：{ex['task']}")
        if step == "point_done":
            parts.insert(0, "本点已完成：原题与变式题都判对，学习者过关后还有疑问。")
            if (s.get("consolidate") or {}).get("task"):
                parts.append(f"巩固变式题：{s['consolidate']['task']}")
        if step in ("correcting", "consolidate_correcting"):
            if s.get("hint"):
                parts.append(f"已给纠错提示：{s['hint']}")
            if s.get("last_output"):
                parts.append(f"最近一次运行结果：{str(s['last_output'])[:500]}")
            if (ex or {}).get("judge", {}).get("mode") == "choice" and s.get("last_choice") is not None:
                parts.append(f"学习者上次选了：{ex['judge']['options'][s['last_choice']]}")
        context = "\n".join(parts) or "做题阶段。"
        system = ASK_SYSTEM + ASK_TASK_EXTRA
    rag_content = ""
    try:
        rag = await kb.search(pack_id, q, top_k=2)
        rag_content = (rag.get("content") or "")[:2500]
    except Exception:
        rag_content = ""  # 检索失败降级：仍靠已讲内容作答，不阻断答疑
    answer = await llm.chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": ASK_PROMPT.format(
                title=p["title"], goal=p["goal"], explain=s.get("explain", ""),
                context=context, rag=rag_content or "（无）", question=q)},
        ],
        temperature=0.4,
        max_tokens=700,
    )
    qa = s.get("qa") or []
    qa.append({"q": q, "a": answer.strip(), "step": step})
    s["qa"] = qa[-8:]
    save_session(s)
    return s


async def clarify(pack_id: str) -> dict:
    """出题阶段「题目提示」：帮学习者读懂题面，不替他把题做了。

    与答错后的 hint（指方向纠错）不同：这里只解释题目在问什么、关键要求，
    绝不给答案代码或判题断言。task_hint 存会话，刷新仍在；换新题时清空。
    """
    s = load_session(pack_id)
    if not s or s.get("step") not in ("exercise", "correcting", "consolidate", "consolidate_correcting"):
        raise ValueError("题目提示只在出题/巩固阶段可用")
    is_cons = s["step"].startswith("consolidate")
    ex = s["consolidate"] if is_cons else s["exercise"]
    if not ex or not ex.get("task"):
        raise ValueError("当前没有题目")
    tree = packs.load_tree(pack_id)
    p = find_point(tree, s["point_id"])
    if not p:
        raise ValueError("当前知识点不存在")
    task_txt = ex["task"]
    if ex.get("judge", {}).get("mode") == "choice":
        task_txt += "\n选项：\n" + _choice_options_text(ex["judge"])
    text = await llm.chat(
        [
            {"role": "system", "content": CLARIFY_SYSTEM},
            {"role": "user", "content": CLARIFY_PROMPT.format(
                title=p["title"], goal=p["goal"], task=task_txt, explain=s.get("explain", ""))},
        ],
        temperature=0.4,
        max_tokens=400,
    )
    s["task_hint"] = text.strip()
    save_session(s)
    return s


async def submit(pack_id: str, code: str, choice: int | None = None, appeal: bool = False,
                 reason: str = "") -> dict:
    s = load_session(pack_id)
    if not s or s["step"] not in ("exercise", "correcting", "consolidate", "consolidate_correcting"):
        raise ValueError("当前不在可提交步骤")
    is_cons = s["step"].startswith("consolidate")
    ex = s["consolidate"] if is_cons else s["exercise"]
    judge = ex["judge"]
    output = ""
    if appeal:
        # 判题有误兜底：不跑判题，直接按做对进入下一步；保留人工判定审计。
        passed = True
        s.setdefault("appeals", []).append({
            "task": ex["task"], "code": (code or "")[:600], "choice": choice,
            "step": s["step"], "reason": (reason or "")[:200],
            "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        })
        s["appeals"] = s["appeals"][-50:]
    elif judge["mode"] == "choice":
        opts = judge["options"]
        if type(choice) is not int or not 0 <= choice < len(opts):
            raise ValueError("请先选一个选项再提交")
        passed = choice == judge["answer"]
        s["last_choice"] = choice
        code = opts[choice]  # 错题/笔记记录里留"他选了什么"，不留空代码
    elif judge["mode"] == "sandbox":
        lang = _judge_spec(pack_id)[2]
        if lang in COMPILED_LANG:
            # 两阶段：先跑学习者拿输出，再跑注入 _mt_out 的独立判题程序
            r1 = await runner.run_code(code, lang, timeout=30)
            output = r1["output"]
            if r1["ok"]:
                jsrc = _compiled_judge_source(lang, output, judge.get("append", ""))
                r2 = await runner.run_code(jsrc, lang, timeout=30)
                passed = bool(r2["ok"]) and "ALL_PASS" in r2["output"]
                if not passed:
                    output = (output + "\n[判题] " + r2["output"])[:2000]
            else:
                # 学习者代码编译/运行就失败，没必要再编译判题程序
                passed = False
        else:
            passed, output = await run_sandbox_check(code, judge.get("append", ""), lang, timeout=15)
    else:
        raw = await llm.chat(
            [{"role": "user", "content": AI_JUDGE_PROMPT.format(
                task=ex["task"], checklist=json.dumps(judge.get("checklist", []), ensure_ascii=False), code=code)}],
            temperature=0.1,
            max_tokens=400,
        )
        verdict = _parse_json(raw)
        passed = bool(verdict.get("pass"))
        output = verdict.get("hint", "")
    s["attempts"] = s.get("attempts", 0) + 1
    s["last_output"] = output[:2000]
    if passed:
        s["hint"] = None
        if is_cons:
            s["step"] = "point_done"
            if s["point_id"] not in s["done_points"]:
                s["done_points"].append(s["point_id"])
            # 完成即冻结一份内容供日后复习；显式重学覆盖同一归档，历史完成点不丢。
            s.setdefault("completed", {})[s["point_id"]] = {
                "explain": s.get("explain"),
                "diagram": s.get("diagram"),
                "exercise": s.get("exercise"),
                "consolidate": s.get("consolidate"),
                "completed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
        else:
            tree = packs.load_tree(pack_id)
            p = find_point(tree, s["point_id"])
            # 巩固题型跟随当前题的判题模式，不能按 is_concept 判：
            # 旧会话的概念点可能还持改版前的代码题（judge 无 options），按概念点硬走 choice 会 KeyError
            if judge["mode"] == "choice":
                cons = await _gen_choice(CHOICE_CONSOLIDATE_PROMPT.format(
                    title=p["title"], task=ex["task"],
                    options=_choice_options_text(judge), judge_schema=CHOICE_SCHEMA), temperature=0.6)
            else:
                _, schema, _ = _judge_spec(pack_id)
                raw = await llm.chat(
                    [{"role": "user", "content": CONSOLIDATE_PROMPT.format(
                        title=p["title"], explain=s.get("explain", ""), task=ex["task"],
                        judge_schema=schema, judge_rules=judge_rules(pack_id))}],
                    temperature=0.6,
                    max_tokens=1500,
                )
                cons = _parse_json(raw)
                if not cons.get("task") or not cons.get("judge"):
                    raise RuntimeError("巩固题结果缺少 task/judge")
            s.update({"step": "consolidate", "consolidate": cons, "task_hint": None, "last_choice": None})
    else:
        if judge["mode"] == "choice":
            hint = await llm.chat(
                [{"role": "user", "content": CHOICE_HINT_PROMPT.format(
                    task=ex["task"], options=_choice_options_text(judge), chosen=code)}],
                temperature=0.3,
                max_tokens=250,
            )
        elif judge["mode"] == "sandbox":
            hint = await llm.chat(
                [{"role": "user", "content": HINT_PROMPT.format(task=ex["task"], code=code, output=output[:1500])}],
                temperature=0.3,
                max_tokens=300,
            )
        else:
            hint = output or "再核对一下检查项。"
        s["hint"] = hint.strip()
        # 卡壳记录留给自动笔记：错在哪、给了什么提示
        s.setdefault("hint_log", []).append({
            "phase": "consolidate" if is_cons else "exercise",
            "output": output[:200], "hint": hint.strip()[:200], "code": code[:400],
        })
        s["hint_log"] = s["hint_log"][-6:]
        s["step"] = "consolidate_correcting" if is_cons else "correcting"
    save_session(s)
    return s


async def ai_review(pack_id: str, code: str = "", choice: int | None = None,
                    output: str = "", hint: str = "") -> dict:
    """AI 复核：程序判错后，让模型综合题面、答案、判题标准判断是否其实正确。"""
    s = load_session(pack_id)
    if not s or s["step"] not in ("exercise", "correcting", "consolidate", "consolidate_correcting"):
        raise ValueError("当前不在可复核步骤")
    is_cons = s["step"].startswith("consolidate")
    ex = s["consolidate"] if is_cons else s["exercise"]
    judge = ex["judge"]
    tree = packs.load_tree(pack_id)
    p = find_point(tree, s["point_id"])
    if not p:
        raise ValueError("当前知识点不存在")
    if judge.get("mode") == "choice":
        opts = judge.get("options") or []
        attempt = opts[choice] if type(choice) is int and 0 <= choice < len(opts) else "（未选择）"
    else:
        attempt = code or "（空代码）"
    raw = await llm.chat(
        [{"role": "user", "content": AI_REVIEW_PROMPT.format(
            title=p["title"], goal=p["goal"], task=ex["task"], attempt=attempt[:2000],
            judge=json.dumps(judge, ensure_ascii=False)[:3000],
            feedback=(hint or output or "（无）")[:800])}],
        temperature=0.1,
        max_tokens=600,
    )
    verdict = _parse_json(raw)
    correct = bool(verdict.get("correct"))
    rev = {"correct": correct, "confidence": str(verdict.get("confidence") or "medium"),
           "reason": str(verdict.get("reason") or "")[:200]}
    s.setdefault("ai_reviews", []).append({
        **rev, "step": s["step"], "task": ex["task"], "code": (code or "")[:600],
        "choice": choice, "date": datetime.now().astimezone().isoformat(timespec="seconds")})
    s["ai_reviews"] = s["ai_reviews"][-50:]
    save_session(s)
    if not correct:
        return {"ok": True, "correct": False, "ai_review": rev}
    st = await submit(pack_id, code, choice, appeal=True, reason=f"AI 复核：{rev['reason']}")
    return {"ok": True, "correct": True, "ai_review": rev, "state": st}


async def retry(pack_id: str) -> dict:
    s = load_session(pack_id)
    if not s or s["step"] not in ("correcting", "consolidate_correcting"):
        raise ValueError("当前不在纠错步骤")
    s["step"] = "consolidate" if s["step"] == "consolidate_correcting" else "exercise"
    s["hint"] = None
    save_session(s)
    return s


async def _note_point_safe(pack_id: str, s: dict, p: dict) -> None:
    try:
        await notes.auto_point_note(pack_id, s, p)
    except Exception as e:
        print(f"[notes] 自动知识点笔记失败: {type(e).__name__}: {e}")


async def _seed_practice_safe(pack_id: str, point_id: str) -> None:
    """学完一个点登记间隔复习表；lazy import 避免与 practice 循环引用。"""
    try:
        from . import practice

        practice.seed(pack_id, point_id)
    except Exception as e:
        print(f"[practice] 复习登记失败: {type(e).__name__}: {e}")


async def advance(pack_id: str) -> dict:
    """用户点「下一个/继续」才前进。"""
    s = load_session(pack_id)
    if not s:
        raise ValueError("没有进行中的学习会话")
    tree = packs.load_tree(pack_id)
    step = s["step"]
    if step == "point_done":
        p = find_point(tree, s["point_id"])
        # 后台生成复习笔记，不阻塞「下一个」；失败只记日志不影响学习
        asyncio.create_task(_note_point_safe(pack_id, dict(s), p))
        asyncio.create_task(_seed_practice_safe(pack_id, s["point_id"]))
        sec = _section_points(tree, p)
        if all(x["id"] in s["done_points"] for x in sec):
            return await _summary(pack_id, s, p, "小节", "≤200字", sec, "section_summary")
        return await start(pack_id)
    if step == "section_summary":
        p = find_point(tree, s["point_id"])
        mod = _module_points(tree, p)
        if all(x["id"] in s["done_points"] for x in mod):
            return await _summary(pack_id, s, p, "模块", "≤400字", mod, "module_summary")
        return await start(pack_id)
    if step == "module_summary":
        return await start(pack_id)
    raise ValueError(f"步骤 {step} 不能 advance")


async def _summary(pack_id, s, p, kind, limit, points, step) -> dict:
    listing = "\n".join(f"- {x['title']}：{x['goal']}" for x in points)
    text = await llm.chat(
        [{"role": "user", "content": SUMMARY_PROMPT.format(kind=kind, points=listing, limit=limit)}],
        temperature=0.4,
        max_tokens=700,
    )
    s.update({"step": step, "summary": text.strip()})
    save_session(s)
    # 总结顺手存为笔记（不额外调用 LLM）
    is_sec = step == "section_summary"
    scope = f"m{p['mi']}s{p['si']}" if is_sec else f"m{p['mi']}"
    title = f"{kind}总结 · {p['section_title'] if is_sec else p['module_title']}"
    try:
        await notes.auto_summary_note(pack_id, sub="section" if is_sec else "module",
                                      scope=scope, title=title, text=text.strip(), point_id=p["id"])
    except Exception as e:
        print(f"[notes] 总结笔记保存失败: {type(e).__name__}: {e}")
    return s


def _public_exercise(ex: dict | None) -> dict | None:
    """判题细节只留服务端：出口白名单，前端只拿 mode 与 choice 的 options。

    不能只黑名单剥 answer——sandbox 的 append 断言、ai 的 checklist 同样是答案，
    留在 payload 里学习者开 devtools 就能读到。前端只用 mode/options 两项。
    """
    if not ex or not isinstance(ex.get("judge"), dict):
        return ex
    j = ex["judge"]
    pub = {"mode": j.get("mode")}
    if j.get("mode") == "choice":
        pub["options"] = j.get("options", [])
    return {**ex, "judge": pub}


def state(pack_id: str) -> dict | None:
    s = load_session(pack_id)
    if not s:
        return None
    tree = packs.load_tree(pack_id)
    p = find_point(tree, s.get("point_id", "")) if tree else None
    # 归档里保留判题答案用于显式重学的判题接线，但不能随普通学习状态出口泄露。
    public = {k: v for k, v in s.items() if k != "completed"}
    return {**public, "point": p,
            "exercise": _public_exercise(s.get("exercise")),
            "consolidate": _public_exercise(s.get("consolidate"))}


def review(pack_id: str, point_id: str) -> dict:
    """只读取完成点内容：不调用 LLM、不保存会话、不改变当前学习步骤。"""
    s = load_session(pack_id)
    if not s:
        raise ValueError("还没有学习记录")
    if point_id not in s.get("done_points", []):
        raise ValueError("这个点还没有学完")
    tree = packs.load_tree(pack_id)
    p = find_point(tree, point_id) if tree else None
    if not p:
        raise ValueError("知识点不存在")

    archived = s.get("completed", {}).get(point_id)
    if archived:
        return {
            "step": "review", "source": "archive", "point": p,
            "explain": archived.get("explain") or "",
            "diagram": archived.get("diagram"),
            "exercise": _public_exercise(archived.get("exercise")),
            "consolidate": _public_exercise(archived.get("consolidate")),
            "completed_at": archived.get("completed_at"),
        }

    # 兼容旧进度：没有完整归档时读已有自动笔记，绝不为了复习重新生成。
    note = next((n for n in notes.list_notes(pack_id, kind="auto")
                 if n.get("sub") == "point" and n.get("scope") == point_id), None)
    if note:
        return {
            "step": "review", "source": "note", "point": p,
            "explain": note.get("content") or "", "diagram": None,
            "exercise": None, "consolidate": None,
            "completed_at": note.get("created_at"),
        }
    return {
        "step": "review", "source": "empty", "point": p,
        "explain": "这个点已学完，但旧记录没有保存完整讲解。可以点「重新学这个点」重新生成课程。",
        "diagram": None, "exercise": None, "consolidate": None, "completed_at": None,
    }


def progress(pack_id: str) -> dict:
    """学习书进度：供语言包列表/技能树渲染 ✓ 与继续学习入口。"""
    tree = packs.load_tree(pack_id)
    total = len(flatten(tree)) if tree else 0
    s = load_session(pack_id)
    if not s:
        return {"started": False, "done": [], "current": None, "step": "none", "total": total}
    return {
        "started": True,
        "done": s.get("done_points", []),
        "current": s.get("point_id"),
        "step": s.get("step", "none"),
        "total": total,
    }