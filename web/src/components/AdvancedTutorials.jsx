import { getAdvancedTutorial } from '../data/advancedTutorials.js';

const Chevron = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="m9 18 6-6-6-6" />
  </svg>
);

const ExternalLink = () => (
  <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
  </svg>
);

export default function AdvancedTutorials({ packId }) {
  const course = getAdvancedTutorial(packId);
  if (!course) return null;

  return (
    <section className="advanced-tutorial shrink-0" aria-labelledby={`advanced-${packId}`} data-testid="advanced-tutorials">
      <header className="advanced-tutorial-head">
        <div className="flex items-center gap-2 min-w-0">
          <span className="advanced-badge shrink-0">进阶</span>
          <span className="text-[10px] text-pine-deep font-medium truncate">{course.prerequisite}</span>
        </div>
        <h3 id={`advanced-${packId}`} className="font-display text-[15px] leading-6 font-bold mt-2 text-ink">
          {course.title}
        </h3>
        <p className="text-[11px] leading-[1.8] text-ink-soft mt-1.5">{course.summary}</p>
        <p className="text-[10px] text-pine-deep mt-2">{course.note}</p>
      </header>

      <div className="advanced-module-list">
        {course.modules.map((module, index) => (
          <details className="advanced-module" key={module.id} name={`advanced-${packId}`}>
            <summary className="advanced-module-summary">
              <span className="advanced-module-number" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
              <span className="flex-1 min-w-0">
                <span className="block font-display text-[13px] leading-5 font-bold text-ink">{module.title}</span>
                <span className="block text-[10px] leading-4 text-ink-faint mt-0.5">{module.focus}</span>
              </span>
              <span className="advanced-chevron shrink-0"><Chevron /></span>
            </summary>
            <div className="advanced-module-body">
              <h4 className="advanced-body-title">学完能做什么</h4>
              <ul className="advanced-outcomes">
                {module.outcomes.map((item) => <li key={item}>{item}</li>)}
              </ul>

              <div className="advanced-lesson-copy">
                {module.lesson.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}
              </div>

              <pre className="advanced-code" tabIndex={0} aria-label={`${module.title}示例`}><code>{module.code}</code></pre>

              <div className="advanced-practice">
                <h4 className="advanced-body-title">动手练习</h4>
                <p>{module.practice}</p>
              </div>

              {module.resources.length > 0 && (
                <div className="advanced-resources">
                  <h4 className="advanced-body-title">延伸阅读</h4>
                  <ul>
                    {module.resources.map((resource) => (
                      <li key={resource.url}>
                        <a href={resource.url} target="_blank" rel="noopener noreferrer">
                          <span>{resource.label}</span><ExternalLink />
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </details>
        ))}
      </div>

      <p className="advanced-source-note">{course.sourceNote || '原创导学 · 延伸阅读以 MDN 官方文档为主'}</p>
    </section>
  );
}
