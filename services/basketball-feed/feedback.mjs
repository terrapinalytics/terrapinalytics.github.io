const origin = 'https://terrapinalytics.github.io';
const dashboards = new Set([
  'athletics-spending-index', 'championships', 'coaching', 'finance',
  'football-officiating', 'football-success', 'maryland-basketball-live',
  'officiating', 'program-rankings', 'recruiting', 'student-athletics-costs'
]);

export async function feedback(request, env) {
  const headers = {'Cache-Control': 'no-store', 'Vary': 'Origin'};
  const reply = (status, body) => Response.json(body, {status, headers});
  const ready = Boolean(env.DASHBOARD_FEEDBACK && env.FEEDBACK_RATE_LIMIT);
  if (request.method === 'GET') return reply(ready ? 200 : 503, {ready});
  if (request.headers.get('Origin') !== origin) return reply(403, {});
  headers['Access-Control-Allow-Origin'] = origin;
  if (request.method === 'OPTIONS') {
    headers['Access-Control-Allow-Methods'] = 'POST';
    headers['Access-Control-Allow-Headers'] = 'Content-Type';
    return new Response(null, {status: 204, headers});
  }
  if (request.method !== 'POST') return reply(405, {});
  if (!ready) return reply(503, {});
  if (request.headers.get('Content-Type')?.split(';')[0] !== 'application/json') return reply(415, {});
  if (!request.body) return reply(400, {});
  const reader = request.body.getReader();
  const decoder = new TextDecoder();
  let json = '', size = 0, submission;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > 8192) {
        await reader.cancel();
        return reply(413, {});
      }
      json += decoder.decode(value, {stream: true});
    }
    submission = JSON.parse(json + decoder.decode());
  } catch {
    return reply(400, {});
  }
  const dashboard = submission?.dashboard;
  const suggestion = typeof submission?.suggestion === 'string' ? submission.suggestion.trim() : '';
  if (!dashboards.has(dashboard) || !suggestion || suggestion.length > 1000) return reply(400, {});
  try {
    const key = request.headers.get('CF-Connecting-IP') || 'unknown';
    const {success} = await env.FEEDBACK_RATE_LIMIT.limit({key});
    if (!success) return reply(429, {});
    const receivedAt = new Date().toISOString();
    await env.DASHBOARD_FEEDBACK.put(receivedAt + '/' + dashboard + '/' + crypto.randomUUID(),
      JSON.stringify({dashboard, suggestion, receivedAt}));
    return reply(201, {ok: true});
  } catch {
    return reply(503, {});
  }
}
