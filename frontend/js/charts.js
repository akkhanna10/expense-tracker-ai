import { esc } from './utils.js';

export const PALETTE = [
  '#6366f1', '#f59e0b', '#10b981', '#ef4444', '#8b5cf6',
  '#06b6d4', '#ec4899', '#84cc16', '#f97316', '#14b8a6',
];

export function donutSvg(items, { size = 150, thickness = 24, centerText = '' } = {}) {
  const total = items.reduce((s, i) => s + (Number(i.value) || 0), 0);
  const r = (size - thickness) / 2;
  const c = size / 2;
  const circ = 2 * Math.PI * r;
  let offset = 0;
  const segs = items
    .map((i) => {
      const v = Number(i.value) || 0;
      if (v <= 0) return '';
      const frac = total ? v / total : 0;
      const len = frac * circ;
      const s = `<circle cx="${c}" cy="${c}" r="${r}" fill="none" stroke="${i.color}" stroke-width="${thickness}" stroke-dasharray="${len.toFixed(2)} ${(circ - len + 0.5).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 ${c} ${c})"></circle>`;
      offset += len;
      return s;
    })
    .join('');
  const ring = total === 0
    ? `<circle cx="${c}" cy="${c}" r="${r}" fill="none" stroke="var(--border)" stroke-width="${thickness}"></circle>`
    : '';
  return `<svg viewBox="0 0 ${size} ${size}" role="img" class="chart-svg" style="width:${size}px;height:${size}px">
    ${ring}${segs}
    ${centerText ? `<text x="${c}" y="${c}" text-anchor="middle" dominant-baseline="middle" class="donut-center">${esc(centerText)}</text>` : ''}
  </svg>`;
}

export function groupedBarsSvg(groups, { height = 200, colors = ['#6366f1', '#10b981'] } = {}) {
  if (!groups.length) return '<p class="empty">No data yet</p>';
  const max = Math.max(...groups.flatMap((g) => [Number(g.a), Number(g.b)]).filter((v) => v > 0), 1);
  const width = Math.max(groups.length * 44, 320);
  const top = 14;
  const bottom = 30;
  const chartH = height - top - bottom;
  const bw = 13;
  const gw = width / groups.length;

  const bars = groups
    .map((g, i) => {
      const a = Math.max(Number(g.a) || 0, 0);
      const b = Math.max(Number(g.b) || 0, 0);
      const x = i * gw;
      const hA = (a / max) * chartH;
      const hB = (b / max) * chartH;
      return `
        <rect x="${(x + gw / 2 - bw - 1.5).toFixed(1)}" y="${(top + chartH - hA).toFixed(1)}" width="${bw}" height="${hA.toFixed(1)}" rx="3" fill="${colors[0]}"></rect>
        <rect x="${(x + gw / 2 + 1.5).toFixed(1)}" y="${(top + chartH - hB).toFixed(1)}" width="${bw}" height="${hB.toFixed(1)}" rx="3" fill="${colors[1]}"></rect>
        <text x="${(x + gw / 2).toFixed(1)}" y="${height - 8}" text-anchor="middle" class="chart-label">${esc(g.label)}</text>`;
    })
    .join('');
  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart-svg">${bars}</svg>`;
}

export function forecastSvg(points, { height = 220 } = {}) {
  if (!points.length) return '<p class="empty">Not enough history to forecast.</p>';
  const width = Math.max(points.length * 70, 320);
  const top = 14;
  const bottom = 30;
  const chartH = height - top - bottom;
  const max = Math.max(...points.flatMap((p) => [Number(p.mean), Number(p.lower), Number(p.upper)]).filter((v) => v > 0), 1) * 1.1;
  const px = (i) => (points.length === 1 ? width / 2 : 12 + (i * (width - 24)) / (points.length - 1));
  const py = (v) => top + chartH - (Number(v) / max) * chartH;

  const grid = [0.25, 0.5, 0.75, 1]
    .map((f) => `<line x1="0" x2="${width}" y1="${top + chartH - f * chartH}" y2="${top + chartH - f * chartH}" stroke="var(--border)" stroke-width="1"></line>`)
    .join('');
  const band = [
    ...points.map((p, i) => `${px(i).toFixed(1)},${py(p.upper).toFixed(1)}`),
    ...points.map((p, i) => `${px(points.length - 1 - i).toFixed(1)},${py(points[points.length - 1 - i].lower).toFixed(1)}`),
  ].join(' ');
  const line = points.map((p, i) => `${px(i).toFixed(1)},${py(p.mean).toFixed(1)}`).join(' ');
  const dots = points.map((p, i) => `<circle cx="${px(i).toFixed(1)}" cy="${py(p.mean).toFixed(1)}" r="3.5" fill="#4f46e5"></circle>`).join('');
  const labels = points
    .map((p, i) => `<text x="${px(i).toFixed(1)}" y="${height - 8}" text-anchor="middle" class="chart-label">${esc(p.label)}</text>`)
    .join('');

  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart-svg">
    ${grid}
    <polygon points="${band}" fill="#4f46e5" opacity="0.12"></polygon>
    <polyline points="${line}" fill="none" stroke="#4f46e5" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"></polyline>
    ${dots}${labels}
  </svg>`;
}
