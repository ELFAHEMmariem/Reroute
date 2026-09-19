// Guardrails + formatting. Never trust the LLM output blindly.
const e = $('Normalize').first().json.event;
let r = $input.first().json.output ?? {};
if (typeof r === 'string') { try { r = JSON.parse(r); } catch { r = {}; } }

const L = {
  fr: { sev: { critical: 'CRITIQUE', warning: 'ATTENTION', info: 'INFO' }, impact: 'Impact', options: 'Options', rec: 'recommandé',
        rights: 'Vos droits', actions: 'À faire', weather: 'Météo', hotel: 'Message prêt pour l’hôtel', degraded: 'Analyse automatique dégradée — vérifiez manuellement.', foot: 'Estimations indicatives. Vérifiez auprès du transporteur avant toute dépense.', none: 'aucune' },
  en: { sev: { critical: 'CRITICAL', warning: 'WARNING', info: 'INFO' }, impact: 'Impact', options: 'Options', rec: 'recommended',
        rights: 'Your rights', actions: 'To do', weather: 'Weather', hotel: 'Ready-to-send hotel message', degraded: 'Automatic analysis degraded — please check manually.', foot: 'Indicative estimates. Check with the carrier before spending.', none: 'none' },
};
const t = L[r.language] ?? L.en;
const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const hm = s => String(s ?? '').slice(11, 16);           // ISO local time HH:MM

const validSev = ['critical', 'warning', 'info'];
const degraded = !validSev.includes(r.severity);         // agent failed / injected -> fail-safe
const severity = degraded ? 'warning' : r.severity;
const icon = { critical: '🚨', warning: '⚠️', info: 'ℹ️' }[severity];

const opts = Array.isArray(r.options) ? r.options : [];
const optLine = o => `${o.recommended ? '⭐' : '•'} <b>${esc(o.label)}</b> — ${hm(o.departs)} → ${hm(o.arrives)}${o.price_eur != null ? ` — ${esc(o.price_eur)} €` : ''}${o.recommended ? ` (${t.rec})` : ''}${o.reason ? `\n   <i>${esc(o.reason)}</i>` : ''}`;
const acts = Array.isArray(r.actions) ? r.actions : [];
const rights = r.rights_summary ? esc(r.rights_summary) : '';

const tg = [
  `${icon} <b>[${t.sev[severity]}] ${esc(r.title ?? e.type)}</b>`,
  degraded ? `❗ <i>${t.degraded}</i>\n${esc(e.message)}` : '',
  r.summary ? esc(r.summary) : '',
  r.impact_summary ? `\n<b>${t.impact}</b>\n${esc(r.impact_summary)}` : '',
  opts.length ? `\n<b>${t.options}</b>\n${opts.map(optLine).join('\n')}` : '',
  rights ? `\n<b>${t.rights}</b>\n${rights}` : '',
  acts.length ? `\n<b>${t.actions}</b>\n${acts.map(x => `• ${esc(x)}`).join('\n')}` : '',
  r.weather_note ? `\n🌤 ${esc(r.weather_note)}` : '',
  r.hotel_notice ? `\n<b>${t.hotel}</b>\n<code>${esc(r.hotel_notice)}</code>` : '',
  `\n<i>${t.foot}</i>`,
].filter(Boolean).join('\n');

const html = `<h2>${icon} [${t.sev[severity]}] ${esc(r.title ?? e.type)}</h2>
${degraded ? `<p><b>${t.degraded}</b><br>${esc(e.message)}</p>` : ''}
<p>${esc(r.summary ?? '')}</p>
${r.impact_summary ? `<h3>${t.impact}</h3><p>${esc(r.impact_summary)}</p>` : ''}
${opts.length ? `<h3>${t.options}</h3><ul>${opts.map(o => `<li>${o.recommended ? '⭐ ' : ''}<b>${esc(o.label)}</b> — ${hm(o.departs)} → ${hm(o.arrives)}${o.price_eur != null ? ` — ${esc(o.price_eur)} €` : ''}${o.reason ? `<br><i>${esc(o.reason)}</i>` : ''}</li>`).join('')}</ul>` : ''}
${rights ? `<h3>${t.rights}</h3><p>${rights}</p>` : ''}
${acts.length ? `<h3>${t.actions}</h3><ul>${acts.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
${r.weather_note ? `<p>🌤 ${esc(r.weather_note)}</p>` : ''}
${r.hotel_notice ? `<h3>${t.hotel}</h3><pre>${esc(r.hotel_notice)}</pre>` : ''}
<p><small>${t.foot}</small></p>`;

return [{ json: {
  severity, degraded,
  escalate: severity !== 'info',
  subject: `[Reroute][${t.sev[severity]}] ${r.title ?? e.type} — ${e.trip_id}`,
  telegram: tg, html,
} }];
