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

## 账号、10 次免费额度与兑换码

这个功能使用 Supabase Auth + Postgres，由 Cloudflare Worker 校验登录并扣次数。

### 1. 建表与函数

打开 Supabase Dashboard → SQL Editor，把 `supabase/schema.sql` 全部粘贴执行。

它会创建：

- `profiles`：每个账号的剩余次数，新账号默认 10 次
- `ai_requests`：一次 AI 请求的预扣/退款记录
- `redeem_codes`：兑换码
- `get_my_credits()`、`begin_ai_request()`、`finish_ai_request()`、`redeem_code()`

每个用户只能通过函数操作自己的额度；`profiles` 不允许直接改余额。

### 2. Supabase 登录回调地址

Supabase Dashboard → Authentication → URL Configuration：

- Site URL：`https://1dadangao.github.io/orbital-station/`
- Redirect URLs 增加：
  - `https://1dadangao.github.io/orbital-station/`
  - `http://127.0.0.1:8765/index.html`
  - `http://localhost:8765/index.html`

登录使用邮箱验证码；第一次登录自动创建账号并赠送 10 次。

### 3. 邮箱验证码模板

Supabase Dashboard → Authentication → Email Templates → **Magic Link**。

把模板改成包含 `{{ .Token }}`，否则邮件里只有链接，没有 8 位验证码。示例：

```html
<h2>邮箱验证码</h2>
<p>你的登录验证码是：</p>
<p style="font-size:28px;font-weight:700;letter-spacing:6px">{{ .Token }}</p>
<p>验证码请勿泄露；如果不是你本人操作，请忽略此邮件。</p>
```

保存模板。前端登录框会先发送验证码，再让你输入 8 位验证码完成登录。

### 4. 重新部署 Worker

把 `worker/worker.js` 更新到 Cloudflare Worker 后 Deploy。Worker 现在会：

- 校验 Supabase 登录 Token
- 请求前预扣 1 次
- DeepSeek 失败时自动退回次数
- 额度不足返回 402

不需要新增 Cloudflare Secret；`DEEPSEEK_API_KEY` 继续使用原来的。

### 5. 生成兑换码 / 手动加次数

在 Supabase SQL Editor 中生成兑换码：

```sql
insert into public.redeem_codes (code, credits)
values ('ORBIT-7K2M-9QX4', 50);
```

给指定邮箱手动加 50 次：

```sql
update public.profiles
set credits = credits + 50
where id = (select id from auth.users where email = 'user@example.com');
```

### 6. 前端

`config.js` 已写入 Supabase Project URL 和 publishable key；不要写 secret key。

页面里：

- `舱内通信 → 登录 / 注册邮箱`
- 登录后显示剩余次数和兑换码输入框
- 每次成功 AI 回复扣 1 次
- `AI 对话` 开关仍可随时关闭入口

## 月面彩蛋

预设机位新增「月面」。切换到「月面」后可看到月面探测车和两名宇航员：

- 点击任意一名宇航员：3 秒冷却，宇航员平滑转向镜头、抬手敬礼，保持约 2.5 秒后回到采样姿态
- 敬礼时控制台顶部输出：`ASTRONAUT: Salute to space station`，约 2.8 秒后淡出
- 月球全景「月亮」机位只用于远观；「月面」才是近距离观察机位
- 模型为低多边形近似；`3d.3d66.com` 的模型详情页受登录/WAF 保护，不能直接作为 GLB 加载。若要 1:1 使用原模型，需要先下载 `.glb`/`.fbx` 或其它可转换格式并确认授权，再接入页面。
