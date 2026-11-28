export const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
export const number = value => Number(value || 0).toLocaleString('en-IN', {maximumFractionDigits:0});
export function money(value, compact = true) {
  const n = Number(value || 0), a = Math.abs(n), sign = n < 0 ? '−' : '';
  if (compact && a >= 10000000) return `${sign}₹${(a/10000000).toFixed(2)}Cr`;
  if (compact && a >= 100000) return `${sign}₹${(a/100000).toFixed(2)}L`;
  return `${sign}₹${a.toLocaleString('en-IN',{maximumFractionDigits:0})}`;
}
export function pct(n) { return `${Number(n || 0).toFixed(1)}%`; }
export function dateLabel(date) {
  if (!date) return 'Imported record';
  const d = new Date(`${String(date).slice(0,10)}T12:00:00`);
  return Number.isNaN(d.getTime()) ? escapeHtml(date) : d.toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});
}
function axisMoney(n) {
  if(n>=10000000) return `₹${(n/10000000).toFixed(1).replace('.0','')}Cr`;
  if(n>=100000) return `₹${(n/100000).toFixed(0)}L`;
  if(n>=1000) return `₹${(n/1000).toFixed(0)}k`;
  return `₹${Math.round(n)}`;
}
function smoothPath(points) {
  if (!points.length) return '';
  let path = `M${points[0][0]},${points[0][1]}`;
  for(let i=0;i<points.length-1;i++) {
    const p1=points[i],p2=points[i+1],dx=(p2[0]-p1[0])/3;
    const cp1=[p1[0]+dx,p1[1]];
    const cp2=[p2[0]-dx,p2[1]];
    path+=` C${cp1[0]},${cp1[1]} ${cp2[0]},${cp2[1]} ${p2[0]},${p2[1]}`;
  }
  return path;
}
export function lineChart(series, configs, id, options = {}) {
  if (!series?.length) return '<div class="empty-message">No time-series data in the supplied records.</div>';
  const w=680,h=230,left=51,right=18,top=20,bottom=35;
  const values=series.flatMap(r=>configs.map(c=>Number(r[c.key]||0)));
  const maxRaw=Math.max(...values,1),minRaw=Math.min(...values,0);
  const step=Math.pow(10,Math.floor(Math.log10(maxRaw))) / 2;
  const max=Math.ceil(maxRaw/step)*step, min=minRaw<0?Math.floor(minRaw/step)*step:0;
  const x=i=>left+i*(w-left-right)/Math.max(series.length-1,1), y=n=>top+(max-n)/(max-min)*(h-top-bottom);
  let grid='';
  for(let i=0;i<=4;i++) {
    const value=min+(max-min)*i/4,yp=y(value);
    grid+=`<line x1="${left}" y1="${yp}" x2="${w-right}" y2="${yp}" class="chart-grid-line"/><text x="${left-12}" y="${yp+3}" text-anchor="end" class="chart-label">${axisMoney(value)}</text>`;
  }
  const xlabels=series.map((s,i)=>`<line x1="${x(i)}" y1="${top}" x2="${x(i)}" y2="${h-bottom}" class="chart-grid-line" opacity=".5"/><text x="${x(i)}" y="${h-10}" text-anchor="middle" class="chart-label">${escapeHtml(s.label)}</text>`).join('');
  const lines=configs.map(c=>`<path class="chart-series" d="${smoothPath(series.map((s,i)=>[x(i),y(Number(s[c.key]||0))]))}" stroke="${c.color}"/>`).join('');
  const hitWidth=(w-left-right)/Math.max(series.length-1,1);
  const hits=series.map((s,i)=>`<rect class="chart-hit-area" x="${x(i)-hitWidth/2}" y="${top}" width="${hitWidth}" height="${h-top-bottom}" data-chart="${id}" data-point="${i}" tabindex="0" role="button" aria-label="${escapeHtml(s.label)}: ${configs.map(c=>`${c.label} ${money(s[c.key])}`).join(', ')}"/>`).join('');
  let annotation='';
  if(options.annotation && series.length>1) {
    const i=series.reduce((best,row,index)=>Number(row[configs[0].key])>Number(series[best][configs[0].key])?index:best,0);
    const px=x(i),py=y(Number(series[i][configs[0].key]));
    annotation=`<g class="chart-annotation" pointer-events="none"><circle cx="${px}" cy="${py}" r="4" fill="${configs[0].color}" stroke="white" stroke-width="2"/><rect x="${Math.min(px+9,w-81)}" y="${Math.max(py-30,0)}" width="68" height="21" rx="5"/><text x="${Math.min(px+43,w-47)}" y="${Math.max(py-16,14)}" text-anchor="middle">${money(series[i][configs[0].key])}</text></g>`;
  }
  return `<div class="line-chart-container" data-chart-wrap="${id}"><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${escapeHtml(configs.map(c=>c.label).join(' and '))} by recorded week">${grid}${xlabels}${lines}${hits}${annotation}</svg><div class="chart-tooltip" hidden></div></div>`;
}
export function donut(percent, colors = ['#42bdb2','#efb658']) {
  const radius=57,circ=2*Math.PI*radius;
  const p=Math.min(100,Math.max(0,Number(percent)))/100;
  const gap=8;
  return `<svg class="donut" viewBox="0 0 150 150" role="img" aria-label="${pct(p*100)} collected"><circle class="donut-base" cx="75" cy="75" r="${radius}"/><circle cx="75" cy="75" r="${radius}" stroke="${colors[0]}" stroke-dasharray="${Math.max(0,p*circ-gap)} ${circ}"/><circle cx="75" cy="75" r="${radius}" stroke="${colors[1]}" stroke-dasharray="${Math.max(0,(1-p)*circ-gap)} ${circ}" stroke-dashoffset="${-p*circ}"/></svg>`;
}
