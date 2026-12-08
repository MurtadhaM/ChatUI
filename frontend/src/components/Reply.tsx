import { useContext, type ReactNode } from 'react';
import { FileCatalogContext } from '../fileLinks';
import type { SourceItem } from '../types';
import { Markdown } from './Markdown';

// Saved conversations and the live retrieval engine use this same Markdown format.
// Only enhance complete, recognized blocks. Other answers use the full Markdown renderer.
function readEvidence(block: string) {
  const [heading, ...lines] = block.split('\n');
  const title = /^From `([^`]+)`(?: \((.+)\))?:$/.exec(heading);
  const rows = lines.map(line => /^- (.+) `\[(\d+)\]`$/.exec(line));
  if (!title || !rows.length || !rows.every(row => row && row[2] === rows[0]?.[2])) return null;
  return {
    name: title[1],
    section: title[2],
    number: rows[0]![2],
    excerpts: rows.map(row => row![1]),
  };
}

type Evidence = NonNullable<ReturnType<typeof readEvidence>>;

function Excerpt({ text, quarter, topic }: { text: string; quarter?: string; topic: string[] }) {
  // Preserve the source's units and punctuation. Highlight only a requested period.
  const parts = text.split(/(\bQ[1-4]\s+[$€£]?\d[\d,]*(?:\.\d+)?(?:[KMBkmb%])?\b)/g);
  return <>{parts.map((part, i) =>
    quarter && part.toUpperCase().startsWith(quarter + ' ') && i % 2 === 1
      ? <mark key={i}>{part}</mark>
      : part.split(/(\b[\p{L}][\p{L}-]*\b)/gu).map((word, j) =>
          topic.includes(word.toLowerCase()) ? <em key={j}>{word}</em> : word,
        ),
  )}</>;
}

function FileText({ text, render = value => value }: { text: string; render?: (value: string) => ReactNode }) {
  const catalog = useContext(FileCatalogContext);
  const content: ReactNode[] = [];
  let end = 0;
  for (const { name, start, href } of catalog.mentions(text)) {
    if (start > end) content.push(<span key={`text-${end}`}>{render(text.slice(end, start))}</span>);
    content.push(<a key={start} href={href} target="_blank" rel="noreferrer">{name}</a>);
    end = start + name.length;
  }
  return <>{content}{render(text.slice(end))}</>;
}

function EvidenceBlock({ data, source, onSource, quarter, topic }: {
  data: Evidence;
  topic: string[];
  source?: SourceItem;
  onSource: (source: SourceItem) => void;
  quarter?: string;
}) {
  const sheet = /\.(xlsx?|csv|tsv)$/i.test(data.name);
  const cells = data.excerpts.map(line => line.split(' | '));
  const tabular = sheet && cells[0].length > 1 && cells.every(row => row.length === cells[0].length);
  const catalog = useContext(FileCatalogContext);
  const url = catalog.url(data.name, source);
  return (
    <section className={`evidence ${sheet ? 'evidence-sheet' : 'evidence-document'}`}>
      <div className="evidence-heading">
        {source ? (
          <button className="evidence-index" aria-label={`View excerpt ${data.number} from ${data.name}`}
            onClick={() => onSource(source)}>[{data.number}]</button>
        ) : <span className="evidence-index">[{data.number}]</span>}
        <i className={`bi ${sheet ? 'bi-file-earmark-spreadsheet' : 'bi-file-earmark-text'}`} aria-hidden="true" />
        <span>
          {url ? <a href={url} target="_blank" rel="noreferrer">{data.name}</a> : data.name}
          {data.section && <small>{data.section}</small>}
        </span>
      </div>
      {tabular ? (
        <div className="md-table-wrap">
          <table aria-label={[data.name, data.section].filter(Boolean).join(' · ')}>
            <tbody>{cells.map((row, i) => (
              <tr key={i}>{row.map((cell, j) => (
                <td key={j} className={quarter && cells[0][j].toUpperCase() === quarter ? 'period-cell' : undefined}>
                  <FileText text={cell} />
                </td>
              ))}</tr>
            ))}</tbody>
          </table>
        </div>
       ) : data.excerpts.map((line, i) => (
        <p key={i}>
          <FileText text={line} render={value => <Excerpt text={value} quarter={quarter} topic={topic} />} />
        </p>
      ))}
    </section>
  );
}

export function Reply({ text, sources, onSource, question }: {
  text: string;
  sources: SourceItem[];
  onSource: (source: SourceItem) => void;
  question?: string;
}) {
  if (!text.startsWith("Here's what your indexed files say about **")) return <Markdown sources={sources} onSource={onSource}>{text}</Markdown>;
  const topicWords = text.split('**')[1]?.toLowerCase().match(/[\p{L}][\p{L}-]{2,}/gu) ?? [];
  const periods = new Set(question?.toUpperCase().match(/\bQ[1-4]\b/g));
  const quarter = periods.size === 1 ? [...periods][0] : undefined;
  return (
    <div className="retrieval-reply">
      {text.split(/\n\s*\n/).map((block, i) => {
        const data = readEvidence(block);
        if (data) {
          const matches = (s?: SourceItem) => s?.name === data.name && (s.section || undefined) === data.section;
          const numbered = sources[Number(data.number) - 1];
          const source = matches(numbered) ? numbered : sources.find(matches);
          return <EvidenceBlock key={i} data={data} topic={topicWords} source={source} quarter={quarter} onSource={onSource} />;
        }
        const note = block.startsWith('_Based on') || block.startsWith('_Cross-checked') || block.startsWith('_Answered from your indexed files');
        return <div key={i} className={note ? 'reply-note' : undefined}><Markdown>{block}</Markdown></div>;
      })}
    </div>
  );
}
