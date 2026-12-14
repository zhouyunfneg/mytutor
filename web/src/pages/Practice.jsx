import { useCallback, useEffect, useRef, useState } from 'react';
import CodePanel from '../components/CodePanel.jsx';
import Rich from '../components/Rich.jsx';
import SegTabs from '../components/SegTabs.jsx';
import { api } from '../api.js';
import { StudyTimerBadge, useStudyTimer } from '../StudyTimer.jsx';
import { useIsMobile } from '../useIsMobile.js';

const LOCK_LANG = { python: 'python', javascript: 'javascript', typescript: 'typescript', 'html-css': 'html', c: 'c', cpp: 'cpp', csharp: 'csharp', rust: 'rust', go: 'go' };

const Pencil = () => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
    <path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
  </svg>
);
const ChevronLeft = () => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M15 18l-6-6 6-6" />
  </svg>
);

const fmtDue = (d) => {
  const [, m, dd] = d.split('-');
  return `${Number(m)}月${Number(dd)}日`;
};

function Stat({ n, label, tone }) {
  return (
    <div className="flex-1 text-center border border-line rounded-lg bg-card/50 py-1.5">
      <div className={`font-mono text-base font-bold leading-none ${tone || 'text-ink'}`}>{n}</div>
      <div className="text-[10px] text-ink-faint mt-1">{label}</div>
    </div>
  );
}

