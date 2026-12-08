/* Data-chart renderer for ```chart blocks (lazy-loaded with recharts).
   Follows the dataviz method: palette via CSS vars (theme-adaptive),
   subtle grids, tooltips, legend only for multi-series, minimal ink. */
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { ChartSeries, ChartSpec } from './ChartBlock';

const PALETTE = ['var(--chart-1)', 'var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)', 'var(--chart-6)'];

const AXIS_TICK = { fill: 'var(--chart-tick)', fontSize: 11 };
const GRID = <CartesianGrid stroke="var(--chart-grid)" vertical={false} />;
const TOOLTIP_STYLE = {
  contentStyle: {
    background: 'var(--surface)',
    border: '1px solid var(--line-strong)',
    borderRadius: 10,
    fontSize: 12,
    boxShadow: 'var(--shadow-pop)',
  },
  itemStyle: { color: 'var(--ink-2)', fontSize: 12 },
  labelStyle: { color: 'var(--ink)', fontWeight: 600, fontSize: 12 },
  cursor: { fill: 'var(--active-bg)' },
};
const LEGEND_STYLE = { wrapperStyle: { fontSize: 12, color: 'var(--ink-2)' } };

const compact = (v: number): string =>
  Math.abs(v) >= 1_000_000
    ? `${(v / 1_000_000).toFixed(1)}M`
    : Math.abs(v) >= 1_000
      ? `${(v / 1_000).toFixed(1)}k`
      : String(v);

function normalize(spec: ChartSpec): { labels: string[]; series: ChartSeries[] } | null {
  const labels = (spec.labels ?? spec.categories ?? []).map((l) => String(l));
  const series = (spec.series ?? spec.datasets ?? []).map((s) => ({
    name: s.name ?? 'Series',
    data: (s.data ?? []).map((v) => Number(v)),
  }));
  if (!labels.length || !series.length) return null;
  return { labels, series };
}

