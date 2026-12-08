import { Suspense, lazy } from 'react';

export interface ChartSeries {
  name?: string;
  data: number[];
}

export interface ChartSpec {
  type?: 'bar' | 'hbar' | 'line' | 'area' | 'pie' | 'donut' | 'scatter';
  title?: string;
  labels?: (string | number)[];
  categories?: (string | number)[];
  series?: ChartSeries[];
  datasets?: ChartSeries[];
  points?: { x: number | string; y: number; series?: string }[];
  stacked?: boolean;
}

const ChartRender = lazy(() => import('./ChartRender'));

export function ChartBlock({
  spec,
  raw,
  parseError,
}: {
  spec: ChartSpec | null;
  raw: string;
  parseError?: string;
}) {
  const valid =
    spec &&
    (spec.type === 'pie' ||
      spec.type === 'donut' ||
      spec.type === 'scatter'
        ? true
        : Array.isArray(spec.labels ?? spec.categories) &&
          Array.isArray(spec.series ?? spec.datasets) &&
          ((spec.series ?? spec.datasets) as ChartSeries[] | undefined)?.length);
  if (!spec || !valid) {
    return (
      <div className="code-block">
        <div className="code-header">
          <i className="bi bi-bar-chart-line" aria-hidden="true" />
          <span>chart</span>
          <span className="code-copy error-text">
            <i className="bi bi-exclamation-triangle" />
            {parseError ? 'invalid JSON' : 'missing labels / series'}
          </span>
        </div>
        <pre className="code-body">
          <code>{raw}</code>
        </pre>
      </div>
    );
  }
  return (
    <Suspense
      fallback={
        <div className="chart-card chart-loading">
          <i className="bi bi-bar-chart-line" aria-hidden="true" /> Loading chart...
        </div>
      }
    >
      <ChartRender spec={spec} />
    </Suspense>
  );
}
