# 近地轨道空间站 / DeepSeek 接入

## 启动本地代理

API Key 不写入 HTML。编辑 `orbital-station/.env`：

```env
DEEPSEEK_API_KEY=sk-你的密钥
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_API_URL=https://api.deepseek.com/chat/completions
DEEPSEEK_PROXY_PORT=8787
```

启动：

```bash
cd orbital-station
python3 deepseek-proxy.py
```

代理地址：`http://127.0.0.1:8787/api/chat`  
Key 设置页：`http://127.0.0.1:8787/setup`  
健康检查：`http://127.0.0.1:8787/api/health`

如果 `.env` 在文件预览里无法编辑，直接打开 Key 设置页，把 `sk-...` 粘贴进去保存即可。

代理每次请求都会重新读取 `.env`，填写密钥后不需要重启。  
如果密钥未配置，3D 主屏会显示 DeepSeek 接口错误，而不是伪造回复。

## 页面

继续用批注服务或任意静态服务器打开 `index.html`。当前对话调用本地代理，模型为 `deepseek-chat`，非流式输出。

`.env` 已加入 `.gitignore`，不要提交真实密钥。

## 公网 AI（GitHub Pages）

GitHub Pages 是静态托管，不能安全保存 DeepSeek Key。公网对话通过 `worker/worker.js`（Cloudflare Worker）转发，Key 存在 Worker Secret 中。

部署后，把 Worker 地址填入 `config.js`：

```js
window.ORBITAL_AI_CONFIG = {
  publicEndpoint: 'https://orbital-station-ai.YOUR_SUBDOMAIN.workers.dev/chat'
};
```

然后提交并推送 `config.js`，GitHub Pages 会自动重新发布。

没有部署 Worker 时，公网页面仍可浏览，但发送对话会提示“公网 AI 代理尚未配置”。

### Cloudflare 控制台部署

1. 注册 https://dash.cloudflare.com/ （Workers 免费额度即可）。
2. Workers & Pages → Create → Worker → 命名并 Deploy。
3. Edit code，粘贴 `worker/worker.js` 的内容，Deploy。
4. Settings → Variables and Secrets：
   - 添加 Secret：`DEEPSEEK_API_KEY`
   - 可选变量：`DEEPSEEK_MODEL=deepseek-chat`
5. 复制 Worker 地址（形如 `https://orbital-station-ai.xxx.workers.dev`），在末尾加 `/chat`，填入 `config.js` 的 `publicEndpoint`。

Worker 已限制 CORS 来源为 `https://1dadangao.github.io`、`http://127.0.0.1:8765`、`http://localhost:8765`，并将 `max_tokens` 限制为 500。公网接口仍可能被非浏览器客户端调用，建议在 Cloudflare 配置限流规则并设置 DeepSeek 余额告警。