function SeriesChart({ spec }: { spec: ChartSpec }) {
  const norm = normalize(spec);
  if (!norm) return null;
  const { labels, series } = norm;
  const data = labels.map((name, i) => {
    const row: Record<string, string | number> = { name };
    series.forEach((s, si) => {
      row[`s${si}`] = Number.isFinite(s.data[i]) ? s.data[i] : 0;
    });
    return row;
  });
  const type = spec.type ?? 'bar';
  const stacked = spec.stacked === true;
  const multi = series.length > 1;

  if (type === 'line' || type === 'area') {
    const LineComp = type === 'line' ? Line : Area;
    return (
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={data} margin={{ top: 8, right: 14, left: -8, bottom: 0 }}>
          {GRID}
          <XAxis dataKey="name" tick={AXIS_TICK} axisLine={{ stroke: 'var(--chart-grid)' }} tickLine={false} />
          <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} tickFormatter={compact} />
          <Tooltip {...TOOLTIP_STYLE} />
          {multi && <Legend {...LEGEND_STYLE} />}
          {series.map((s, si) => (
            <LineComp
              key={si}
              type="monotone"
              dataKey={`s${si}`}
              name={s.name}
              stroke={PALETTE[si % PALETTE.length]}
              fill={PALETTE[si % PALETTE.length]}
              strokeWidth={2}
              dot={{ r: 2.5, strokeWidth: 0, fill: PALETTE[si % PALETTE.length] }}
              activeDot={{ r: 4 }}
              fillOpacity={0.16}
              stackId={stacked && type === 'area' ? 'a' : undefined}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  if (type === 'hbar') {
    return (
      <ResponsiveContainer width="100%" height={Math.max(180, labels.length * 44 + 60)}>
        <BarChart data={data} layout="vertical" margin={{ top: 8, right: 20, left: 8, bottom: 0 }}>
          <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
          <XAxis type="number" tick={AXIS_TICK} axisLine={{ stroke: 'var(--chart-grid)' }} tickLine={false} tickFormatter={compact} />
          <YAxis type="category" dataKey="name" width={110} tick={AXIS_TICK} axisLine={false} tickLine={false} />
          <Tooltip {...TOOLTIP_STYLE} />
          {multi && <Legend {...LEGEND_STYLE} />}
          {series.map((s, si) => (
            <Bar
              key={si}
              dataKey={`s${si}`}
              name={s.name}
              fill={PALETTE[si % PALETTE.length]}
              radius={[0, 6, 6, 0]}
              barSize={Math.min(22, Math.max(10, 300 / (labels.length * series.length)))}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    );
  }

  // bar (default)
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data} margin={{ top: 8, right: 14, left: -8, bottom: 0 }}>
        {GRID}
        <XAxis dataKey="name" tick={AXIS_TICK} axisLine={{ stroke: 'var(--chart-grid)' }} tickLine={false} />
        <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} tickFormatter={compact} />
        <Tooltip {...TOOLTIP_STYLE} />
        {multi && <Legend {...LEGEND_STYLE} />}
        {series.map((s, si) => (
          <Bar
            key={si}
            dataKey={`s${si}`}
            name={s.name}
            fill={PALETTE[si % PALETTE.length]}
            radius={[6, 6, 0, 0]}
            stackId={stacked ? 'a' : undefined}
            maxBarSize={46}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

function PieChartBlock({ spec }: { spec: ChartSpec }) {
  const norm = normalize(spec);
  if (!norm) return null;
  const { labels, series } = norm;
  const slices = labels.map((name, i) => ({ name, value: series[0]?.data[i] ?? 0 }));
  const donut = spec.type === 'donut';
  return (
    <ResponsiveContainer width="100%" height={280}>
      <PieChart margin={{ top: 4, right: 8, left: 8, bottom: 4 }}>
        <Tooltip {...TOOLTIP_STYLE} cursor={false} />
        <Legend {...LEGEND_STYLE} />
        <Pie
          data={slices}
          dataKey="value"
          nameKey="name"
          innerRadius={donut ? '56%' : 0}
          outerRadius="80%"
          paddingAngle={donut ? 2 : 0}
          stroke="var(--surface)"
          strokeWidth={2}
          label={donut ? undefined : ({ percent }: { percent?: number }) => `${Math.round((percent ?? 0) * 100)}%`}
          labelLine={false}
          fontSize={11}
        >
          {slices.map((_, i) => (
            <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
          ))}
        </Pie>
      </PieChart>
    </ResponsiveContainer>
  );
}

function ScatterBlock({ spec }: { spec: ChartSpec }) {
  const groups = new Map<string, { x: number | string; y: number }[]>();
  (spec.points ?? []).forEach((p) => {
    const key = p.series ?? 'Series';
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push({ x: p.x, y: p.y });
  });
  if (!groups.size) return null;
  return (
    <ResponsiveContainer width="100%" height={280}>
      <ScatterChart margin={{ top: 8, right: 16, left: -8, bottom: 0 }}>
        {GRID}
        <XAxis dataKey="x" tick={AXIS_TICK} axisLine={{ stroke: 'var(--chart-grid)' }} tickLine={false} />
        <YAxis dataKey="y" tick={AXIS_TICK} axisLine={false} tickLine={false} tickFormatter={compact} />
        <Tooltip {...TOOLTIP_STYLE} cursor={{ strokeDasharray: '3 3' }} />
        <Legend {...LEGEND_STYLE} />
        {[...groups.entries()].map(([name, pts], i) => (
          <Scatter key={i} name={name} data={pts} fill={PALETTE[i % PALETTE.length]} />
        ))}
      </ScatterChart>
    </ResponsiveContainer>
  );
}

export default function ChartRender({ spec }: { spec: ChartSpec }) {
  const type = spec.type ?? 'bar';
  return (
    <div className="chart-card">
      <div className="chart-title">
        <i className="bi bi-graph-up-arrow" aria-hidden="true" />
        {spec.title ?? 'Chart'}
      </div>
      {type === 'pie' || type === 'donut' ? (
        <PieChartBlock spec={spec} />
      ) : type === 'scatter' ? (
        <ScatterBlock spec={spec} />
      ) : (
        <SeriesChart spec={spec} />
      )}
    </div>
  );
}
