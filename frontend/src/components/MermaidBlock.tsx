import { useEffect, useId, useState } from 'react';

type Mermaid = typeof import('mermaid').default;
let mermaidPromise: Promise<Mermaid> | null = null;
const loadMermaid = (): Promise<Mermaid> => (mermaidPromise ??= import('mermaid').then((m) => m.default));

function useDarkMode(): boolean {
  const [dark, setDark] = useState(
    () => document.querySelector('.app-root')?.classList.contains('dark') ?? true,
  );
  useEffect(() => {
    const root = document.querySelector('.app-root');
    if (!root) return;
    const obs = new MutationObserver(() => setDark(root.classList.contains('dark')));
    obs.observe(root, { attributes: true, attributeFilter: ['class'] });
    return () => obs.disconnect();
  }, []);
  return dark;
}

export function MermaidBlock({ code }: { code: string }) {
  const [svg, setSvg] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const dark = useDarkMode();
  const rawId = useId();
  const renderId = `mmd-${rawId.replace(/[^a-zA-Z0-9]/g, '')}`;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    loadMermaid()
      .then(async (mermaid) => {
        if (cancelled) return;
        const palette = getComputedStyle(document.documentElement);
        const color = (token: string) => palette.getPropertyValue(token).trim();
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          theme: 'base',
          themeVariables: {
            darkMode: dark,
            background: color('--surface'),
            primaryColor: color('--active-bg'),
            primaryTextColor: color('--ink'),
            primaryBorderColor: color('--accent'),
            lineColor: color('--ink-3'),
            secondaryColor: color('--rail'),
            tertiaryColor: color('--surface-2'),
            clusterBkg: color('--surface'),
            clusterBorder: color('--control-line'),
            titleColor: color('--ink'),
            edgeLabelBackground: color('--surface-2'),
            pie1: color('--chart-1'), pie2: color('--chart-2'), pie3: color('--chart-3'),
            pie4: color('--chart-4'), pie5: color('--chart-5'), pie6: color('--chart-6'),
          },
        });
        try {
          const { svg } = await mermaid.render(renderId, code);
          if (!cancelled) {
            setSvg(svg);
            setError('');
            setLoading(false);
          }
        } catch (e) {
          if (!cancelled) {
            setError(e instanceof Error ? e.message : String(e));
            setLoading(false);
          }
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : String(e));
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [code, dark, renderId]);

  if (loading && !svg) {
    return (
      <div className="mermaid-wrap mermaid-loading">
        <i className="bi bi-diagram-3" aria-hidden="true" /> Rendering diagram...
      </div>
    );
  }
  if (error) {
    return (
      <div className="code-block">
        <div className="code-header">
          <i className="bi bi-diagram-3" aria-hidden="true" />
          <span>mermaid</span>
          <span className="code-copy error-text">
            <i className="bi bi-exclamation-triangle" /> diagram failed to render
          </span>
        </div>
        <pre className="code-body">
          <code>{error}</code>
        </pre>
      </div>
    );
  }
  return (
    <div className="mermaid-wrap">
      <div dangerouslySetInnerHTML={{ __html: svg }} />
    </div>
  );
}
