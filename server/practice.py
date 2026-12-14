"""阶段 3：练习题库 + 错题本 + 间隔复习。

复用教学循环的判题底座与防灌输锁：判题只给提示不给答案；题只考单点。
- 题库：按点缓存 LLM 变式题（bank）；普通取题只复用缓存，显式「换一题」才生成新题（每点上限 6 道）。
- 错题本：判错入本（题面/当时代码/提示/一句错因），重练做对自动消除，可手动移除。
- 两种练习节奏（在「我的」页切换，默认 weekly）：
  · weekly 每周综合练习：每周最多 12 道，一题一个点；本周新学的点优先，不足再补最久没综合复习的旧点；
    上周做错的点下周必现；做错照样进错题本。不动每日排期，切回 daily 时原进度还在。
  · daily 每日间隔复习：简化 SM-2，做对间隔 1→3→7→15→30 天封顶，做错归 1 天；
    教学循环学完一个点自动登记（teach.advance 里 lazy import 调用 seed）。
存储：data/practice.json 单文件，单用户无并发负担，不加依赖。
题库/排期/上次出题按「包:点」复合键存（各包点号同一套编号，裸点号会跨包串题）；
旧版裸点号数据在 _load 时按条目 pack_id 自动归位，复习进度与错题本不丢。
"""
from __future__ import annotations

import json
import random
import uuid
from datetime import date, timedelta

from . import config, curriculum, kb, llm, packs, practice_bank, runner, teach
from .config import DATA_DIR

PATH = DATA_DIR / "practice.json"
INTERVALS = [1, 3, 7, 15, 30]  # 做对第 n 次后的间隔天数（封顶 30）
BANK_CAP = 6
SERVED_CAP = 120  # 每点只留最近 120 次出题记录，供跨天去重与最少服务优先
WEEKLY_SIZE = 12  # 每周综合练习题量（一题一个点）
MANUAL_SIZE = 5  # 手动生成练习每次抽几个已学点
MANUAL_RANGES = {"yesterday": 1, "3d": 3, "7d": 7, "all": None}  # 手动练习的时间范围
MODES = ("weekly", "daily")  # weekly=每周综合练习（默认）| daily=每日间隔复习

# 出题多样性：每次生成必须落在一种具体题型与一个认知层次上，不能只换数字。
# 方法参考（只借规则，不搬原文）：
# - Jane Street agent-skills/socratic-tutor（MIT）：一次只考一个认知动作，掌握要有独立证据；
# - dmccreary/ibook-skills quiz-generator（CC BY-NC 4.0）：按 Bloom 层次对齐、重视干扰项质量。
HANDS_ON_STYLES = {
    "apply": "应用题：换一个真实小场景，用这个知识点写代码解决问题",
    "predict": "预测题：给一小段会用到该知识点的代码，让学习者判断并打印运行结果",
    "debug": "排错题：给一段有 1 处典型错误的代码，让学习者找出并改对",
    "complete": "补全题：给半成品代码，留 1~2 个关键空让学习者补全",
    "rewrite": "改写题：用另一种等价写法实现同样结果",
    "design": "设计题：把这个知识点放进一个两步小任务里完成",
}
CHOICE_STYLES = {
    "judge": "判断题：给两种说法，判断对错",
    "single": "单选题：给 3~4 个选项选一个",
    "find_error": "找错题：给一段代码或说法，选出错在哪",
    "predict": "预测题：给一个表达式或小段代码，选出运行结果",
    "scenario": "场景题：给一个真实场景，选出应该怎么做",
    "compare": "对比题：比较两种说法或写法，选出正确的一项",
}
BLOOM_LEVELS = ("理解", "应用", "分析", "应用", "综合")
STYLE_BLOOMS = {
    "apply": ("应用", "分析"),
    "predict": ("分析", "应用"),
    "debug": ("分析",),
    "complete": ("理解", "应用"),
    "rewrite": ("应用", "综合"),
    "design": ("综合",),
    "judge": ("理解", "分析"),
    "single": ("理解", "应用"),
    "find_error": ("分析",),
    "scenario": ("应用", "分析"),
    "compare": ("分析",),
}


def _k(pack_id: str, point_id: str) -> str:
    """题库/排期/上次出题的存键：必须带包名。

    各语言包的点号是同一套编号（html-css 与 javascript 都有 m1s1p1），
    只按裸 point_id 存会跨包串题：JS 练习取到 HTML/CSS 的旧题、提交报"题目不存在"，
    且 JS 学完的点登记不进复习表（键被别的包占了）。
    """
    return f"{pack_id}:{point_id}"


def _migrate(st: dict) -> bool:
    """旧数据按裸 point_id 存 → 按条目里记的 pack_id 归位到「包:点」键。

    只搬认得出归属的条目（认不出就原样留着，不猜）；已有的新键不被旧数据覆盖，
    学习者的复习次数/到期日与题库缓存都保留。
    """
    changed = False
    bank = st.setdefault("bank", {})
    for key in [k for k in bank if ":" not in k]:
        entries = bank[key]
        pid = next((x.get("pack_id") for x in entries if x.get("pack_id")), None)
        if not pid:
            continue
        cur = bank.setdefault(_k(pid, key), [])
        have = {x.get("id") for x in cur}
        cur.extend(x for x in entries if x.get("id") not in have)
        del bank[key]
        changed = True
    sched = st.setdefault("sched", {})
    for key in [k for k in sched if ":" not in k]:
        e = sched[key]
        pid = e.get("pack_id")
        if not pid:
            continue
        sched.setdefault(_k(pid, key), e)
        del sched[key]
        changed = True
    last = st.setdefault("last", {})
    for key in [k for k in last if ":" not in k]:
        pr_id = last[key]
        pid = next((x.get("pack_id") for entries in bank.values() for x in entries
                    if x.get("id") == pr_id), None)
        if not pid:
            continue
        last.setdefault(_k(pid, key), pr_id)
        del last[key]
        changed = True
    return changed


def _load() -> dict:
    if PATH.exists():
        st = json.loads(PATH.read_text(encoding="utf-8"))
        st.setdefault("served", {})
        st.setdefault("generated_days", {})
        st.setdefault("qa", {})
        st.setdefault("manual", {})
        if _migrate(st):
            _save(st)
        return st
    return {"bank": {}, "sched": {}, "wrong": [], "last": {}, "served": {},
            "generated_days": {}, "qa": {}, "manual": {}, "submitted": 0, "passed": 0}


def _save(st: dict) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def _today() -> date:
    return date.today()


def _iso(d: date) -> str:
    return d.isoformat()