export default function Practice() {
  const [ov, setOv] = useState(null);
  const [wrong, setWrong] = useState([]);
  const [cur, setCur] = useState(null);
  const [verdict, setVerdict] = useState(null);
  const [hintOnly, setHintOnly] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(null);
  const [mirror, setMirror] = useState({ lang: 'python', code: '' });
  const [inject, setInject] = useState(null);
  const [picked, setPicked] = useState(null);
  const [qa, setQa] = useState([]);
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [pendingQ, setPendingQ] = useState(null);
  const [askErr, setAskErr] = useState(null);
  const qaEndRef = useRef(null);
  const questionRef = useRef(null);
  const isMobile = useIsMobile();
  const [mTab, setMTab] = useState('problem');
  const [manualPack, setManualPack] = useState(null);
  const [manualRange, setManualRange] = useState('yesterday');
  const [manualBusy, setManualBusy] = useState(false);
  const [manualErr, setManualErr] = useState(null);
  const [manualEditing, setManualEditing] = useState(false);
  const [appealOpen, setAppealOpen] = useState(false);
  const [appealReason, setAppealReason] = useState('');
  const [appealBusy, setAppealBusy] = useState(false);
  const [appealErr, setAppealErr] = useState(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiErr, setAiErr] = useState(null);
  const [aiNote, setAiNote] = useState(null);
  const { reportContext } = useStudyTimer();

  useEffect(() => {
    reportContext({
      kind: 'practice', pack_id: cur?.pack_id || '',
      pack_name: ov?.packs?.find((p) => p.id === cur?.pack_id)?.name || cur?.pack_id || '',
      point_id: cur?.point?.id || '', title: cur?.point?.title || '',
    });
    return () => reportContext(null);
  }, [cur?.pack_id, cur?.point?.id, cur?.point?.title, ov?.packs, reportContext]);

  const refreshOv = useCallback(async () => {
    try {
      setOv(await api.get('/api/practice/overview'));
    } catch {
      setOv(null);
    }
    window.dispatchEvent(new Event('mytutor:practice'));
  }, []);

  const refreshWrong = useCallback(async () => {
    try {
      setWrong(await api.get('/api/practice/wrong'));
    } catch {
      setWrong([]);
    }
  }, []);

  useEffect(() => {
    refreshOv();
    refreshWrong();
  }, [refreshOv, refreshWrong]);

  useEffect(() => {
    if (qa.length || pendingQ) qaEndRef.current?.scrollIntoView({ block: 'nearest' });
  }, [qa.length, pendingQ]);

  const askTeacher = async () => {
    const q = question.trim();
    if (!q || asking || !cur) return;
    setAsking(true);
    setAskErr(null);
    setPendingQ(q);
    setQuestion('');
    try {
      const r = await api.post('/api/practice/ask', {
        pack_id: cur.pack_id, problem_id: cur.problem.id, question: q,
        code: isChoice ? '' : mirror.code, choice: isChoice ? picked : null,
      });
      if (r && r.ok === false) setAskErr(r.error);
      else setQa(r.qa || (r.answer ? [{ q, a: r.answer }] : []));
    } catch (e) {
      setAskErr(String(e.message || e));
      setQuestion(q);
    } finally {
      setAsking(false);
      setPendingQ(null);
    }
  };

  const openProblem = (r) => {
    setCur(r);
    setVerdict(null);
    setHintOnly(null);
    setErr(null);
    setPicked(null);
    setQa(r.qa || []);
    setQuestion('');
    setAskErr(null);
    setPendingQ(null);
    setMTab('problem');
    setAppealOpen(false);
    setAppealReason('');
    setAppealErr(null);
    setAiErr(null);
    setAiNote(null);
    if (r.problem?.starter) {
      setInject({ lang: LOCK_LANG[r.pack_id] || 'python', code: r.problem.starter, n: Date.now() });
    }
  };

  const next = async (m, opts = {}) => {
    setBusy('next');
    setErr(null);
    try {
      const r = await api.post('/api/practice/next', { mode: m, force_new: false, ...opts });
      if (r && r.ok === false) setErr(r.error);
      else openProblem(r);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(null);
    }
  };

  // 手动生成：选语言 + 时间范围，抽 5 个已学点，后端立刻出第一题
  const generateManual = async () => {
    if (!manualActive) return;
    setManualBusy(true);
    setManualErr(null);
    try {
      const r = await api.post('/api/practice/manual', { pack_id: manualActive, range: manualRange });
      if (r && r.ok === false) setManualErr(r.error);
      else {
        setManualEditing(false);
        openProblem(r);
        refreshOv();
        refreshWrong();
      }
    } catch (e) {
      setManualErr(String(e.message || e));
    } finally {
      setManualBusy(false);
    }
  };

  const submit = async () => {
    if (!cur) return;
    setBusy('submit');
    setHintOnly(null);
    setAppealOpen(false);
    setAppealErr(null);
    setAiErr(null);
    setAiNote(null);
    try {
      const r = await api.post('/api/practice/submit', {
        pack_id: cur.pack_id, problem_id: cur.problem.id,
        code: cur.problem.judge?.mode === 'choice' ? '' : mirror.code,
        choice: cur.problem.judge?.mode === 'choice' ? picked : null,
        wrong_id: cur.wrong_id || null,
        mode: cur.mode || null,
      });
      if (r && r.ok === false) setErr(r.error);
      else {
        setVerdict(r);
        if (r.manual) setCur((c) => (c ? { ...c, manual: r.manual } : c));
        refreshWrong();
        refreshOv();
      }
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(null);
    }
  };

  const askHint = async () => {
    if (!cur) return;
    setBusy('hint');
    try {
      const r = await api.post('/api/practice/hint', {
        pack_id: cur.pack_id, problem_id: cur.problem.id,
        code: cur.problem.judge?.mode === 'choice' ? '' : mirror.code,
        choice: cur.problem.judge?.mode === 'choice' ? picked : null,
      });
      if (r && r.ok === false) setErr(r.error);
      else setHintOnly(r.hint);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(null);
    }
  };

  // 判题有误兜底：确认后按做对记账，清掉错题并记录人工判定
  const submitAppeal = async () => {
    if (!cur || appealBusy) return;
    const choiceMode = cur.problem?.judge?.mode === 'choice';
    setAppealBusy(true);
    setAppealErr(null);
    try {
      const r = await api.post('/api/practice/appeal', {
        pack_id: cur.pack_id, problem_id: cur.problem.id,
        code: choiceMode ? '' : mirror.code,
        choice: choiceMode ? picked : null,
        reason: appealReason.trim(), mode: cur.mode || null,
      });
      if (r && r.ok === false) setAppealErr(r.error);
      else {
        setVerdict({ ...r, pass: true, appeal: true });
        if (r.manual) setCur((c) => (c ? { ...c, manual: r.manual } : c));
        if (r.weekly) setCur((c) => (c ? { ...c, weekly: { ...(c.weekly || {}), ...r.weekly } } : c));
        setAppealOpen(false);
        setAppealReason('');
        refreshWrong();
        refreshOv();
      }
    } catch (e) {
      setAppealErr(String(e.message || e));
    } finally {
      setAppealBusy(false);
    }
  };

  // AI 复核：程序判错后，让模型综合题面、答案与判题标准判断是否其实正确
  const askAIReview = async () => {
    if (!cur || aiBusy) return;
    const choiceMode = cur.problem?.judge?.mode === 'choice';
    setAiBusy(true);
    setAiErr(null);
    setAiNote(null);
    try {
      const r = await api.post('/api/practice/review', {
        pack_id: cur.pack_id, problem_id: cur.problem.id,
        code: choiceMode ? '' : mirror.code,
        choice: choiceMode ? picked : null,
        mode: cur.mode || null,
        output: verdict?.output || '',
        hint: verdict?.hint || '',
      });
      if (r && r.ok === false) setAiErr(r.error);
      else if (r.correct) {
        setVerdict({ ...r, pass: true, ai_review: r.ai_review });
        if (r.manual) setCur((c) => (c ? { ...c, manual: r.manual } : c));
        if (r.weekly) setCur((c) => (c ? { ...c, weekly: { ...(c.weekly || {}), ...r.weekly } } : c));
        refreshWrong();
        refreshOv();
      } else {
        setAiNote(r.ai_review?.reason || 'AI 复核认为还不对，再检查一下题意。');
      }
    } catch (e) {
      setAiErr(String(e.message || e));
    } finally {
      setAiBusy(false);
    }
  };

  const removeWrong = async (id) => {
    if (!window.confirm('从错题本移除这条？（排期不受影响）')) return;
    await api.del(`/api/practice/wrong/${id}`);
    refreshWrong();
    refreshOv();
    if (cur?.wrong_id === id) setCur(null);
  };

  const lockLang = cur ? LOCK_LANG[cur.pack_id] || null : null;
  const isChoice = cur?.problem?.judge?.mode === 'choice';
  const packName = (id) => ov?.packs?.find((p) => p.id === id)?.name || id;

  const weeklyMode = ov?.mode === 'weekly';
  const weekly = ov?.weekly;
  const weeklyItems = weekly?.items || [];
  const weeklyLeft = Math.max(0, (weekly?.capacity ?? 12) - (weekly?.assigned ?? 0));

  // 手动生成练习：按语言各存一组，独立于每周/每日排期
  const manualMap = ov?.manual || {};
  const manualCandidates = (ov?.packs || []).filter((p) => p.learned > 0);
  const manualActive = manualPack || cur?.pack_id || manualCandidates[0]?.id || null;
  const manualBatch = manualActive ? manualMap[manualActive] : null;
  const manualRangeLabel = { yesterday: '昨天', '3d': '近3天', '7d': '近7天', all: '全部已学' };

  const stats = weeklyMode ? (
    <>
      <Stat n={weekly ? `${weekly.done}/${weekly.capacity}` : '…'} label="本周综合练习" tone="text-pine" />
      <Stat n={ov?.submitted ?? '…'} label="总练习" tone="text-pine" />
    </>
  ) : (
    <>
      <Stat n={ov?.due_count ?? '…'} label="待复习" tone={ov?.due_count > 0 ? 'text-cinnabar' : undefined} />
      <Stat n={ov?.review_total ?? '…'} label="总复习数量" tone="text-pine" />
    </>
  );

  const wrongBlock = (p) => p.wrongItems.map((w) => {
    const active = cur?.wrong_id === w.id;
    return (
      <div key={w.id} className={`border rounded-lg px-3 py-2.5 transition-all ${active
        ? 'border-cinnabar bg-cinnabar/10 ring-2 ring-cinnabar/20'
        : 'border-cinnabar/25 bg-cinnabar/5 hover:border-cinnabar/60'}`}>
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-xs font-medium truncate text-ink">{w.title}</span>
          <span className="text-[10px] text-cinnabar-deep whitespace-nowrap">错 {w.count} 次</span>
        </div>
        {w.cause && <p className="text-[10px] text-ink-soft mt-1 leading-snug">错因：{w.cause}</p>}
        <div className="flex gap-3 mt-2">
          <button className="text-[11px] font-medium text-cinnabar-deep hover:underline" onClick={() => next('wrong', { wrong_id: w.id })}>重练 →</button>
          <button className="text-[11px] text-ink-faint hover:text-cinnabar-deep" onClick={() => removeWrong(w.id)}>移除</button>
        </div>
      </div>
    );
  });

  const groups = (ov?.packs || []).map((p) => ({
    ...p,
    dueItems: (ov?.due || []).filter((d) => d.pack_id === p.id),
    weekItems: weeklyItems.filter((i) => i.pack_id === p.id),
    wrongItems: wrong.filter((w) => w.pack_id === p.id),
  })).filter((p) => (weeklyMode
    ? p.weekItems.length > 0 || p.wrongItems.length > 0
    : p.registered > 0 || p.wrongItems.length > 0));

  const weeklyHead = (
    <div className="shrink-0 border border-line rounded-xl bg-card/35 px-3 py-2.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs font-semibold text-ink">本周综合练习</span>
        <span className="text-[10px] font-mono text-ink-faint">{weekly?.done ?? 0}/{weekly?.capacity ?? 12}</span>
      </div>
      <p className="text-[10px] text-ink-faint mt-1 leading-relaxed">
        {weekly?.empty
          ? '还没有学完的知识点，先去学习页学一个点。'
          : weekly?.complete
            ? '本周已经全部做完，下周再来。'
            : `本周新学的点优先，不足再补最久没复习的旧点。已派 ${weekly?.assigned ?? 0} 题，还能再派 ${weeklyLeft} 题。`}
      </p>
      {!weekly?.complete && !weekly?.empty && (
        <button className="btn-seal text-xs px-3 py-1.5 mt-2 w-full" disabled={busy === 'next'} onClick={() => next('weekly')}>
          {busy === 'next' ? '出题中…' : weekly?.assigned ? '继续本周练习 →' : '开始本周练习 →'}
        </button>
      )}
    </div>
  );

  const manualCard = (
    <div data-testid="manual-card" className="shrink-0 border border-pine/30 rounded-xl bg-pine/5 px-3 py-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-pine-deep">
          <span className="w-1.5 h-1.5 rounded-full bg-pine" aria-hidden="true" />
          手动练习
        </span>
        <span className="text-[10px] text-ink-faint">
          {manualBatch
            ? `${manualRangeLabel[manualBatch.range] || ''} · ${manualBatch.done}/${manualBatch.total}`
            : '不影响排期'}
        </span>
      </div>

      {manualCandidates.length === 0 ? (
        <p className="text-[11px] text-ink-faint mt-2 leading-relaxed">还没有学完的知识点，先去学习页学一个点。</p>
      ) : (!manualBatch || manualEditing) ? (
        <>
          <p className="text-[10px] text-ink-faint mt-1.5 leading-relaxed">
            从学过的点里抽最多 5 个，每门语言各一组。
          </p>
          <div className="flex flex-col gap-1.5 mt-2">
            {manualCandidates.length > 1 && (
              <select
                className="field w-full text-xs py-1.5"
                value={manualActive || ''}
                onChange={(e) => {
                  const pid = e.target.value;
                  setManualPack(pid);
                  if (manualMap[pid]?.range) setManualRange(manualMap[pid].range);
                }}
                aria-label="选择语言"
              >
                {manualCandidates.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            )}
            <div className="flex items-center gap-1.5">
              <select
                data-testid="manual-range"
                className="field flex-1 min-w-0 text-xs py-1.5"
                value={manualRange}
                onChange={(e) => setManualRange(e.target.value)}
                aria-label="选择范围"
              >
                {Object.entries({ yesterday: '昨天', '3d': '近3天', '7d': '近7天', all: '全部已学' }).map(([id, label]) => (
                  <option key={id} value={id}>{label}</option>
                ))}
              </select>
              <button
                data-testid="manual-generate"
                className="btn-seal shrink-0 text-xs px-3 min-h-[34px]"
                disabled={manualBusy || busy === 'next'}
                onClick={generateManual}
              >
                {manualBusy ? '生成中…' : manualBatch ? '重新生成' : '生成'}
              </button>
            </div>
          </div>
          {manualErr && <p className="text-[10px] text-cinnabar mt-1.5 leading-snug">{manualErr}</p>}
          {manualBatch && (
            <button className="text-[10px] text-ink-faint hover:text-pine mt-2" onClick={() => setManualEditing(false)}>
              取消
            </button>
          )}
        </>
      ) : (
        <>
          <div className="mt-2 flex flex-col gap-0.5">
            {manualBatch.items.map((it) => {
              const active = cur?.mode === 'manual' && cur?.pack_id === manualActive && cur?.point?.id === it.point_id;
              const mark = !it.done ? '○' : it.result === 'fail' ? '×' : '✓';
              const state = !it.done ? '待做' : it.result === 'fail' ? '做错' : '已练';
              return (
                <button
                  key={it.point_id}
                  type="button"
                  className={`practice-queue-item w-full text-left flex items-center gap-2 rounded-md px-1.5 py-1.5 transition-colors ${active
                    ? 'bg-pine/15 text-ink'
                    : 'hover:bg-card/70'}`}
                  onClick={() => next('manual', { pack_id: manualActive, point_id: it.point_id })}
                >
                  <span className={`w-3 shrink-0 text-center text-[11px] ${mark === '✓' ? 'text-pine' : mark === '×' ? 'text-cinnabar-deep' : 'text-ink-faint'}`}>
                    {mark}
                  </span>
                  <span className="flex-1 min-w-0 truncate text-[11px] text-ink">{it.title}</span>
                  <span className={`shrink-0 text-[10px] ${state === '做错' ? 'text-cinnabar-deep' : state === '已练' ? 'text-ink-faint' : 'text-pine'}`}>
                    {state}
                  </span>
                </button>
              );
            })}
          </div>
          <button
            className="text-[10px] text-ink-faint hover:text-pine mt-1.5"
            onClick={() => {
              setManualRange(manualBatch.range || manualRange);
              setManualEditing(true);
            }}
          >
            换一组
          </button>
        </>
      )}
    </div>
  );

  const queue = (
    <>
      {manualCard}
      {weeklyMode && weeklyHead}
      {groups.map((p) => (
    <section key={p.id} className="shrink-0 border border-line rounded-xl bg-card/35 overflow-hidden">
      <div className="px-3 py-2 bg-paper-deep/60 border-b border-line/60 flex items-center gap-2">
        <span className="text-xs font-semibold text-ink flex-1">{p.name}</span>
      </div>
      <div className="p-1.5 flex flex-col gap-1.5">
        {weeklyMode ? p.weekItems.map((it, idx) => {
          const active = cur?.mode === 'weekly' && cur?.pack_id === it.pack_id && cur?.point?.id === it.point_id;
          const state = !it.done ? { text: '待做', cls: 'text-pine' }
            : it.result === 'fail' ? { text: '做错 · 已进错题本', cls: 'text-cinnabar-deep' }
              : { text: '已完成', cls: 'text-ink-faint' };
          return (
            <button
              key={`${it.pack_id}:${it.point_id}`}
              className={`practice-queue-item w-full text-left border rounded-lg px-3 py-2.5 transition-all ${active
                ? 'border-pine bg-pine/15 ring-2 ring-pine/25 shadow-sm'
                : 'border-line bg-card/60 hover:border-pine/60 hover:bg-pine/5'} ${active ? 'is-active' : ''}`}
              onClick={() => next('weekly', { pack_id: it.pack_id, point_id: it.point_id })}
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-xs font-medium truncate text-ink">{it.title}</span>
                <span className={`text-[10px] whitespace-nowrap ${state.cls}`}>{state.text}</span>
              </div>
              <div className="text-[10px] text-ink-faint mt-1">本周第 {idx + 1} 题</div>
            </button>
          );
        }) : p.dueItems.map((d) => {
          const active = cur?.pack_id === d.pack_id && cur?.point?.id === d.point_id && cur?.mode === 'due';
          return (
            <button
              key={`${d.pack_id}:${d.point_id}`}
              className={`practice-queue-item w-full text-left border rounded-lg px-3 py-2.5 transition-all ${active
                ? 'border-pine bg-pine/15 ring-2 ring-pine/25 shadow-sm'
                : 'border-line bg-card/60 hover:border-pine/60 hover:bg-pine/5'} ${active ? 'is-active' : ''}`}
              onClick={() => next('due', { pack_id: d.pack_id, point_id: d.point_id })}
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-xs font-medium truncate text-ink">{d.title}</span>
                <span className={`text-[10px] whitespace-nowrap ${d.overdue > 0 ? 'text-cinnabar-deep' : 'text-pine'}`}>
                  {d.overdue > 0 ? `逾期 ${d.overdue} 天` : '今天到期'}
                </span>
              </div>
              <div className="text-[10px] text-ink-faint mt-1">第 {d.reps + 1} 次复习 · 间隔 {d.interval} 天</div>
            </button>
          );
        })}
        {wrongBlock(p)}
        {!weeklyMode && p.dueItems.length === 0 && p.wrongItems.length === 0 && (
          <p className="text-[11px] text-ink-faint px-2 py-2">今天没有待复习，错题也清空了。</p>
        )}
        {weeklyMode && p.weekItems.length === 0 && p.wrongItems.length === 0 && (
          <p className="text-[11px] text-ink-faint px-2 py-2">这门语言本周还没派题。</p>
        )}
      </div>
    </section>
      ))}
      {groups.length === 0 && !weeklyMode && (
        <p className="text-[11px] text-ink-faint leading-relaxed mt-1">
          学完知识点后会自动登记复习。第二天开始，按 1→3→7→15→30 天安排巩固；也可以在上面手动生成练习。
        </p>
      )}
    </>
  );

  const problemBody = !cur ? (
    <div className="flex-1 grid place-items-center">
      <div className="text-center max-w-sm">
        <div className="seal w-14 h-14 mx-auto flex items-center justify-center text-2xl font-bold mb-5">练</div>
        <h3 className="font-display text-xl font-bold mb-3">
          {weeklyMode ? '一周一次，把学过的点过一遍' : '按课程复习，不再反复做同一题'}
        </h3>
        <p className="text-sm text-ink-soft leading-relaxed">
          {weeklyMode
            ? '每周最多 12 道，一题一个知识点：本周新学的优先，不足再补最久没复习的旧点。做错进错题本，下周还会再出现。判题只给提示，不给答案。'
            : '做对后按 1→3→7→15→30 天排期，做错明天重来。每天优先取当天没做过的题；题库不足才补新题，同一天不会反复生成。判题只给提示，不给答案。'}
        </p>
        <p className="text-xs text-ink-faint mt-4">
          {weeklyMode ? '点左栏「开始本周练习」即可；也可以手动生成练习，想换节奏去「我的」页。' : '左栏可手动生成练习，或按课程选择待复习或错题。'}
        </p>
      </div>
    </div>
  ) : (
    <>
      <div className="text-[11px] text-ink-faint mb-1.5">
        {packName(cur.pack_id)} · {cur.point?.title}
        {cur.mode === 'wrong' && <span className="text-cinnabar-deep ml-2">错题重练 · 错 {cur.count} 次</span>}
        {cur.mode === 'due' && <span className="text-pine ml-2">待复习</span>}
        {cur.mode === 'weekly' && (
          <span className="text-pine ml-2">
            本周综合练习{cur.weekly ? ` · 第 ${cur.weekly.index}/${cur.weekly.capacity} 题` : ''}
          </span>
        )}
        {cur.mode === 'manual' && (
          <span className="text-pine ml-2">
            手动练习{cur.manual ? ` · 已完成 ${cur.manual.done}/${cur.manual.total}` : ''}
          </span>
        )}
      </div>
      <h2 className="font-display text-base font-bold leading-snug mb-3 whitespace-pre-wrap">{cur.problem.task}</h2>
      {cur.problem.source && (
        <div className="text-[10px] text-ink-faint mb-3">
          精选练习 · <a className="text-pine hover:underline" href={cur.problem.source_url} target="_blank" rel="noreferrer">{cur.problem.source}</a>
        </div>
      )}
      {cur.mode === 'wrong' && cur.cause && (
        <div className="text-xs text-ink-soft bg-paper-deep/60 border border-line rounded-lg px-3 py-2 mb-3">上次错因：{cur.cause}</div>
      )}

      {isChoice && (
        <div className="flex flex-col gap-2 mb-4">
          {cur.problem.judge.options.map((opt, i) => {
            const sel = picked === i;
            return (
              <button
                key={i}
                type="button"
                aria-pressed={sel}
                onClick={() => setPicked(i)}
                className={`choice-option text-left flex items-start gap-3 px-4 py-3 rounded-xl border-2 transition-all ${sel
                  ? 'border-pine bg-pine/15 ring-2 ring-pine/20 shadow-sm is-selected'
                  : 'border-line bg-card/60 hover:border-pine/50 hover:bg-pine/5'}`}
              >
                <span className={`shrink-0 w-6 h-6 rounded-full grid place-items-center text-[11px] font-mono font-bold ${sel
                  ? 'bg-pine text-white' : 'bg-paper-deep text-ink-soft border border-line/70'}`}>{String.fromCharCode(65 + i)}</span>
                <span className="flex-1 text-[13px] leading-6 text-ink">{opt}</span>
              </button>
            );
          })}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 mb-4">
        <button className="btn-seal text-xs px-4 py-1.5" disabled={busy === 'submit' || (isChoice && picked === null)} onClick={submit}>
          {busy === 'submit' ? '判题中…' : '提交判题'}
        </button>
        <button className="btn-ghost text-xs px-3 py-1.5" disabled={busy === 'hint'} onClick={askHint}>{busy === 'hint' ? '…' : '要提示'}</button>
        {!isChoice && cur.problem.starter && (
          <button className="btn-ghost text-xs px-3 py-1.5" onClick={() => setInject({ lang: lockLang || 'python', code: cur.problem.starter, n: Date.now() })}>载入起始代码</button>
        )}
        {cur.mode !== 'wrong' && (
          <button className="btn-ghost text-xs px-3 py-1.5" disabled={busy === 'next'} onClick={() => (cur.mode === 'weekly'
            ? next('weekly', { pack_id: cur.pack_id, point_id: cur.point.id, force_new: true })
            : cur.mode === 'manual'
              ? next('manual', { pack_id: cur.pack_id, point_id: cur.point.id, force_new: true })
              : next('point', { pack_id: cur.pack_id, point_id: cur.point.id, force_new: true }))}>
            {busy === 'next' ? '出题中…' : '换一题'}
          </button>
        )}
      </div>

      {verdict?.pass && (
        <div className="border border-pine/40 bg-pine/5 rounded-lg px-3 py-2.5 mb-3 fade-up">
          <div className="text-sm text-pine font-medium">
            {verdict.ai_review ? 'AI 复核通过 ✓' : verdict.appeal ? '已标记为通过 ✓' : '做对了 ✓'}
          </div>
          <div className="text-[11px] text-ink-soft mt-1">
            {verdict.ai_review
              ? `AI 复核通过 · ${verdict.ai_review.reason || '已记录本次复核'}`
              : verdict.appeal
                ? '已按你的确认标记为通过 · 已记录本次人工判定'
                : cur.mode === 'manual'
                  ? `手动练习完成 ${verdict.manual?.done ?? 1}/${verdict.manual?.total ?? 5} 个点 · 不影响复习排期`
                  : cur.mode === 'weekly'
                    ? `本周已完成 ${verdict.weekly?.done ?? 1}/${verdict.weekly?.capacity ?? 12} 题`
                    : `第 ${verdict.sched?.reps ?? 1} 次做对 · 下次复习 ${verdict.sched?.interval ?? 1} 天后（${verdict.sched?.due ? fmtDue(verdict.sched.due) : '—'}）`}
            {verdict.wrong_removed && <span className="text-pine ml-2">· 已从错题本消除</span>}
          </div>
          <div className="flex flex-wrap items-center gap-2 mt-2">
            <button className="btn-ink text-xs px-4 py-1.5" disabled={busy === 'next'} onClick={() => (cur.mode === 'weekly'
              ? next('weekly', { pack_id: cur.pack_id, point_id: cur.point.id, force_new: true, variant_of: cur.problem.task })
              : cur.mode === 'manual'
                ? next('manual', { pack_id: cur.pack_id, point_id: cur.point.id, force_new: true, variant_of: cur.problem.task })
                : next('point', { pack_id: cur.pack_id, point_id: cur.point.id, force_new: true, variant_of: cur.problem.task }))}>
              {busy === 'next' ? '变形中…' : '再练一题 →'}
            </button>
            <button
              className="btn-ghost text-xs px-4 py-1.5 !border-pine/55 !text-pine-deep hover:!border-pine hover:!bg-pine/10 hover:!text-pine-deep"
              disabled={busy === 'next'
                || (cur.mode === 'weekly' && !!verdict.weekly && verdict.weekly.done >= verdict.weekly.capacity)
                || (cur.mode === 'manual' && !!verdict.manual && verdict.manual.done >= verdict.manual.total)}
              onClick={() => (cur.mode === 'weekly'
                ? next('weekly')
                : cur.mode === 'manual' ? next('manual', { pack_id: cur.pack_id }) : next('due', { pack_id: cur.pack_id }))}
            >
              {busy === 'next' ? '出题中…'
                : cur.mode === 'weekly' && verdict.weekly && verdict.weekly.done >= verdict.weekly.capacity
                  ? '本周已做完'
                  : cur.mode === 'manual' && verdict.manual && verdict.manual.done >= verdict.manual.total
                    ? '本组已做完' : '下一题 →'}
            </button>
          </div>
        </div>
      )}
      {verdict && !verdict.pass && (
        <div className="border border-cinnabar/40 bg-cinnabar/5 rounded-lg px-3 py-2.5 mb-3 fade-up">
          <div className="text-sm text-cinnabar font-medium">{isChoice ? '还不对，再想想重新选' : '还不对，改改再提交'}</div>
          <p className="text-xs text-ink-soft mt-1 leading-relaxed">{verdict.hint}</p>
          <div className="text-[10px] text-ink-faint mt-1.5">
            已记入错题本{verdict.cause ? ` · 错因：${verdict.cause}` : ''}
            {cur.mode === 'weekly'
              ? ' · 下周综合练习会再出现这一题'
              : cur.mode === 'manual' ? ' · 不影响每周/每日排期' : ' · 复习排期归零，明天重来'}
          </div>
          <div className="mt-2">
            {!appealOpen && (
              <>
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    className="text-[10px] text-ink-faint hover:text-pine transition-colors"
                    disabled={aiBusy}
                    onClick={askAIReview}
                  >
                    {aiBusy ? 'AI 复核中…' : '让 AI 复核'}
                  </button>
                  <button
                    type="button"
                    className="text-[10px] text-ink-faint hover:text-cinnabar transition-colors"
                    onClick={() => { setAppealOpen(true); setAppealErr(null); }}
                  >
                    判题有误？
                  </button>
                </div>
                <p className="text-[10px] text-ink-faint mt-1 leading-relaxed">
                  AI 会同时看题面、你的答案和判题标准；只判断对错，不直接给答案。
                </p>
                {aiErr && <p className="text-[10px] text-cinnabar mt-1">{aiErr}</p>}
                {aiNote && <p className="text-[10px] text-cinnabar mt-1">AI 复核认为还不对：{aiNote}</p>}
              </>
            )}
            {appealOpen && (
              <div className="border-t border-line/60 pt-2">
                <p className="text-[10px] text-ink-faint leading-relaxed">
                  如果确认代码符合题意，可标记为通过；会记录这次人工判定，并清掉错题。
                </p>
                <textarea
                  className="field w-full mt-1.5 text-xs"
                  rows={2}
                  placeholder="说明哪里判错了（可选）"
                  value={appealReason}
                  onChange={(e) => setAppealReason(e.target.value)}
                />
                <div className="flex items-center gap-2 mt-1.5">
                  <button type="button" className="btn-seal text-[11px] px-3 py-1" disabled={appealBusy} onClick={submitAppeal}>
                    {appealBusy ? '处理中…' : '确认标记为通过'}
                  </button>
                  <button
                    type="button"
                    className="btn-ghost text-[11px] px-3 py-1"
                    onClick={() => { setAppealOpen(false); setAppealReason(''); setAppealErr(null); }}
                  >
                    取消
                  </button>
                </div>
                {appealErr && <p className="text-[10px] text-cinnabar mt-1">{appealErr}</p>}
              </div>
            )}
          </div>
        </div>
      )}
      {hintOnly && !verdict && (
        <div className="border border-line bg-paper-deep/50 rounded-lg px-3 py-2.5 mb-3 fade-up">
          <div className="text-[10px] text-ink-faint mb-1">提示（不判题、不记错）</div>
          <p className="text-xs text-ink-soft leading-relaxed">{hintOnly}</p>
        </div>
      )}
      {err && <div className="text-xs text-cinnabar bg-cinnabar/5 border border-cinnabar/30 rounded-lg px-3 py-2 mb-3">{err}</div>}

      {(qa.length > 0 || pendingQ) && (
        <section className="border-t border-line/70 pt-4 mt-5" aria-label="问老师">
          <div className="text-[11px] tracking-widest text-pine-deep mb-3">问老师 · 只讲思路，不直接给答案</div>
          <div className="flex flex-col gap-4">
            {qa.map((item, i) => (
              <div key={`${item.q}-${i}`} className="flex flex-col gap-3">
                <div className="self-end max-w-[88%] bg-paper-deep/70 border border-line/70 rounded-xl rounded-br-sm px-3.5 py-2 text-[13px] leading-6 text-ink whitespace-pre-wrap">{item.q}</div>
                <div className="self-start max-w-[96%] flex flex-col gap-1.5">
                  <span className="text-[11px] tracking-widest text-pine-deep">老师</span>
                  <div className="bg-card/70 border border-line/70 rounded-xl rounded-bl-sm px-4 py-3 shadow-sm"><Rich text={item.a} /></div>
                </div>
              </div>
            ))}
            {pendingQ && (
              <>
                <div className="self-end max-w-[88%] bg-paper-deep/70 border border-line/70 rounded-xl rounded-br-sm px-3.5 py-2 text-[13px] leading-6 text-ink whitespace-pre-wrap">{pendingQ}</div>
                <div className="self-start inline-flex items-center gap-2 text-[13px] text-ink-faint">
                  <span className="inline-block w-1.5 h-1.5 rounded-full bg-pine animate-pulse" />
                  老师思考中…
                </div>
              </>
            )}
            <div ref={qaEndRef} />
          </div>
        </section>
      )}
      <p className="mt-auto pt-3 text-[11px] text-ink-faint leading-relaxed">
        {isChoice ? '选一个答案再提交；提示只指方向，不点明正确选项。'
          : isMobile ? '切到「代码区」写答案，可先「运行」自测再提交。提示只指方向，答案要自己改出来。'
            : '在右侧代码区写答案，可先「运行」自测再提交。提示只指方向，答案要自己改出来。'}
      </p>
    </>
  );

  const teacherAsk = cur ? (
    <form className="shrink-0 border-t border-line/70 bg-card/75 px-3 py-3" onSubmit={(e) => { e.preventDefault(); askTeacher(); }}>
      {askErr && <div className="text-[11px] text-cinnabar mb-2">{askErr}</div>}
      <div className="flex items-end gap-2">
        <textarea
          ref={questionRef}
          rows={1}
          className="field flex-1 min-w-0 resize-none text-[13px] leading-6 max-h-28 overflow-y-auto"
          placeholder="这道题卡住了？问老师…"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              askTeacher();
            }
          }}
        />
        <button type="submit" className="btn-seal shrink-0 text-xs px-3.5 min-h-[38px]" disabled={!question.trim() || asking}>
          {asking ? '解答中…' : '问老师'}
        </button>
      </div>
      <p className="text-[10px] text-ink-faint mt-1.5">老师会结合本题解释概念和思路，不会替你写出答案。</p>
    </form>
  ) : null;

  const problem = !cur ? problemBody : (
    <>
      <div className="practice-scroll flex-1 min-h-0 overflow-y-auto px-1 py-1">{problemBody}</div>
      {teacherAsk}
    </>
  );

  // 桌面题面不套内层滚动：长题面与问答直接拉高页面；左队列、代码区各自独立滚动。
  const desktopProblem = !cur ? problemBody : (
    <>
      <div className="flex-1">{problemBody}</div>
      {teacherAsk}
    </>
  );

  const codeEl = <CodePanel lockLang={lockLang} inject={inject} onCodeChange={(lang, code) => setMirror({ lang, code })} />;

  if (isMobile) {
    return (
      <div className="flex flex-col h-full">
        <div className="shrink-0 px-3 pt-3 pb-2 border-b border-line/60 bg-paper-deep/40 flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <span className="text-ink-soft"><Pencil /></span><span className="font-display text-sm font-bold flex-1">练习</span><StudyTimerBadge />
          </div>
          <div className="flex gap-1.5">{stats}</div>
        </div>
        {cur ? (
          <div className="flex-1 min-h-0 flex flex-col">
            <div className="shrink-0 flex items-center gap-2 px-3 py-2">
              <button type="button" onClick={() => setCur(null)} className="btn-ghost shrink-0 text-xs px-3 min-h-[40px] inline-flex items-center gap-1"><ChevronLeft /> 队列</button>
              <div className="flex-1 min-w-0"><SegTabs tabs={[{ id: 'problem', label: '题目' }, { id: 'code', label: '代码区' }]} value={mTab} onChange={setMTab} /></div>
            </div>
            <div className="flex-1 min-h-0 relative">
              <div className="absolute inset-0 p-3" style={{ visibility: mTab === 'problem' ? 'visible' : 'hidden' }}><div className="paper-card h-full min-h-0 p-4 flex flex-col overflow-hidden">{problem}</div></div>
              <div className="absolute inset-0 p-3" style={{ visibility: mTab === 'code' ? 'visible' : 'hidden' }}>{codeEl}</div>
            </div>
          </div>
        ) : <div className="practice-scroll flex-1 min-h-0 overflow-y-auto px-3 py-3 flex flex-col gap-2">{queue}</div>}
      </div>
    );
  }

  return (
    <div className="practice-page h-full overflow-y-auto">
      <div className="flex min-h-full items-stretch gap-4 p-4">
        <div className="w-[300px] shrink-0 sticky top-4 self-start h-[calc(100vh-2rem)] paper-card fade-up flex flex-col overflow-hidden">
          <div className="shrink-0 flex items-center gap-2 px-4 pt-3.5 pb-2.5 border-b border-line/60">
            <span className="text-ink-soft"><Pencil /></span>
            <span className="font-display text-sm font-bold flex-1">练习</span>
            <StudyTimerBadge />
          </div>
          <div className="shrink-0 px-4 pt-3 flex gap-1.5">{stats}</div>
          <div className="practice-scroll flex-1 min-h-0 overflow-y-auto px-3 pb-3 pt-3 flex flex-col gap-2">{queue}</div>
        </div>
        <div className="flex-1 min-w-0 min-h-[calc(100vh-2rem)] paper-card p-5 flex flex-col fade-up" style={{ animationDelay: '0.06s' }}>{desktopProblem}</div>
        <div className="w-[44%] shrink-0 sticky top-4 self-start h-[calc(100vh-2rem)] fade-up" style={{ animationDelay: '0.12s' }}>{codeEl}</div>
      </div>
    </div>
  );
}
