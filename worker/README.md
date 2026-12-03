# Cloudflare Worker 部署

这个 Worker 把来自 GitHub Pages 的 `/chat` 请求转发给 DeepSeek，并隐藏 API Key。

## 控制台方式

1. 注册 / 登录 https://dash.cloudflare.com/。
2. Workers & Pages → Create → Worker，命名 `orbital-station-ai`，Deploy。
3. Edit code，粘贴 `worker.js`，Deploy。
4. Settings → Variables and Secrets：
   - Secret `DEEPSEEK_API_KEY` = 你的 DeepSeek Key
   - Variable `DEEPSEEK_MODEL` = `deepseek-chat`（可选）
5. 复制 `https://orbital-station-ai.<你的子域>.workers.dev`，加 `/chat`，写入上级目录 `config.js` 的 `publicEndpoint`。

## Wrangler 方式

```bash
cd worker
npx wrangler login
npx wrangler secret put DEEPSEEK_API_KEY
npx wrangler deploy
```

把部署输出的 URL 加 `/chat` 写入 `../config.js`，再推送 GitHub。

## 注意

- 不要把 Key 写进 `worker.js` 或 `config.js`。
- CORS 只限制浏览器来源，不能阻止脚本直接调用；请在 Cloudflare 配置限流，并关注 DeepSeek 用量。
