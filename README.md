# OpenAI Pay Long Link

本项目是一个本地化的 PayPal 长链提取工具，主目标是从 OpenAI / Stripe 的结算流程里继续追到真正的 PayPal BA 长链，例如：

```text
https://www.paypal.com/agreements/approve?ba_token=BA-...
```

当前这套实现主要用于本地学习、流程研究、链路复现与调试验证。

## 免责声明

- 请勿将本项目用于商业用途。
- 请勿将本项目用于任何违反平台规则、服务条款或法律法规的用途。
- 本项目仅用于学习、研究和本地测试。
- 项目思路与流程参考了社区中几位前辈公开分享的方案，当前实现属于个人整理、复现与本地化改造版本。

## 参考与致谢

本项目的链路理解、界面交互思路和排错方向，参考了社区公开资料与前辈经验，包括但不限于：

- `api.chixiaotao.cn/paypal/`
- `payurl.ark2.cn`
- `huverse/GPT-FULL-REGIST-AND-PAYMENT-FLOW`

这里的“参考”指流程学习与思路借鉴，不代表与上述项目存在任何官方关系。

## 当前工具能做什么

- 支持直接粘贴 `accessToken`
- 支持粘贴包含 `accessToken` 的 session JSON
- 只认真正的 PayPal BA 长链
- 不会把 `pay.openai.com`、`pm-redirects.stripe.com` 或假成功页误判为最终长链
- 支持分阶段代理
  - `JP` 代理：用于 checkout / approve
  - `US` 代理：用于 Stripe / provider
- 同一个代理输入框支持两种常见填法，任选其一即可

## 运行环境

满足下面任意一种即可：

- Python 3.11+
- Docker

推荐本地直接用 Python 启动，排错最方便。

## 安装与启动

### Python 方式

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8787
```

打开：

```text
http://127.0.0.1:8787/
```

### Docker 方式

```bash
docker compose up -d --build
```

打开：

```text
http://127.0.0.1:8787/
```

停止：

```bash
docker compose down
```

## 你需要准备什么

### 1. Access Token 或带 accessToken 的 session JSON

页面左上角的输入框支持以下内容：

- 单个 `accessToken`
- 多个 token，按行分隔
- JSON 数组
- 完整 session JSON

但要注意一件事：

> 如果你粘贴的是 session JSON，里面必须真的包含 `accessToken`。  
> 只有 ChatGPT cookies、没有 `accessToken` 的 session JSON，当前版本不能直接用于提取。

### 2. JP / US 代理

当前页面里有两个代理输入框：

- `JP Checkout / Approve`
- `US Stripe / Provider`

这两个框都支持两种填法，任选一种即可。

#### 填法 A：Kookeey API 提取链接

示例：

```text
https://www.kookeey.com/pickdynamicips?t=2&auth=pwd&format=4&n=1&p=http&gate=jp&g=JP&r=0&type=txt&...
```

或：

```text
https://www.kookeey.com/pickdynamicips?t=2&auth=pwd&format=4&n=1&p=http&gate=us&g=US&r=0&type=txt&...
```

工具会先去调用这条 API，再自动解析出可用代理。

#### 填法 B：直连代理串

支持下面任意一种：

```text
gate-jp.kookeey.info:1000:user:pass
gate-us.kookeey.info:1000:user:pass
http://user:pass@host:port
```

如果你使用的是 Kookeey 常见四段式格式：

```text
host:port:user:pass
```

当前版本会自动转成：

```text
http://user:pass@host:port
```

## 动态 IP 注册 / 配置说明

下面这段是根据你现在这类 Kookeey 页面配置习惯整理出来的，给第一次接触的人看最合适。

### JP 代理建议

- 当前可用国家：`JP - 日本`
- 可选地区：`随机`
- 网关节点：选择 `gate-jp.kookeey.info` 一类日本节点
- 代理协议：选择 `Http（支持 Https 流量）`
- IP 轮转周期：推荐 `每次请求切换`

生成后，你一般会拿到两类东西：

- `生成 API 提取链接`
- `生成连接信息`

这两类都能直接填进本工具的 `JP Checkout / Approve` 输入框。

### US 代理建议

- 当前可用国家：`US - 美国`
- 可选地区：`随机`
- 网关节点：选择 `gate-us.kookeey.info` 一类美国节点
- 代理协议：选择 `Http（支持 Https 流量）`
- IP 轮转周期：推荐 `每次请求切换`

生成后，同样会拿到：

- `API 提取链接`
- `连接信息`

这两类都能直接填进本工具的 `US Stripe / Provider` 输入框。

### 一个容易忽略的点

如果你配置页面里同时看到了 `Http` 和 `Socks5`，当前这版工具主流程按 `Http` 使用来写，文档里也统一按 `Http` 说明。  
如果你的服务商后台切到了 `Socks5`，但你又把内容按 `Http` 方式填进来，就很容易出现连接超时、`CONNECT 400`、认证失败之类问题。

## 页面使用流程

1. 启动服务，打开 `http://127.0.0.1:8787/`
2. 在 `Access Token / Session JSON` 里粘贴可用 token，或粘贴包含 `accessToken` 的 session JSON
3. 在 `JP Checkout / Approve` 里填日本代理
4. 在 `US Stripe / Provider` 里填美国代理
5. 先点 `检测代理`
6. 检测通过后，再点 `提取 PP 长链`
7. 结果区里只要出现下面这种，就是有效长链：

