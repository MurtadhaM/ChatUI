import type { Element } from 'hast';
import { FileCatalogContext, indexedFileLinks } from '../fileLinks';
import type { SourceItem } from '../types';
import { Children, cloneElement, isValidElement, useContext, useMemo, useState, type ReactElement, type ReactNode } from 'react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import hljs from 'highlight.js/lib/common';
import { MermaidBlock } from './MermaidBlock';
import { ChartBlock, type ChartSpec } from './ChartBlock';

/* ------------------------------------------------------------------ icons -- */
const LANG_ICONS: Record<string, string> = {
  python: 'bi-filetype-py',
  javascript: 'bi-filetype-js',
  typescript: 'bi-filetype-tsx',
  tsx: 'bi-filetype-tsx',
  jsx: 'bi-filetype-jsx',
  json: 'bi-filetype-json',
  yaml: 'bi-filetype-yml',
  yml: 'bi-filetype-yml',
  xml: 'bi-filetype-xml',
  html: 'bi-filetype-html',
  css: 'bi-filetype-css',
  sql: 'bi-filetype-sql',
  java: 'bi-filetype-java',
  cs: 'bi-filetype-cs',
  sh: 'bi-terminal',
  bash: 'bi-terminal',
  powershell: 'bi-terminal',
  md: 'bi-filetype-md',
  csv: 'bi-filetype-csv',
  dax: 'bi-bar-chart-line',
  mermaid: 'bi-diagram-3',
  chart: 'bi-bar-chart-line',
};

const CALLOUTS: Record<string, { icon: string; label: string; cls: string }> = {
  NOTE: { icon: 'bi-info-circle', label: 'Note', cls: 'note' },
  INFO: { icon: 'bi-info-circle', label: 'Info', cls: 'note' },
  TIP: { icon: 'bi-lightbulb', label: 'Tip', cls: 'tip' },
  IMPORTANT: { icon: 'bi-exclamation-circle', label: 'Important', cls: 'important' },
  WARNING: { icon: 'bi-exclamation-triangle', label: 'Warning', cls: 'warning' },
  CAUTION: { icon: 'bi-exclamation-octagon', label: 'Caution', cls: 'caution' },
};

/* -------------------------------------------------------------- code block -- */
function highlight(code: string, lang: string): string {
  try {
    if (lang && hljs.getLanguage(lang)) {
      return hljs.highlight(code, { language: lang, ignoreIllegals: true }).value;
    }
    return hljs.highlightAuto(code).value;
  } catch {
    return code.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      /* clipboard unavailable */
    }
  };
  return (
    <div className="code-block">
      <div className="code-header">
        <i className={`bi ${LANG_ICONS[lang] ?? 'bi-filetype-raw'}`} aria-hidden="true" />
        <span>{lang || 'text'}</span>
        <button className="code-copy" onClick={copy} aria-label="Copy code">
          <i className={`bi ${copied ? 'bi-clipboard-check' : 'bi-clipboard'}`} />
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="code-body">
        <code dangerouslySetInnerHTML={{ __html: highlight(code, lang) }} />
      </pre>
    </div>
  );
}

/* --------------------------------------------------------------- callouts -- */
function Callout({ kind, children }: { kind: string; children: ReactNode }) {
  const meta = CALLOUTS[kind] ?? CALLOUTS.NOTE;
  const arr = Children.toArray(children);
  const firstIndex = arr.findIndex(isValidElement);
  const first = arr[firstIndex] as ReactElement<{ children?: ReactNode }> | undefined;
  if (first) {
    const inner = Children.toArray(first.props.children);
    if (typeof inner[0] === 'string') {
      inner[0] = inner[0].replace(/^\s*\[!\w+\]\s*/, '');
      arr[firstIndex] = cloneElement(first, {}, ...inner);
    }
  }
  return (
    <div className={`callout callout-${meta.cls}`}>
      <div className="callout-title">
        <i className={`bi ${meta.icon}`} aria-hidden="true" />
        {meta.label}
      </div>
      <div className="callout-body">{arr}</div>
    </div>
  );
}

function blockquoteKind(node: Element | undefined) {
  const paragraph = node?.children.find(child => child.type === 'element' && child.tagName === 'p');
  const first = paragraph?.type === 'element' ? paragraph.children[0] : undefined;
  const match = first?.type === 'text' && /^\s*\[!(\w+)\]/.exec(first.value);
  const kind = match && match[1].toUpperCase();
  return kind && CALLOUTS[kind] ? kind : null;
}

/* -------------------------------------------------------------- renderers -- */
const components: Components = {
  pre: ({ children }) => {
    // fenced code block: pre > code.language-x (react-markdown v9)
    const arr = Children.toArray(children);
    const el = arr[0] as ReactElement<{ className?: string; children?: ReactNode }> | undefined;
    const cls = el?.props?.className ?? '';
    const lang = /language-([\w+-]+)/.exec(cls)?.[1]?.toLowerCase() ?? '';
    const code = String(el?.props?.children ?? '').replace(/\n$/, '');

    if (lang === 'mermaid') return <MermaidBlock code={code} />;
    if (lang === 'chart') {
      let spec: ChartSpec | null = null;
      let parseError = '';
      try {
        spec = JSON.parse(code) as ChartSpec;
      } catch (e) {
        parseError = String(e instanceof Error ? e.message : e);
      }
      if (spec) return <ChartBlock spec={spec} raw={code} />;
      return <ChartBlock spec={null} raw={code} parseError={parseError} />;
    }
    return <CodeBlock lang={lang} code={code} />;
  },

  img: ({ src, alt }) => {
    const s = String(src ?? '');
    const safe = /^(https?:|data:image\/)/i.test(s) || s.startsWith('/');
    if (!safe) return <span className="dim">[image: {alt ?? s}]</span>;
    return <img className="md-img" src={s} alt={alt ?? ''} loading="lazy" />;
  },

  blockquote: ({ node, children }) => {
    const kind = blockquoteKind(node);
    if (kind) return <Callout kind={kind}>{children}</Callout>;
    return <blockquote>{children}</blockquote>;
  },

  table: ({ node, ...props }) => (
    <div className="md-table-wrap">
      <table {...props} />
    </div>
  ),
};

export function Markdown({ children, sources, onSource }: {
  children: string;
  sources?: SourceItem[];
  onSource?: (source: SourceItem) => void;
}) {
  const catalog = useContext(FileCatalogContext);
  const plugins = useMemo(() => [remarkGfm, indexedFileLinks(catalog, sources)], [catalog, sources]);
  const renderers: Components = {
    ...components,
    a: ({ node, href, children: label, ...props }) => {
      const citation = /^#source-([1-9]\d*)$/.exec(href ?? '');
      if (citation) {
        const source = sources?.[Number(citation[1]) - 1];
        return source && onSource ? (
          <button className="inline-citation" aria-label={`Source ${citation[1]}: ${source.name}`}
            onClick={() => onSource(source)}>{citation[1]}</button>
        ) : <span>[{citation[1]}]</span>;
      }
      const localFile = typeof label === 'string' && catalog.url(label);
      return <a {...props} href={localFile || href} target="_blank" rel="noreferrer">{label}</a>;
    },
  };
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={plugins} components={renderers}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