# ── prompt ───────────────────────────────────────────────────────────
VARIANT_PROMPT = """为下面的微知识点出 1 道动手练习题（变式：{style_label}，认知层次：{bloom}）。

目标语言：{lang}
知识点：{title}
目标：{goal}
{avoid}{base}
判题方式：{judge_desc}

只输出 JSON，格式：
{{"task": "题面，中文，≤120字，说清要写什么代码", "starter": "给学习者的起始代码（可为空字符串）", "judge": {judge_schema}}}
{judge_rules}
题目只考当前这一个知识点，只用这个点教过的语法，绝不引入没学过的内容；5 分钟内能做完，不引入新知识点。
题面、starter、judge 必须全部使用{lang}，禁止混入其他语言的语句：例如 JavaScript 题里不能出现 print(...)、try:、def、import；Python 题里不能出现 console.log、let/const、=>。
本题必须采用「{style_label}」这种题型，认知层次是「{bloom}」。不能只换数字、变量名或场景名；题目要真正考察对应的认知动作：
- 应用题：换一个真实小场景，让学习者用该知识点写代码解决问题；starter 只能是骨架或空。
- 预测题：把要预测的代码写在题面里，starter 留空，让学习者把预测结果打印出来（判题只比较输出）。
- 排错题：给一段**确实有 1 处错误**的代码；这段代码不能直接通过判题，否则等于送答案。
- 补全题：给半成品代码，留 1~2 个关键空让学习者补全；starter 不能已经能通过判题。
- 改写题：首行给原始写法，starter 可以放原始代码，让学习者改写成等价形式；判题只检查输出与行为，不要检查原函数声明是否还存在，也不要把改写后保留的变量断言成 undefined。
- 设计题：把该知识点放进一个两步小任务里；starter 只能是骨架或空。
题面必须让学习者动手做、判断或改错，不能只是复述概念。
认知层次「{bloom}」用来控制思考深度：理解=判断或说清为什么，应用=在新场景动手，分析=找错/对比/预测，综合=把两步组合成一个小任务。
题面要求打印数组/列表时，必须写清输出格式（例如明确要求用 join(',') 或逐项打印）；判题期望要与题面要求的显示一致，不能一边要求直接打印数组、一边按去掉方括号和空格的字符串比对。
避免同质化：不要重复已出题的结构；若已有同类题，换认知动作，而不是只换例子。"""

CAUSE_PROMPT = """学习者这道题做错了。用一句话点出他错在哪（错因，不是提示）。
题面：{task}
学习者代码：
{code}
运行结果/错误：
{output}

铁律：≤30 字，中文，只说错因（如"把 == 写成了 = "），不给答案代码，不写套话。"""

PRACTICE_ASK_PROMPT = """当前微知识点：{title}
目标：{goal}

当前练习题：
{task}

学习者当前代码或所选内容：
{attempt}

这道题前面的问答：
{history}

学习者的问题：{question}

像老师一样直接解答这个问题。"""

# 概念点的变式练习同样走选择/判断（与教学循环同一规则），answer 只留服务端
CHOICE_VARIANT_PROMPT = """为下面的微知识点出 1 道选择题或判断题（变式：{style_label}，认知层次：{bloom}）。

目标语言：{lang}
知识点：{title}
目标：{goal}
{avoid}{base}

只输出 JSON，格式：
{{"task": "题干，中文，≤120字", "starter": "", "judge": {judge_schema}}}
要求：只考这个点讲过的概念，绝不出现没学过的语法或 API；判断 2 选项、单选 3~4 选项；
answer 为正确下标（从 0 开始）；干扰项用新手常见误解；每条选项≤40字；5 分钟内能做完。
题干里如果出现代码，必须使用{lang}，不能混入其他语言。
本题必须采用「{style_label}」，认知层次「{bloom}」：
- 判断题：给两种说法，判断对错。
- 单选题：给 3~4 个选项选一个。
- 找错题：题干给一段代码或说法，问错在哪。
- 预测题：给表达式或小段代码，问运行结果。
- 场景题：给真实场景，问应该怎么做。
- 对比题：比较两种说法或写法，选出正确的一项。
干扰项必须用新手常见误解，不能靠字面反义凑数；正确选项不要总放在同一位置。
认知层次「{bloom}」用来控制思考深度：理解=判断或说清为什么，应用=把概念放进场景，分析=找错/对比/推断。
避免同质化：不要只替换题面里的名词；换的是认知动作或场景，而不是同一个问法。"""


def _public_pr(pr: dict) -> dict:
    """出口白名单：前端只拿 mode 与 choice 的 options。

    sandbox 的 append 断言、ai 的 checklist、choice 的 answer 都属答案，一律不出服务端。
    """
    j = pr.get("judge")
    if not isinstance(j, dict):
        return pr
    pub = {"mode": j.get("mode")}
    if j.get("mode") == "choice":
        pub["options"] = j.get("options", [])
    return {**pr, "judge": pub}


# ── 排期 ──────────────────────────────────────────────────────────────
def seed(pack_id: str, point_id: str) -> None:
    """教学循环学完一个点时登记复习表：明天第一次复习。"""
    st = _load()
    key = _k(pack_id, point_id)
    if key not in st["sched"]:
        st["sched"][key] = {
            "pack_id": pack_id, "point_id": point_id,
            "reps": 0, "interval": 1, "due": _iso(_today() + timedelta(days=1)),
            "learned": _iso(_today()),  # 学完那天，供每周综合练习排「本周新学」
        }
        _save(st)


def _sched_pass(st: dict, pack_id: str, point_id: str) -> dict:
    key = _k(pack_id, point_id)
    e = st["sched"].get(key) or {"pack_id": pack_id, "point_id": point_id, "reps": 0}
    e["reps"] = min(e.get("reps", 0) + 1, len(INTERVALS))
    e["interval"] = INTERVALS[e["reps"] - 1]
    e["due"] = _iso(_today() + timedelta(days=e["interval"]))
    st["sched"][key] = e
    return e


def _sched_fail(st: dict, pack_id: str, point_id: str) -> dict:
    key = _k(pack_id, point_id)
    e = st["sched"].get(key) or {"pack_id": pack_id, "point_id": point_id}
    e["reps"] = 0
    e["interval"] = 1
    e["due"] = _iso(_today() + timedelta(days=1))
    st["sched"][key] = e
    return e


def due_list() -> list[dict]:
    st = _load()
    today = _iso(_today())
    out = []
    for e in st["sched"].values():
        if e["due"] <= today:
            tree = packs.load_tree(e["pack_id"])
            p = teach.find_point(tree, e["point_id"]) if tree else None
            if not p:
                continue
            out.append({**e, "title": p["title"], "goal": p["goal"],
                        "overdue": (_today() - date.fromisoformat(e["due"])).days})
    out.sort(key=lambda x: (x["due"], x["point_id"]))
    return out


# ── 练习节奏 ──────────────────────────────────────────────────────────
def mode() -> str:
    """当前练习节奏：weekly（每周综合练习，默认）| daily（每日间隔复习）。"""
    m = (config.load_settings().get("practice") or {}).get("mode", "weekly")
    return m if m in MODES else "weekly"


def set_mode(m: str) -> str:
    if m not in MODES:
        raise ValueError("练习节奏只能是 weekly（每周综合练习）或 daily（每日复习）")
    config.save_settings({"practice": {"mode": m}})
    return m


