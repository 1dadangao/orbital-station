/**
 * Public DeepSeek proxy for the GitHub Pages build.
 *
 * Required Cloudflare Worker secret:
 *   DEEPSEEK_API_KEY
 *
 * Optional variable:
 *   DEEPSEEK_MODEL = deepseek-chat
 *
 * Security notes:
 * - The key is never sent to the browser.
 * - CORS is limited to the GitHub Pages origin and local preview origins.
 * - max_tokens is capped to limit accidental cost.
 * - For a truly public page, add a Cloudflare WAF rate-limiting rule and a
 *   billing alert; CORS does not stop non-browser clients.
 */

const ALLOWED_ORIGINS = new Set([
  'https://1dadangao.github.io',
  'http://127.0.0.1:8765',
  'http://localhost:8765'
]);

const DEEPSEEK_URL = 'https://api.deepseek.com/chat/completions';
const MAX_BODY_BYTES = 64 * 1024;
const MAX_MESSAGES = 16;
const MAX_TOKENS = 500;

function corsHeaders(origin) {
  const allowOrigin = ALLOWED_ORIGINS.has(origin) ? origin : 'https://1dadangao.github.io';
  return {
    'Access-Control-Allow-Origin': allowOrigin,
    'Access-Control-Allow-Methods': 'POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
    'Access-Control-Max-Age': '600',
    'Vary': 'Origin'
  };
}

function json(data, status, origin) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      ...corsHeaders(origin),
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store'
    }
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = request.headers.get('Origin') || '';
    if (origin && !ALLOWED_ORIGINS.has(origin)) {
      return json({ error: { message: 'origin not allowed' } }, 403, origin);
    }
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: corsHeaders(origin) });
    }
    if (request.method !== 'POST' || url.pathname !== '/chat') {
      return json({ error: { message: 'not found' } }, 404, origin);
    }
    if (!env.DEEPSEEK_API_KEY) {
      return json({ error: { message: 'DEEPSEEK_API_KEY is not configured' } }, 503, origin);
    }

    const contentLength = Number(request.headers.get('Content-Length') || 0);
    if (contentLength > MAX_BODY_BYTES) {
      return json({ error: { message: 'request too large' } }, 413, origin);
    }
    let input;
    try {
      input = await request.json();
    } catch {
      return json({ error: { message: 'invalid json' } }, 400, origin);
    }
    const messages = Array.isArray(input?.messages)
      ? input.messages.slice(-MAX_MESSAGES).filter((m) => m && typeof m.content === 'string' && (m.role === 'system' || m.role === 'user' || m.role === 'assistant'))
      : [];
    if (!messages.length) {
      return json({ error: { message: 'messages is required' } }, 400, origin);
    }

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
      return json({ error: { message: '无法连接 DeepSeek' } }, 502, origin);
    }

    const body = await upstream.text();
    const contentType = upstream.headers.get('Content-Type') || 'application/json';
    return new Response(body, {
      status: upstream.status,
      headers: {
        ...corsHeaders(origin),
        'Content-Type': contentType,
        'Cache-Control': 'no-store'
      }
    });
  }
};
