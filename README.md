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
