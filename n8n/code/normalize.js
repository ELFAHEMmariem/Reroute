// Validate + normalize + dedupe the incoming travel event (payload is untrusted).
const b = $input.first().json.body ?? $input.first().json;
const types = ['delay', 'cancellation', 'weather', 'strike', 'other'];
const causes = ['technical', 'weather', 'atc', 'security', 'strike', 'political', 'unknown'];
const str = (v, n) => String(v ?? '').slice(0, n);

if (!/^[A-Za-z0-9_-]{1,32}$/.test(String(b.trip_id ?? '')) || !/^[A-Za-z0-9_-]{1,16}$/.test(String(b.leg_id ?? ''))) {
  throw new Error('Invalid event: trip_id and leg_id are required');
}
const cause = str(b.cause, 32).toLowerCase();
const event = {
  id: str(b.id ?? `EVT-${Date.now()}`, 64),
  trip_id: b.trip_id,
  leg_id: b.leg_id,
  type: types.includes(b.type) ? b.type : 'other',
  delay_minutes: Math.min(1440, Math.max(0, Number(b.delay_minutes ?? 0) || 0)),
  cancelled: b.cancelled === true || b.type === 'cancellation',
  cause: causes.includes(cause) ? cause : 'unknown',
  notice_days: Math.min(365, Math.max(0, Number(b.notice_days ?? 0) || 0)),
  source: str(b.source ?? 'unknown', 64),
  message: str(b.message, 1000),               // free text = untrusted
  received_at: new Date().toISOString(),
};

// De-duplicate identical events for 15 minutes (persists in production runs, not manual test runs)
const store = $getWorkflowStaticData('global');
store.seen = store.seen ?? {};
const now = Date.now();
for (const [k, t] of Object.entries(store.seen)) if (now - t > 900000) delete store.seen[k];
const key = [event.trip_id, event.leg_id, event.type, event.delay_minutes, event.cancelled].join('|');
if (store.seen[key]) return [];
store.seen[key] = now;

return [{ json: { event } }];
