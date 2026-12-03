/**
 * Public DeepSeek proxy with Supabase email login and per-account credits.
 *
 * Required Cloudflare Worker secret:
 *   DEEPSEEK_API_KEY
 *
 * Supabase values below are public (publishable key).
 * Every chat request must carry the user's Supabase access token:
 *   Authorization: Bearer <access_token>
 */

const SUPABASE_URL = 'https://hnwvhvrumheztuxtzgai.supabase.co';
const SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_B8p0n-Qnaws0dze8Wo4C4Q_o4Br3Y3A';
const DEEPSEEK_URL = 'https://api.deepseek.com/chat/completions';
const ALLOWED_ORIGINS = new Set([
  'https://1dadangao.github.io',
  'http://127.0.0.1:8765',
  'http://localhost:8765'
]);
const MAX_BODY_BYTES = 64 * 1024;
const MAX_MESSAGES = 16;
const MAX_TOKENS = 500;

function corsHeaders(origin) {
  const allowOrigin = ALLOWED_ORIGINS.has(origin) ? origin : 'https://1dadangao.github.io';
  return {
    'Access-Control-Allow-Origin': allowOrigin,
    'Access-Control-Allow-Methods': 'POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Authorization',
    'Access-Control-Expose-Headers': 'X-Credits-Remaining',
    'Access-Control-Max-Age': '600',
    'Vary': 'Origin'
  };
}

function jsonResponse(data, status, origin, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      ...corsHeaders(origin),
      ...extraHeaders,
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store'
    }
  });
}

async function supabaseRpc(name, token, payload) {
  const response = await fetch(`${SUPABASE_URL}/rest/v1/rpc/${name}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'apikey': SUPABASE_PUBLISHABLE_KEY,
      'Authorization': `Bearer ${token}`
    },
    body: JSON.stringify(payload || {})
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  return { ok: response.ok, status: response.status, data };
}

async function finishRequest(token, requestId, success) {
  try {
    const result = await supabaseRpc('finish_ai_request', token, {
      p_request_id: requestId,
      p_success: success
    });
    if (!result.ok) return null;
    const credits = Number(result.data);
    return Number.isFinite(credits) ? credits : null;
  } catch {
    return null;
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get('Origin') || '';

    if (origin && !ALLOWED_ORIGINS.has(origin)) {
      return jsonResponse({ error: { message: 'origin not allowed' } }, 403, origin);
    }
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: corsHeaders(origin) });
    }
    if (request.method === 'GET' && url.pathname === '/health') {
      return jsonResponse({ ok: true, service: 'deepseek-proxy', auth: 'supabase', credits: true }, 200, origin);
    }
    if (request.method !== 'POST' || url.pathname !== '/chat') {
      return jsonResponse({ error: { message: 'not found' } }, 404, origin);
    }
    if (!env.DEEPSEEK_API_KEY) {
      return jsonResponse({ error: { message: 'DEEPSEEK_API_KEY is not configured' } }, 503, origin);
    }

    const authorization = request.headers.get('Authorization') || '';
    const token = authorization.replace(/^Bearer\s+/i, '').trim();
    if (!token) {
      return jsonResponse({ error: { message: '请先登录后再使用 AI 对话' } }, 401, origin);
    }

    // Verify the Supabase access token before touching credits.
    let user = null;
    try {
      const userResponse = await fetch(`${SUPABASE_URL}/auth/v1/user`, {
        headers: {
          'apikey': SUPABASE_PUBLISHABLE_KEY,
          'Authorization': `Bearer ${token}`
        }
      });
      if (!userResponse.ok) {
        return jsonResponse({ error: { message: '登录已过期，请重新登录' } }, 401, origin);
      }
      user = await userResponse.json();
    } catch {
      return jsonResponse({ error: { message: '无法验证登录状态' } }, 502, origin);
    }
    if (!user || !user.id) {
      return jsonResponse({ error: { message: '登录状态无效' } }, 401, origin);
    }

    const contentLength = Number(request.headers.get('Content-Length') || 0);
    if (contentLength > MAX_BODY_BYTES) {
      return jsonResponse({ error: { message: 'request too large' } }, 413, origin);
    }
    let input;
    try {
      input = await request.json();
    } catch {
      return jsonResponse({ error: { message: 'invalid json' } }, 400, origin);
    }
    const messages = Array.isArray(input?.messages)
      ? input.messages.slice(-MAX_MESSAGES).filter((m) => m && typeof m.content === 'string' && (m.role === 'system' || m.role === 'user' || m.role === 'assistant'))
      : [];
    if (!messages.length) {
      return jsonResponse({ error: { message: 'messages is required' } }, 400, origin);
    }

    // Reserve one credit. The request id stays in the Worker; the browser never sees it.
    let reservation;
    try {
      reservation = await supabaseRpc('begin_ai_request', token, {});
    } catch {
      return jsonResponse({ error: { message: '额度服务暂时不可用' } }, 502, origin);
    }
    if (!reservation.ok) {
      const status = reservation.status === 401 ? 401 : 502;
      return jsonResponse({ error: { message: reservation.status === 401 ? '登录已过期，请重新登录' : '额度服务暂时不可用' } }, status, origin);
    }
    if (!reservation.data || !reservation.data.request_id) {
      return jsonResponse({ error: { message: '额度不足，请使用兑换码充值' }, credits: 0 }, 402, origin);
    }
    const requestId = reservation.data.request_id;

    const payload = {
      model: env.DEEPSEEK_MODEL || 'deepseek-chat',
      messages,
      temperature: 0.55,
      max_tokens: MAX_TOKENS,
      stream: false
    };

    let upstream;
    try {
      upstream = await fetch(DEEPSEEK_URL, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
          'Authorization': `Bearer ${env.DEEPSEEK_API_KEY}`
        },
        body: JSON.stringify(payload)
      });
    } catch {
      const credits = await finishRequest(token, requestId, false);
      return jsonResponse(
        { error: { message: '无法连接 DeepSeek，本次未扣次数' } },
        502,
        origin,
        credits === null ? {} : { 'X-Credits-Remaining': String(credits) }
      );
    }

    const body = await upstream.text();
    const credits = await finishRequest(token, requestId, upstream.ok);
    const extraHeaders = credits === null ? {} : { 'X-Credits-Remaining': String(credits) };

    return new Response(body, {
      status: upstream.status,
      headers: {
        ...corsHeaders(origin),
        ...extraHeaders,
        'Content-Type': upstream.headers.get('Content-Type') || 'application/json',
        'Cache-Control': 'no-store'
      }
    });
  }
};