# ── 每周综合练习 ──────────────────────────────────────────────────────
def _week_key(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def _week_bounds(d: date) -> tuple[date, date]:
    monday = d - timedelta(days=d.weekday())
    return monday, monday + timedelta(days=6)


def _points_index() -> dict[str, dict[str, dict]]:
    """包 → {点号: 点}，一次读盘，供周练习选题与列表渲染。"""
    idx: dict[str, dict[str, dict]] = {}
    for pid in packs.PACKS:
        tree = packs.load_tree(pid)
        if tree:
            idx[pid] = {p["id"]: p for p in teach.flatten(tree)}
    return idx


def _learned_dates() -> dict[str, str]:
    """每个点学完的日期（包:点 → YYYY-MM-DD），读会话归档；没有归档的旧点查不到。"""
    out: dict[str, str] = {}
    for pid in packs.PACKS:
        s = teach.load_session(pid)
        if not s:
            continue
        for point_id, arch in (s.get("completed") or {}).items():
            ts = (arch or {}).get("completed_at")
            if ts:
                out[_k(pid, point_id)] = str(ts)[:10]
    return out


def _weekly_plan(st: dict) -> dict:
    """本周综合练习计划：按自然周（周一至周日）建一份，题目在开始做题时才派。

    不预先占满 12 个名额：一周里后学的新点也能排进来。
    """
    today = _today()
    wk = _week_key(today)
    plans = st.setdefault("weekly", {})
    plan = plans.get(wk)
    if not plan:
        monday, sunday = _week_bounds(today)
        plan = {"week": wk, "start": _iso(monday), "end": _iso(sunday),
                "capacity": WEEKLY_SIZE, "items": []}
        plans[wk] = plan
        for old in sorted(plans.keys())[:-2]:  # 只留本周与上周（上周错题要接着排）
            plans.pop(old, None)
    plan.setdefault("capacity", WEEKLY_SIZE)
    plan.setdefault("items", [])
    if "start" not in plan or "end" not in plan:
        monday, sunday = _week_bounds(today)
        plan.setdefault("start", _iso(monday))
        plan.setdefault("end", _iso(sunday))
    return plan


def _weekly_failed_keys(st: dict) -> set[str]:
    out: set[str] = set()
    for plan in st.get("weekly", {}).values():
        for item in plan.get("items", []):
            if item.get("result") == "fail":
                out.add(_k(item["pack_id"], item["point_id"]))
    return out


def _weekly_candidates(st: dict, plan: dict, idx: dict[str, dict[str, dict]]) -> list[dict]:
    """本周还没派的点，按优先级排好：
    1) 以前周综合练习做错的点（下周必现）；
    2) 本周新学完的点（新的在前）；
    3) 其余旧点（最久没综合复习的在前，其次到期日早的在前）。
    """
    taken = {_k(i["pack_id"], i["point_id"]) for i in plan["items"]}
    learned = _learned_dates()
    failed = _weekly_failed_keys(st)
    entries = []
    for key, e in st["sched"].items():
        if key in taken:
            continue
        if e["point_id"] not in idx.get(e["pack_id"], {}):
            continue  # 语言包卸载或技能树重生成后这个点已不存在
        entries.append(e)

    def key_of(e: dict) -> str:
        return _k(e["pack_id"], e["point_id"])

    def learned_on(e: dict) -> str:
        return learned.get(key_of(e)) or e.get("learned") or ""

    fresh_keys = {key_of(e) for e in entries if plan["start"] <= learned_on(e) <= plan["end"]}
    retry_keys = {key_of(e) for e in entries if key_of(e) in failed and key_of(e) not in fresh_keys}
    fresh = [e for e in entries if key_of(e) in fresh_keys]
    retry = [e for e in entries if key_of(e) in retry_keys]
    rest = [e for e in entries if key_of(e) not in fresh_keys and key_of(e) not in retry_keys]
    fresh.sort(key=lambda e: (learned_on(e), e["point_id"]), reverse=True)
    old_key = lambda e: (e.get("wlast", ""), e.get("due", ""), e["point_id"])  # noqa: E731
    retry.sort(key=old_key)
    rest.sort(key=old_key)
    return retry + fresh + rest


def _weekly_assign(st: dict, plan: dict, idx: dict[str, dict[str, dict]]) -> dict | None:
    """本周再派一道：还有名额且还有可派的点才派。"""
    if len(plan["items"]) >= plan["capacity"]:
        return None
    cands = _weekly_candidates(st, plan, idx)
    if not cands:
        return None
    e = cands[0]
    p = idx[e["pack_id"]][e["point_id"]]
    stl = _style_for_point(e["pack_id"], p, plan["items"])
    item = {"pack_id": e["pack_id"], "point_id": e["point_id"],
            "title": p["title"], "goal": p["goal"],
            "pack_name": packs.PACKS.get(e["pack_id"], {}).get("name", e["pack_id"]),
            "style": stl["style"], "bloom": stl["bloom"],
            "problem_id": None, "done": False, "result": None, "date": None}
    plan["items"].append(item)
    return item


def _weekly_info(plan: dict) -> dict:
    items = plan["items"]
    return {"week": plan["week"], "start": plan["start"], "end": plan["end"],
            "capacity": plan["capacity"], "assigned": len(items),
            "done": sum(1 for i in items if i.get("done")),
            "items": items}


def _manual_info(batch: dict) -> dict:
    items = batch.get("items", [])
    return {"created": batch.get("created"), "range": batch.get("range"),
            "total": len(items), "done": sum(1 for i in items if i.get("done")),
            "items": items}


def reset_week() -> dict:
    """清空本周周练计划（只清当前自然周），下次从「开始本周练习」按新规则重新派题。

    只清计划，不动错题本、每日排期与题库缓存；上一周的计划保留，供「上周做错的点」继续出现。
    """
    st = _load()
    wk = _week_key(_today())
    plans = st.setdefault("weekly", {})
    old = plans.pop(wk, None)
    _save(st)
    return {"week": wk, "cleared": bool(old),
            "items": len((old or {}).get("items", []))}


def _manual_points(st: dict, pack_id: str, rng: str) -> list[dict]:
    """手动练习选点：只从这门语言已学完的点里挑，按学完日期倒序，最多 MANUAL_SIZE 个。

    时间范围是「自然日」：昨天=昨天当天；近3天=含今天在内 3 天；近7天同理；
    全部=所有已学点。查不到学完日期的旧点只在「全部」里出现，不猜日期。
    """
    if rng not in MANUAL_RANGES:
        raise ValueError("练习范围只能是 昨天 / 近3天 / 近7天 / 全部")
    tree = packs.load_tree(pack_id)
    if not tree:
        raise ValueError("语言包未就绪：先安装并生成技能树")
    done = teach.progress(pack_id)["done"]
    if not done:
        raise ValueError("这门语言还没有学完的知识点，先去学习页学一个点")
    idx = {p["id"]: p for p in teach.flatten(tree)}
    dates = _learned_dates()
    today = _today()
    days = MANUAL_RANGES[rng]
    rows = []
    for order, point_id in enumerate(done):
        p = idx.get(point_id)
        if not p:
            continue  # 技能树重生成后旧点可能已不存在
        learned_on = dates.get(_k(pack_id, point_id)) or \
            (st["sched"].get(_k(pack_id, point_id)) or {}).get("learned") or ""
        if days is not None:
            if not learned_on:
                continue
            try:
                d = date.fromisoformat(learned_on)
            except ValueError:
                continue
            if rng == "yesterday":
                if d != today - timedelta(days=1):
                    continue
            elif d < today - timedelta(days=days - 1):
                continue
        rows.append((learned_on, p, order))
    if not rows:
        raise ValueError("这个范围里没有学完的知识点，换个范围试试")
    picked = random.sample(rows, min(MANUAL_SIZE, len(rows)))
    return [p for _, p, _ in picked]


def _manual_styles(points: list[dict], pack_id: str) -> list[dict]:
    """给一组点分配题型与认知层次：同一组里尽量不重复题型，概念点与动手点分开轮换。"""
    used_hand: list[str] = []
    used_choice: list[str] = []
    out = []
    for p in points:
        if curriculum.is_concept(pack_id, p["id"]):
            pool, used = CHOICE_STYLES, used_choice
        else:
            pool, used = HANDS_ON_STYLES, used_hand
        avail = [k for k in pool if k not in used] or list(pool)
        style = random.choice(avail)
        used.append(style)
        out.append({"style": style, "bloom": random.choice(STYLE_BLOOMS.get(style, BLOOM_LEVELS))})
    return out


def _style_for_point(pack_id: str, point: dict, items: list[dict] | None = None) -> dict:
    """周练习用：按已派题目里各题型的次数，挑当前用得最少的题型，让一周的题尽量不重样。"""
    concept = curriculum.is_concept(pack_id, point["id"])
    pool = CHOICE_STYLES if concept else HANDS_ON_STYLES
    counts = {k: 0 for k in pool}
    for it in items or []:
        style = it.get("style")
        if style in counts:
            counts[style] += 1
    fewest = min(counts.values())
    style = random.choice([k for k, n in counts.items() if n == fewest])
    return {"style": style, "bloom": random.choice(STYLE_BLOOMS.get(style, BLOOM_LEVELS))}


async def manual_start(pack_id: str, rng: str) -> dict:
    """手动生成一组巩固练习：独立于每周/每日排期，只记本组完成状态。

    范围内随机抽点，再给每个点分配不同题型与认知层次；先把组内点选好并落盘，
    再立刻出第一题；其余点在做题时按需生成，避免一次等 AI 出 5 道。
    """
    st = _load()
    pts = _manual_points(st, pack_id, rng)
    styles = _manual_styles(pts, pack_id)
    batch = {"created": _iso(_today()), "range": rng,
             "items": [{"pack_id": pack_id, "point_id": p["id"], "title": p["title"],
                        "problem_id": None, "style": stl["style"], "bloom": stl["bloom"],
                        "done": False, "result": None, "date": None}
                       for p, stl in zip(pts, styles)]}
    st.setdefault("manual", {})[pack_id] = batch
    _save(st)
    point = pts[0]
    # 新组必须出全新题：手动练习不沿用题库里上一组做过的题。
    pr = await _pick_problem(st, pack_id, point, force_new=True,
                             style=batch["items"][0]["style"], bloom=batch["items"][0]["bloom"])
    batch["items"][0]["problem_id"] = pr["id"]
    _save(st)
    return {"mode": "manual", "pack_id": pack_id, "problem": _public_pr(pr), "point": point,
            "manual": _manual_info(batch), "qa": st.get("qa", {}).get(pr["id"], []), "sched": None}


def _touch_wlast(st: dict, pack_id: str, point_id: str) -> None:
    e = st["sched"].get(_k(pack_id, point_id))
    if e is not None:
        e["wlast"] = _iso(_today())


def _sched_view(st: dict, pack_id: str, point_id: str) -> dict | None:
    e = st["sched"].get(_k(pack_id, point_id))
    if not e:
        return None
    return {"reps": e.get("reps", 0), "interval": e.get("interval", 1), "due": e.get("due")}


# ── 题库 ──────────────────────────────────────────────────────────────
def _judge_append_ok(lang_key: str, append: str) -> bool:
    """判题代码必须用目标语言：防止 JS 题里混进 Python 的 try:/print。"""
    if not append or "ALL_PASS" not in append:
        return False
    if lang_key in ("javascript", "typescript"):
        bad = ("try:", "except ", "def ", "print(", "elif ", "import ")
        return not any(b in append for b in bad) and "console.log" in append
    if lang_key == "python":
        bad = ("console.log", "let ", "const ", "=>", "function ")
        return not any(b in append for b in bad) and "print(" in append
    if lang_key in ("c", "cpp"):
        return ("printf" in append or "puts" in append or "std::cout" in append or "cout" in append) \
            and "console.log" not in append
    if lang_key == "go":
        return "fmt." in append
    if lang_key == "rust":
        return "println!" in append
    if lang_key == "csharp":
        return "Console.WriteLine" in append
    return True


def _starter_lang_ok(lang_key: str, starter: str) -> bool:
    if not starter:
        return True
    if lang_key in ("javascript", "typescript"):
        bad = ("try:", "except ", "def ", "print(", "elif ")
        return not any(b in starter for b in bad)
    if lang_key == "python":
        bad = ("console.log", "let ", "const ", "=>", "function ")
        return not any(b in starter for b in bad)
    if lang_key in ("c", "cpp", "csharp", "go", "rust"):
        bad = ("console.log", "try:", "def ", "print(")
        return not any(b in starter for b in bad)
    return True


async def _valid_generated(pack_id: str, pr: dict, style: str, lang_key: str) -> bool:
    """出题后校验：判题语言不能错；starter 不能已经能通过判题（那等于送答案）。"""
    judge = pr.get("judge") or {}
    if judge.get("mode") != "sandbox":
        return True
    append = judge.get("append") or ""
    if not _judge_append_ok(lang_key, append):
        return False
    if style == "rewrite" and "typeof" in append and "undefined" in append:
        # 改写题最常见的错误判题：要求改写成函数表达式，却断言变量必须 undefined。
        return False
    starter = (pr.get("starter") or "").strip()
    if style == "predict":
        # 预测题的代码放题面，避免学习者直接运行 starter 拿到答案。
        if starter:
            pr["task"] = (str(pr.get("task") or "").rstrip() + "\n代码：\n" + starter)[:500]
            pr["starter"] = ""
        return True
    if not starter:
        return True
    if not _starter_lang_ok(lang_key, starter):
        return False
    if style == "rewrite":
        return True  # 改写题的 starter 就是原始写法，不是答案本身
    if lang_key not in ("python", "javascript", "typescript"):
        return True  # 编译型题不在这一层跑 starter，避免误判
    try:
        passed, _ = await teach.run_sandbox_check(starter, append, lang_key, timeout=10)
        return not passed
    except Exception:
        return True


async def _generate(pack_id: str, point: dict, avoid: list[str], variant_of: str | None = None,
                    style: str | None = None, bloom: str | None = None) -> dict:
    concept = curriculum.is_concept(pack_id, point["id"])
    pool = CHOICE_STYLES if concept else HANDS_ON_STYLES
    if style not in pool:
        style = random.choice(list(pool))
    if bloom not in BLOOM_LEVELS:
        bloom = random.choice(STYLE_BLOOMS.get(style, BLOOM_LEVELS))
    style_label = pool[style]
    lang_name = packs.PACKS.get(pack_id, {}).get("name", pack_id)
    _, _, lang_key = teach._judge_spec(pack_id)
    seen = {t.strip() for t in avoid if t}
    pr = None
    reason = ""
    valid = False
    for attempt in range(3):
        avoid_txt = ("已出过的题（不要重复）：\n" + "\n".join(f"- {t}" for t in avoid)) if avoid else ""
        base_txt = (f"\n这道题刚做对，请基于它做同考点变形，换数据、场景或问法，不要原样重复：\n- {variant_of}"
                    if variant_of else "")
        if attempt:
            base_txt += f"\n上一版不合格，必须修正：{reason or '题面与已有题重复，换结构'}"
        if concept:
            pr = await teach._gen_choice(CHOICE_VARIANT_PROMPT.format(
                title=point["title"], goal=point["goal"], avoid=avoid_txt, base=base_txt,
                style_label=style_label, bloom=bloom, lang=lang_name,
                judge_schema=teach.CHOICE_SCHEMA), temperature=0.7)
        else:
            desc, schema, _ = teach._judge_spec(pack_id)
            raw = await llm.chat(
                [{"role": "user", "content": VARIANT_PROMPT.format(
                    title=point["title"], goal=point["goal"], avoid=avoid_txt, base=base_txt,
                    style_label=style_label, bloom=bloom, lang=lang_name,
                    judge_desc=desc, judge_schema=schema, judge_rules=teach.judge_rules(pack_id))}],
                temperature=0.7,
                max_tokens=1500,
            )
            pr = teach._parse_json(raw)
            if not pr.get("task") or not pr.get("judge"):
                reason = "结果缺少 task/judge"
                continue
        task = (pr.get("task") or "").strip()
        if not task:
            reason = "题面为空"
            continue
        if task in seen:
            reason = "题面与已有题重复，必须换结构"
            continue
        if not await _valid_generated(pack_id, pr, style, lang_key):
            reason = "starter 不能直接通过判题，且判题代码必须和目标语言一致"
            continue
        valid = True
        break
    if not valid:
        raise RuntimeError("题目生成不合格，请重试")
    return {"id": "pr" + uuid.uuid4().hex[:8], "pack_id": pack_id, "point_id": point["id"],
            "task": pr["task"], "starter": pr.get("starter", ""), "judge": pr["judge"],
            "style": style, "bloom": bloom}


async def _pick_problem(st: dict, pack_id: str, point: dict, force_new: bool = False,
                       variant_of: str | None = None, style: str | None = None,
                       bloom: str | None = None) -> dict:
    """跨天优先没做过的题；同一天最多生成一次，生成失败回退已有题。

    served 同时充当服务计数与当日去重表：优先取今天没出现过、累计服务最少的题。
    旧缓存没有 served 记录，按“已服务过”处理，避免第一次升级后仍重复旧题。
    """
    key = _k(pack_id, point["id"])
    today = _iso(_today())
    bank = st["bank"].setdefault(key, [])
    st.setdefault("served", {})
    st.setdefault("generated_days", {})
    history = st["served"].setdefault(key, [])
    last = st["last"].get(key)
    counts: dict[str, int] = {}
    last_seen: dict[str, str] = {}
    for item in history:
        counts[item["id"]] = counts.get(item["id"], 0) + 1
        last_seen[item["id"]] = item["date"]
    # 静态精选优先于 AI；一旦选题就落进缓存，后续提交/hint 走同一查找。
    by_id = {x["id"]: x for x in bank}
    for pr in practice_bank.for_point(pack_id, point["id"]):
        if pr["id"] not in by_id:
            bank.append(pr)
            by_id[pr["id"]] = pr
    today_ids = {x["id"] for x in history if x["date"] == today}
    available = [x for x in bank if x["id"] not in today_ids]

    def rotate(candidates: list[dict]) -> dict:
        # 最少服务 → 最久没出 → 非上一题；同日全出完才允许复用。
        return min(candidates, key=lambda x: (
            counts.get(x["id"], 0), last_seen.get(x["id"], ""), x["id"] == last,
        ))

    pr = None
    generated_today = st["generated_days"].get(key) == today
    should_generate = force_new or not bank
    # 手里只剩昨天或更早出过的题，且题库未满：先补一道，不把旧题再端上来。
    if not force_new and available and len(bank) < BANK_CAP and not generated_today:
        should_generate = all(last_seen.get(x["id"], today) < today for x in available)
    if should_generate:
        try:
            pr = await _generate(pack_id, point, [x["task"] for x in bank],
                                 variant_of=variant_of, style=style, bloom=bloom)
            bank.append(pr)
            st["bank"][key] = bank[-BANK_CAP:]
            st["generated_days"][key] = today
        except Exception as e:
            if not bank:
                raise
            print(f"[practice] 补题失败，回退已有题: {type(e).__name__}: {e}")
    if pr is None:
        pool = available or bank
        if force_new:
            # 强制新题时绝不静默把同一道端回来；没有不同题就明确报错。
            pool = [x for x in pool if x["id"] != last and
                    (not variant_of or x["task"].strip() != variant_of.strip())]
            if not pool:
                raise RuntimeError("新题生成失败，请稍后重试")
        pr = rotate(pool)
    history.append({"id": pr["id"], "date": today})
    st["served"][key] = history[-SERVED_CAP:]
    st["last"][key] = pr["id"]
    return pr


def _find_problem(st: dict, pack_id: str, problem_id: str) -> dict | None:
    for bank in st["bank"].values():
        for pr in bank:
            if pr["id"] == problem_id and pr["pack_id"] == pack_id:
                return pr
    for w in st["wrong"]:
        if w["problem_id"] == problem_id and w["pack_id"] == pack_id:
            return {"id": w["problem_id"], "pack_id": pack_id, "point_id": w["point_id"],
                    "task": w["task"], "starter": w.get("starter", ""), "judge": w["judge"]}
    return None


# ── 错题本 ────────────────────────────────────────────────────────────
def _wrong_upsert(st: dict, pack_id: str, point: dict, pr: dict, code: str, hint: str, output: str) -> dict:
    w = next((x for x in st["wrong"] if x["problem_id"] == pr["id"]), None)
    if w is None:
        w = {"id": "wr" + uuid.uuid4().hex[:8], "pack_id": pack_id, "point_id": point["id"],
             "problem_id": pr["id"], "task": pr["task"], "starter": pr.get("starter", ""),
             "judge": pr["judge"], "cause": "", "count": 0,
             "first": _iso(_today()), "code": "", "hint": ""}
        st["wrong"].append(w)
    w["count"] += 1
    w["last"] = _iso(_today())
    w["code"] = code[:600]
    w["hint"] = hint[:200]
    return w


async def _cause(task: str, code: str, output: str) -> str:
    try:
        txt = await llm.chat(
            [{"role": "user", "content": CAUSE_PROMPT.format(task=task, code=code[:1200], output=output[:600])}],
            temperature=0.2,
            max_tokens=120,
        )
        return txt.strip().splitlines()[0][:30]
    except Exception as e:
        print(f"[practice] 错因生成失败: {type(e).__name__}: {e}")
        return ""


def wrong_list() -> list[dict]:
    st = _load()
    out = []
    for w in st["wrong"]:
        tree = packs.load_tree(w["pack_id"])
        p = teach.find_point(tree, w["point_id"]) if tree else None
        out.append({**_public_pr(w), "title": p["title"] if p else w["point_id"],
                    "pack_name": packs.PACKS.get(w["pack_id"], {}).get("name", w["pack_id"])})
    out.sort(key=lambda x: x.get("last", x["first"]), reverse=True)
    return out


def wrong_remove(wrong_id: str) -> bool:
    st = _load()
    n = len(st["wrong"])
    st["wrong"] = [w for w in st["wrong"] if w["id"] != wrong_id]
    _save(st)
    return len(st["wrong"]) < n


# ── 动作 ──────────────────────────────────────────────────────────────
async def next_problem(mode: str, pack_id: str | None = None, point_id: str | None = None,
                       wrong_id: str | None = None, force_new: bool = False,
                       variant_of: str | None = None) -> dict:
    st = _load()
    if mode == "wrong":
        w = next((x for x in st["wrong"] if x["id"] == wrong_id), None) if wrong_id else (st["wrong"] or [None])[0]
        if not w:
            raise ValueError("错题本是空的")
        pr = {"id": w["problem_id"], "pack_id": w["pack_id"], "point_id": w["point_id"],
              "task": w["task"], "starter": w.get("starter", ""), "judge": w["judge"]}
        point = teach.find_point(packs.load_tree(w["pack_id"]), w["point_id"])
        return {"mode": "wrong", "wrong_id": w["id"], "problem": _public_pr(pr), "point": point,
                "pack_id": w["pack_id"], "cause": w.get("cause", ""), "count": w["count"],
                "qa": st.get("qa", {}).get(pr["id"], [])}
    if mode == "due":
        dues = due_list()
        if pack_id:
            dues = [d for d in dues if d["pack_id"] == pack_id]
        if point_id:
            # 点号跨包重复：包与点必须同时匹配；当前点已完成就明确提示，不偷偷跳题。
            dues = [d for d in dues if d["point_id"] == point_id]
        if not dues:
            if point_id:
                raise ValueError("这个知识点今天没有待复习任务")
            if pack_id:
                raise ValueError("这门语言今天没有待复习任务了")
            raise ValueError("今天没有待复习任务了")
        pick = dues[0]
        pack_id, point_id = pick["pack_id"], pick["point_id"]
    plan = None
    weekly_item = None
    manual_info = None
    manual_item = None
    if mode == "manual":
        if not pack_id:
            raise ValueError("先选择语言并手动生成一组练习题")
        batch = (st.get("manual") or {}).get(pack_id)
        if not batch or not batch.get("items"):
            raise ValueError("先手动生成一组练习题")
        if point_id:
            item = next((i for i in batch["items"] if i["point_id"] == point_id), None)
            if item is None:
                raise ValueError("这个知识点不在手动练习里")
        else:
            item = next((i for i in batch["items"] if not i.get("done")), None)
            if item is None:
                raise ValueError("这组手动练习已经做完了，重新生成一组吧")
        point_id = item["point_id"]
        manual_item = item
        manual_info = _manual_info(batch)
    if mode == "weekly":
        plan = _weekly_plan(st)
        idx = _points_index()
        if point_id or pack_id:
            if not (point_id and pack_id):
                raise ValueError("周练习需要同时给出语言包与知识点")
            weekly_item = next((i for i in plan["items"]
                                if i["pack_id"] == pack_id and i["point_id"] == point_id), None)
            if weekly_item is None:
                raise ValueError("这个知识点不在本周综合练习里")
        else:
            # 先续做已派但没做完的；都做完了再派新的。
            weekly_item = next((i for i in plan["items"] if not i.get("done")), None)
            if weekly_item is None:
                weekly_item = _weekly_assign(st, plan, idx)
            if weekly_item is None:
                raise ValueError("本周综合练习已经全部做完，下周再来" if plan["items"]
                                 else "还没有学完的知识点，先去学习页学一个点")
        pack_id, point_id = weekly_item["pack_id"], weekly_item["point_id"]
    if not pack_id or not point_id:
        raise ValueError("节点刷题需要 pack_id 与 point_id")
    tree = packs.load_tree(pack_id)
    if not tree:
        raise ValueError("语言包未就绪：先安装并生成技能树")
    point = teach.find_point(tree, point_id)
    if not point:
        raise ValueError(f"技能树里没有点 {point_id}")
    if weekly_item is not None and not weekly_item.get("style"):
        # 旧周计划没有题型字段：按已派题目补齐，后续都走同一套题型出题。
        weekly_item.update(_style_for_point(
            pack_id, point, [i for i in plan["items"] if i is not weekly_item]))
    if manual_item is not None:
        # 同一组里回到某个点：复用该点已经发过的题；换题或首次打开才生成全新题。
        pr = None
        if not force_new and manual_item.get("problem_id"):
            pr = _find_problem(st, pack_id, manual_item["problem_id"])
        if pr is None:
            pr = await _pick_problem(st, pack_id, point, force_new=True, variant_of=variant_of,
                                     style=manual_item.get("style"), bloom=manual_item.get("bloom"))
        manual_item["problem_id"] = pr["id"]
    elif weekly_item is not None:
        # 周练习同样按分配到的题型生成；同一条目重进复用当前题，不做无谓重生成。
        pr = None
        if not force_new and weekly_item.get("problem_id"):
            pr = _find_problem(st, pack_id, weekly_item["problem_id"])
        if pr is None:
            pr = await _pick_problem(st, pack_id, point, force_new=True, variant_of=variant_of,
                                     style=weekly_item.get("style"), bloom=weekly_item.get("bloom"))
        weekly_item["problem_id"] = pr["id"]
    else:
        pr = await _pick_problem(st, pack_id, point, force_new=force_new, variant_of=variant_of)
    _save(st)
    out = {"mode": mode, "problem": _public_pr(pr), "point": point, "pack_id": pack_id,
           "sched": _sched_view(st, pack_id, point_id),
           "qa": st.get("qa", {}).get(pr["id"], [])}
    if plan is not None:
        out["weekly"] = {**_weekly_info(plan),
                         "index": plan["items"].index(weekly_item) + 1,
                         "item_done": bool(weekly_item.get("done"))}
    if manual_info is not None:
        out["manual"] = manual_info
    return out


async def submit(pack_id: str, problem_id: str, code: str, wrong_id: str | None = None,
                 choice: int | None = None, mode: str | None = None) -> dict:
    st = _load()
    pr = _find_problem(st, pack_id, problem_id)
    if not pr:
        raise ValueError("题目不存在或已过期，请换一题")
    tree = packs.load_tree(pack_id)
    point = teach.find_point(tree, pr["point_id"])
    if not point:
        raise ValueError("技能树里没有这道题的知识点")
    judge = pr["judge"]
    output = ""
    if judge["mode"] == "choice":
        opts = judge["options"]
        if type(choice) is not int or not 0 <= choice < len(opts):
            raise ValueError("请先选一个选项再提交")
        passed = choice == judge["answer"]
        code = opts[choice]  # 错题本里留"他选了什么"
    elif judge["mode"] == "sandbox":
        lang = teach._judge_spec(pack_id)[2]
        passed, output = await teach.run_sandbox_check(
            code, judge.get("append", ""), lang, timeout=15)
    else:
        raw = await llm.chat(
            [{"role": "user", "content": teach.AI_JUDGE_PROMPT.format(
                task=pr["task"], checklist=json.dumps(judge.get("checklist", []), ensure_ascii=False), code=code)}],
            temperature=0.1,
            max_tokens=400,
        )
        verdict = teach._parse_json(raw)
        passed = bool(verdict.get("pass"))
        output = verdict.get("hint", "")
    st["submitted"] = st.get("submitted", 0) + 1
    by_pack = st.setdefault("submitted_by_pack", {})
    by_pack[pack_id] = by_pack.get(pack_id, 0) + 1
    plan = None
    weekly_item = None
    manual_batch = None
    manual_item = None
    if mode == "weekly":
        plan = _weekly_plan(st)
        weekly_item = next((i for i in plan["items"]
                            if i["pack_id"] == pack_id and i["point_id"] == pr["point_id"]), None)
    elif mode == "manual":
        manual_batch = (st.get("manual") or {}).get(pack_id)
        if not manual_batch:
            raise ValueError("这组手动练习已失效，请重新生成")
        manual_item = next((i for i in manual_batch.get("items", [])
                            if i["point_id"] == pr["point_id"]), None)
        if manual_item is None:
            raise ValueError("这道题不在当前手动练习里，请重新生成")
    if passed:
        st["passed"] = st.get("passed", 0) + 1
        if weekly_item is not None:
            # 周练习只记本周进度与「上次综合复习日」，不动每日排期：切回每日模式原进度还在。
            weekly_item.update({"done": True, "result": "pass", "date": _iso(_today())})
            _touch_wlast(st, pack_id, pr["point_id"])
        elif manual_item is not None:
            # 手动练习只记本组状态，不进入每周/每日排期。
            manual_item.update({"done": True, "result": "pass", "date": _iso(_today())})
        else:
            _sched_pass(st, pack_id, pr["point_id"])
        # 同一道题可能既在待复习队列、也在错题本。无论从哪个入口做对，都消除对应错题。
        n = len(st["wrong"])
        st["wrong"] = [w for w in st["wrong"] if not (
            w["problem_id"] == pr["id"] and w["pack_id"] == pack_id
        )]
        removed = len(st["wrong"]) < n
        _save(st)
        out = {"pass": True, "hint": "", "output": output[:2000],
               "sched": _sched_view(st, pack_id, pr["point_id"]),
               "wrong_removed": removed}
        if plan is not None:
            out["weekly"] = _weekly_info(plan)
        if manual_batch is not None:
            out["manual"] = _manual_info(manual_batch)
        return out
    if judge["mode"] == "choice":
        hint = (await llm.chat(
            [{"role": "user", "content": teach.CHOICE_HINT_PROMPT.format(
                task=pr["task"], options=teach._choice_options_text(judge), chosen=code)}],
            temperature=0.3,
            max_tokens=250,
        )).strip()
    elif judge["mode"] == "sandbox":
        hint = (await llm.chat(
            [{"role": "user", "content": teach.HINT_PROMPT.format(task=pr["task"], code=code, output=output[:1500])}],
            temperature=0.3,
            max_tokens=300,
        )).strip()
    else:
        hint = output or "再核对一下检查项。"
    w = _wrong_upsert(st, pack_id, point, pr, code, hint, output)
    if not w["cause"]:
        w["cause"] = await _cause(pr["task"], code, output)
    if weekly_item is not None:
        # 做错也记本周已练（不卡在一道题上）：错题进错题本，下周综合练习必现。
        weekly_item.update({"done": True, "result": "fail", "date": _iso(_today())})
        _touch_wlast(st, pack_id, pr["point_id"])
    elif manual_item is not None:
        # 手动练习做错同样只记本组，错题照常进错题本，不动排期。
        manual_item.update({"done": True, "result": "fail", "date": _iso(_today())})
    else:
        _sched_fail(st, pack_id, pr["point_id"])
    _save(st)
    out = {"pass": False, "hint": hint, "output": output[:2000], "wrong_id": w["id"],
           "cause": w["cause"], "count": w["count"],
           "sched": _sched_view(st, pack_id, pr["point_id"])}
    if plan is not None:
        out["weekly"] = _weekly_info(plan)
    if manual_batch is not None:
        out["manual"] = _manual_info(manual_batch)
    return out


def appeal(pack_id: str, problem_id: str, code: str = "", choice: int | None = None,
           reason: str = "", mode: str | None = None, source: str = "manual") -> dict:
    """判题有误兜底：学习者确认代码符合题意后，按做对记账并清掉错题。

    仍保留完整审计：题面、代码/选项、申诉说明、模式与日期都记进 appeals；
    周练/手动练习改记为完成，每日排期按做对推进，不重新跑判题。
    """
    st = _load()
    pr = _find_problem(st, pack_id, problem_id)
    if not pr:
        raise ValueError("题目不存在或已过期，请换一题")
    tree = packs.load_tree(pack_id)
    point = teach.find_point(tree, pr["point_id"]) if tree else None
    if not point:
        raise ValueError("技能树里没有这道题的知识点")
    today = _iso(_today())
    if any(a.get("pack_id") == pack_id and a.get("problem_id") == problem_id
           and a.get("date") == today for a in st.get("appeals", [])):
        raise ValueError("这道题今天已经标记过一次了")
    plan = None
    weekly_item = None
    manual_batch = None
    manual_item = None
    if mode == "weekly":
        plan = _weekly_plan(st)
        weekly_item = next((i for i in plan["items"]
                            if i["pack_id"] == pack_id and i["point_id"] == pr["point_id"]), None)
        if weekly_item is None:
            raise ValueError("这道题不在本周综合练习里")
        weekly_item.update({"done": True, "result": "pass", "date": today})
        _touch_wlast(st, pack_id, pr["point_id"])
    elif mode == "manual":
        manual_batch = (st.get("manual") or {}).get(pack_id)
        if not manual_batch:
            raise ValueError("这组手动练习已失效，请重新生成")
        manual_item = next((i for i in manual_batch.get("items", [])
                            if i["point_id"] == pr["point_id"]), None)
        if manual_item is None:
            raise ValueError("这道题不在当前手动练习里")
        manual_item.update({"done": True, "result": "pass", "date": today})
    else:
        _sched_pass(st, pack_id, pr["point_id"])
    st["passed"] = st.get("passed", 0) + 1
    n = len(st["wrong"])
    st["wrong"] = [w for w in st["wrong"] if not (
        w["problem_id"] == pr["id"] and w["pack_id"] == pack_id)]
    removed = len(st["wrong"]) < n
    ap = {"id": "ap" + uuid.uuid4().hex[:8], "pack_id": pack_id,
          "point_id": pr["point_id"], "problem_id": pr["id"], "task": pr["task"],
          "code": (code or "")[:600], "choice": choice, "reason": (reason or "")[:200],
          "mode": mode or "point", "source": source, "date": today}
    st.setdefault("appeals", []).append(ap)
    st["appeals"] = st["appeals"][-200:]
    _save(st)
    out = {"pass": True, "appeal": True, "appeal_id": ap["id"], "hint": "", "output": "",
           "wrong_removed": removed, "sched": _sched_view(st, pack_id, pr["point_id"])}
    if plan is not None:
        out["weekly"] = _weekly_info(plan)
    if manual_batch is not None:
        out["manual"] = _manual_info(manual_batch)
    return out


async def ai_review(pack_id: str, problem_id: str, code: str = "", choice: int | None = None,
                    mode: str | None = None, output: str = "", hint: str = "") -> dict:
    """AI 复核：程序判错后，让模型综合题面、答案、判题标准判断是否其实正确。

    判题标准只给模型看，不出现在返回值里；复核为正确时按做对记账并留 AI 审计。
    """
    st = _load()
    pr = _find_problem(st, pack_id, problem_id)
    if not pr:
        raise ValueError("题目不存在或已过期，请换一题")
    tree = packs.load_tree(pack_id)
    point = teach.find_point(tree, pr["point_id"]) if tree else None
    if not point:
        raise ValueError("技能树里没有这道题的知识点")
    judge = pr.get("judge") or {}
    if judge.get("mode") == "choice":
        opts = judge.get("options") or []
        attempt = opts[choice] if type(choice) is int and 0 <= choice < len(opts) else "（未选择）"
    else:
        attempt = code or "（空代码）"
    feedback = (hint or output or "（无）")[:800]
    raw = await llm.chat(
        [{"role": "user", "content": teach.AI_REVIEW_PROMPT.format(
            title=point["title"], goal=point["goal"], task=pr["task"],
            attempt=attempt[:2000], judge=json.dumps(judge, ensure_ascii=False)[:3000],
            feedback=feedback)}],
        temperature=0.1,
        max_tokens=600,
    )
    verdict = teach._parse_json(raw)
    correct = bool(verdict.get("correct"))
    rev = {"correct": correct, "confidence": str(verdict.get("confidence") or "medium"),
           "reason": str(verdict.get("reason") or "")[:200]}
    st.setdefault("ai_reviews", []).append({
        **rev, "pack_id": pack_id, "point_id": pr["point_id"], "problem_id": pr["id"],
        "task": pr["task"], "code": (code or "")[:600], "choice": choice,
        "mode": mode or "point", "date": _iso(_today())})
    st["ai_reviews"] = st["ai_reviews"][-200:]
    _save(st)
    if not correct:
        return {"ok": True, "correct": False, "ai_review": rev}
    out = appeal(pack_id, problem_id, code, choice, f"AI 复核：{rev['reason']}", mode, source="ai")
    return {**out, "correct": True, "ai_review": rev}


async def hint(pack_id: str, problem_id: str, code: str, choice: int | None = None) -> dict:
    """只要提示不判题：不记错题、不动排期。提示锁同教学循环：只指方向不给答案。"""
    st = _load()
    pr = _find_problem(st, pack_id, problem_id)
    if not pr:
        raise ValueError("题目不存在或已过期，请换一题")
    output = ""
    if pr["judge"]["mode"] == "choice":
        opts = pr["judge"]["options"]
        chosen = opts[choice] if type(choice) is int and 0 <= choice < len(opts) else "（尚未选择）"
        txt = await llm.chat(
            [{"role": "user", "content": teach.CHOICE_HINT_PROMPT.format(
                task=pr["task"], options=teach._choice_options_text(pr["judge"]), chosen=chosen)}],
            temperature=0.3,
            max_tokens=250,
        )
        return {"hint": txt.strip(), "output": ""}
    if pr["judge"]["mode"] == "sandbox":
        lang = teach._judge_spec(pack_id)[2]
        r = await runner.run_code(code, lang, timeout=15)
        output = r["output"]
    txt = await llm.chat(
        [{"role": "user", "content": teach.HINT_PROMPT.format(task=pr["task"], code=code, output=output[:1500])}],
        temperature=0.3,
        max_tokens=300,
    )
    return {"hint": txt.strip(), "output": output[:2000]}


async def ask(pack_id: str, problem_id: str, question: str, code: str = "",
              choice: int | None = None) -> dict:
    """练习区问老师：只带题干与学习者输入，绝不把判题答案交给模型。"""
    st = _load()
    pr = _find_problem(st, pack_id, problem_id)
    if not pr:
        raise ValueError("题目不存在或已过期，请换一题")
    q = question.strip()[:300]
    if not q:
        raise ValueError("请先写下想问的问题")
    point = teach.find_point(packs.load_tree(pack_id), pr["point_id"]) or {}
    judge = pr.get("judge", {})
    attempt = code.strip()[:2000] or "（尚未填写）"
    if judge.get("mode") == "choice":
        opts = judge.get("options", [])
        selected = opts[choice] if type(choice) is int and 0 <= choice < len(opts) else "（尚未选择）"
        attempt = f"已选：{selected}"
    previous = st.get("qa", {}).get(problem_id, [])[-4:]
    history = "\n".join(f"学习者：{x['q']}\n老师：{x['a']}" for x in previous) or "（暂无）"
    prompt = PRACTICE_ASK_PROMPT.format(
        title=point.get("title", ""), goal=point.get("goal", ""), task=pr["task"],
        attempt=attempt, history=history, question=q,
    )
    sources = []
    try:
        found = await kb.search(pack_id, f"{point.get('title', '')} {point.get('goal', '')} {q}", top_k=2)
        sources = found.get("sources", [])[:2]
    except Exception:
        pass
    context = "\n\n".join(
        f"【{s.get('title', '官方资料')}】\n{s.get('text', '')}" for s in sources
    )
    answer = await llm.chat(
        [{"role": "system", "content": teach.ASK_SYSTEM + teach.ASK_TASK_EXTRA},
         {"role": "user", "content": prompt + ("\n\n官方资料摘录：\n" + context if context else "")}],
        temperature=0.3,
        max_tokens=400,
    )
    item = {"q": q, "a": answer.strip()}
    qa = st.setdefault("qa", {}).setdefault(problem_id, [])
    qa.append(item)
    st["qa"][problem_id] = qa[-8:]
    _save(st)
    return {"ok": True, "answer": item["a"], "qa": st["qa"][problem_id],
            "sources": sources}


def overview() -> dict:
    st = _load()
    dues = due_list()
    idx = _points_index()
    packs_out = []
    for pid, meta in packs.PACKS.items():
        tree = packs.load_tree(pid)
        if not tree:
            continue
        pts = teach.flatten(tree)
        learned = teach.progress(pid)["done"]
        registered = [e for e in st["sched"].values() if e["pack_id"] == pid]
        packs_out.append({"id": pid, "name": meta["name"], "total": len(pts),
                          "learned": len(learned), "registered": len(registered),
                          "due": sum(1 for d in dues if d["pack_id"] == pid),
                          "wrong": sum(1 for w in st["wrong"] if w["pack_id"] == pid),
                          "submitted": (st.get("submitted_by_pack") or {}).get(pid, 0)})
    plan = _weekly_plan(st)
    weekly = _weekly_info(plan)
    # 还有名额、也还有可派的点，才算「本周还能继续做」；一个点都没学完时不算完成。
    weekly["can_assign"] = (len(plan["items"]) < plan["capacity"]
                            and bool(_weekly_candidates(st, plan, idx)))
    weekly["empty"] = not st["sched"]
    weekly["complete"] = (not any(not i.get("done") for i in plan["items"])
                          and not weekly["can_assign"] and not weekly["empty"])
    manuals = {}
    for pid, batch in (st.get("manual") or {}).items():
        if packs.load_tree(pid):
            manuals[pid] = _manual_info(batch)
    return {"due": dues, "due_count": len(dues), "wrong_count": len(st["wrong"]),
            "review_total": len(st["sched"]),
            "submitted": st.get("submitted", 0), "passed": st.get("passed", 0),
            "packs": packs_out, "mode": mode(), "weekly": weekly, "manual": manuals}