```text
https://www.paypal.com/agreements/approve?ba_token=BA-...
```

## 如何判断这次是否真的成功

真正成功，不是看有没有跳转页，而是看最终结果是不是：

```text
https://www.paypal.com/agreements/approve?ba_token=BA-...
```

如果只是拿到了下面这些，不算最终 BA 长链：

- `pay.openai.com/...`
- `pm-redirects.stripe.com/...`
- 各种成功页 / 中转页 / 回跳页

当前版本已经专门做了这层判断，不会把这些中间结果当成 PayPal 长链。

## 常用接口

### 健康检查

```http
GET /api/health
```

### 代理检测

```http
POST /api/proxy-check
Content-Type: application/json

{
  "checkout_proxy": "https://www.kookeey.com/pickdynamicips?...gate=jp...",
  "provider_proxy": "gate-us.kookeey.info:1000:user:pass"
}
```

### 提取长链

```http
POST /api/long-link
Content-Type: application/json

{
  "accessToken": "eyJ...",
  "link_type": "paypal",
  "checkout_proxy": "https://www.kookeey.com/pickdynamicips?...gate=jp...",
  "provider_proxy": "gate-us.kookeey.info:1000:user:pass"
}
```

## 常见报错与排查

### 1. `session JSON 里没有 accessToken`

原因：

- 你粘贴的是 cookie-session
- JSON 结构里确实没有顶层 `accessToken`

处理：

- 换一份真正带 `accessToken` 的 session JSON
- 或者直接粘贴可用 `accessToken`

### 2. `session/access token 已过期或不可解析`

原因：

- token 过期
- token 复制不完整
- 账号状态异常

处理：

- 重新抓取 token
- 确认没有多复制空格、引号或其他包裹字符

### 3. 代理检测超时

常见表现：

- `curl: (28) Connection timed out`

原因：

- 代理本身不通
- 动态 IP 当次出口质量差
- JP / US 都填了，但其中一边格式不对

处理：

- 先重新生成一次动态 IP
- 确认服务商后台选的是 `Http`
- 再次点击 `检测代理`

### 4. `CONNECT tunnel failed, response 400`

原因通常是：

- 代理字符串格式不对
- 代理协议选错
- API 链接返回内容不是你以为的那种格式

处理建议：

- API 链接和四段式直连串不要混着拼
- 如果填的是直连串，优先使用完整四段式：`host:port:user:pass`
- 确认服务商后台选的是 `Http`，不是 `Socks5`

### 5. 检测代理通过了，但提取还是回退 hosted

原因可能是：

- checkout 阶段成功了，但 provider 阶段没拿到真正 PayPal redirect
- Stripe / PayPal 当次风控更严格
- 当前出口 IP 不理想

处理建议：

- 重新换一组 JP / US 动态 IP
- 保持 `JP` 走 checkout / approve，`US` 走 Stripe / provider
- 重点看日志区里 provider 阶段的返回内容

### 6. 明明填了代理，但页面还是报空

处理：

- 刷新页面后重新填写一次
- 先点 `检测代理`
- 如果你贴的是 API 链接，确认整条链接没有被聊天软件或浏览器截断

## 一些使用建议

- 优先先测 `检测代理`，不要一上来就直接提取
- 同一条 API 链接返回的 IP 会变化，这是正常现象
- 两次生成出来的 `BA-...` 不同，也是正常现象，因为每次都是新会话
- 页面日志比结果更值得看，很多问题都能从日志阶段直接判断

## 项目定位

这个项目不是“自动赚钱工具”，也不是商用产品。  
它更接近一个本地实验台，用来研究：

- checkout 链路怎么走
- Stripe provider redirect 怎么拿
- 真实 PayPal BA 长链如何识别
- 分阶段代理怎么排错

如果你准备继续扩展它，建议优先保持两件事：

- 不要污染“最终长链识别”这条核心逻辑
- 不要为了方便把临时代理、测试账号、个人敏感信息硬编码进仓库
