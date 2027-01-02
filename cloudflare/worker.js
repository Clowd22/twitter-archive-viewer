export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // 共有ストレージ API（KV に保存）: /api/store/filters, /api/store/favs
    if (url.pathname.startsWith('/api/store/')) {
      const key = url.pathname.slice('/api/store/'.length);
      const allowed = new Set(['filters', 'favs', 'ng']);
      const cors = {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, PUT, POST, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type',
        'Cache-Control': 'no-store',
      };
      if (request.method === 'OPTIONS') {
        return new Response(null, { status: 204, headers: cors });
      }
      if (!allowed.has(key)) {
        return new Response('{"error":"unknown key"}', {
          status: 404,
          headers: { 'Content-Type': 'application/json', ...cors },
        });
      }
      if (request.method === 'GET') {
        const val = await env.FILTERS_KV.get(key);
        const fallback = (key === 'favs' || key === 'ng') ? '{}' : '[]';
        return new Response(val || fallback, {
          headers: { 'Content-Type': 'application/json', ...cors },
        });
      }
      if (request.method === 'PUT' || request.method === 'POST') {
        const body = await request.text();
        let parsed;
        try {
          parsed = JSON.parse(body);
        } catch {
          return new Response('{"error":"invalid json"}', {
            status: 400,
            headers: { 'Content-Type': 'application/json', ...cors },
          });
        }
        const okType = (key === 'favs' || key === 'ng') ? (parsed && typeof parsed === 'object' && !Array.isArray(parsed))
                                      : Array.isArray(parsed);
        if (!okType) {
          return new Response('{"error":"invalid type"}', {
            status: 400,
            headers: { 'Content-Type': 'application/json', ...cors },
          });
        }
        await env.FILTERS_KV.put(key, JSON.stringify(parsed));
        return new Response('{"ok":true}', {
          headers: { 'Content-Type': 'application/json', ...cors },
        });
      }
      return new Response('Method Not Allowed', { status: 405, headers: cors });
    }

    // 静的ファイル配信
    return env.ASSETS.fetch(request);
  },
};
