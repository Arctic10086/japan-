# OpenAI Pay Long Link

本地运行，一键生成 ChatGPT Plus 支付长链。支持 PayPal / GoPay 跳转提取。

## 你需要准备

| 项目 | 说明 | 必填 |
|------|------|------|
| ChatGPT Access Token | 登录 chatgpt.com 后 F12 抓取 | ✅ |
| Kookeey 动态 API 链接 | `pickdynamicips` 格式，用于自动换代理 | ✅ |
| Python 3.12+ | 本地运行需要 | 二选一 |
| Docker | 容器运行需要 | 二选一 |

---

## 一、获取 Access Token

1. 浏览器打开 `https://chatgpt.com` 并登录
2. 按 F12 打开开发者工具 → Application → Local Storage → `https://chatgpt.com`
3. 找到 `@@auth0spajs@@`，展开，搜索 `accessToken`
4. 复制完整 token （以 `eyJ` 开头）

> Token 不保存到服务器，只在本地内存中使用。

---

## 二、配置 Kookeey 动态代理

1. 注册 [Kookeey](https://www.kookeey.com)
2. 在代理列表里找到你的 `pickdynamicips` 链接（API 提取链接）
3. 粘贴到页面"Kookeey 动态 API"输入框

格式示例：

```
https://www.kookeey.com/pickdynamicips?t=2&auth=pwd&format=4&n=1&p=socks5&gate=global&...
```

> 生成 PP 链和 GoPay 需要代理访问 Stripe。Kookeey 动态 API 每次调用会返回一个新的出口 IP，自动轮换。

---

## 三、本地运行（Python）

```powershell
# 创建虚拟环境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 安装依赖
pip install -r requirements.txt

# 启动
uvicorn app:app --host 127.0.0.1 --port 8787
```

打开 `http://127.0.0.1:8787`

---

## 四、Docker 运行

```bash
docker compose up -d --build
```

打开 `http://127.0.0.1:8787`

停止：

```bash
docker compose down
```

---

## 五、环境变量

| 变量 | 说明 | 默认值 |
|------|------|------|
| `OPENAI_PAY_DEFAULT_PROXY` | 默认代理地址 | 内置代理（可通过页面覆盖） |
| `OPENAI_PAY_PROVIDER_PROXY` | PayPal 阶段代理 | 从默认代理派生 US 区域 |
| `OPENAI_PAY_GOPAY_PROVIDER_PROXY` | GoPay 阶段代理 | 从默认代理派生 ID 区域 |

如果使用 Kookeey 动态 API，填在页面"Kookeey 动态 API"字段即可，无需设环境变量。

---

## 六、使用方法

### 网页操作

1. 粘贴 Access Token
2. 粘贴 Kookeey 动态 API 链接
3. 选择链接类型（hosted / paypal / gopay）
4. 点击"提取 PP 链"

### API 调用

```http
POST /api/long-link
Content-Type: application/json

{
  "accessToken": "eyJ...",
  "dynamic_proxy_api": "https://www.kookeey.com/pickdynamicips?...",
  "link_type": "paypal",
  "billing_country": "US",
  "payment_locale": "en",
  "dynamic_proxy_retries": 10
}
```

响应：

```json
{
  "ok": true,
  "cs_id": "cs_live_xxx",
  "long_url": "https://www.paypal.com/...",
  "stripe_hosted_url": "https://checkout.stripe.com/...",
  "proxy_used": "socks5h://...",
  "logs": ["..."]
}
```

### 检测代理

```http
POST /api/proxy-check
Content-Type: application/json

{
  "dynamic_proxy_api": "https://www.kookeey.com/pickdynamicips?..."
}
```

---

## 七、链接类型说明

| 类型 | 说明 | 结算国家 | 货币 |
|------|------|------|------|
| `hosted` | 普通支付长链 | 可选 | 对应货币 |
| `paypal` | PayPal 跳转链路 | 日本（JP） | JPY |
| `gopay` | GoPay 跳转链路 | 印尼（ID） | IDR |

- `hosted` 返回 `pay.openai.com` 长链
- `paypal` / `gopay` 返回第三方支付页面直链，提取失败自动回退 hosted

---

## 八、常见问题

**Q: 为什么一直 fallback，拿不到长链？**

可能原因：
- ChatGPT token 过期或账号被标记 → 换新 token
- Kookeey 代理 IP 被 Stripe/OpenAI 屏蔽 → 等 API 轮换到新 IP
- `approve` 返回 `blocked` / `expired` → 账号问题，换号

**Q: Kookeey API 连不上？**

页面里 Kookeey API 使用直连。如果你在的网络访问不了 kookeey.com，需要在环境变量里设 `OPENAI_PAY_DEFAULT_PROXY` 为可用的梯子代理。

**Q: 如何只生成 hosted 长链，不用代理？**

把"Kookeey 动态 API"留空，把"自定义出口代理"留空，就会直连生成 hosted 长链。
