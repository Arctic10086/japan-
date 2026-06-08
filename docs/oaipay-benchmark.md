# oaipay.12001234.xyz 基准网站线索记录

> 快照时间：2026-06-08
> 来源：https://oaipay.12001234.xyz/
> 标题：PP 链提取器
> 探测方式：curl + 浏览器源码抓取

---

## 一、页面快照（静态 HTML）

- **标题**：`<title>PP 链提取器</title>`
- **语言**：`<html lang="zh-CN">`
- **HTML 体积**：约 35KB（含内联 CSS + JS）
- **无外部依赖**：零 JS 库、零 CSS 框架，全部手写
- **页面加载**：单文件直出，无 SPA 路由

---

## 二、API 端点实时探测记录

### 2.1 `GET /api/health`
- **HTTP 状态**：200
- **回显速度**：极快（<500ms）
- **响应内容**：
```json
{"ok":true}
```

### 2.2 `GET /api/auth-status`
- **HTTP 状态**：200
- **回显速度**：极快（<500ms）
- **响应内容**：
```json
{"auth_enabled":false}
```
- **结论**：当前认证功能**已关闭**，任何人可直接使用

### 2.3 `POST /api/auth`
- **HTTP 状态**：200
- **回显速度**：极快（<500ms）
- **请求体**：`{"password":"test"}`
- **响应内容**：
```json
{"ok":true,"token":"","message":"auth disabled"}
```
- **结论**：密码验证端点存在但已禁用，返回空 token

### 2.4 `POST /api/check-proxy`（关键发现！）
- **HTTP 状态**：200
- **回显速度**：快（~1-2s，需要连接 Kookeey API）
- **请求体**：`{}`（无需任何参数！）
- **响应内容**：
```json
{
  "ok": true,
  "default_proxy": "http://3027107-7d191d3f:8a049c91-JP-322886125-5m@gate-jp.kookeey.info:1000",
  "provider_proxy": "http://3027107-7d191d3f:8a049c91-US-963512468-5m@gate-jp.kookeey.info:1000"
}
```
- **关键发现**：
  - 代理由**服务端全权管理**，用户无需提供 Kookeey API 链接
  - `default_proxy` = JP 代理（checkout/approve 阶段用）
  - `provider_proxy` = US 代理（provider 阶段用）
  - 代理 IP:端口格式：`gate-jp.kookeey.info:1000`
  - 无需鉴权即可调用

### 2.5 `POST /api/long-link`
- **HTTP 状态**：200（业务错误也返回 200，detail 字段携带错误）
- **回显速度**：快（~2-3s，需要访问 OpenAI API）
- **请求体**：`{"accessToken":"test","link_type":"paypal"}`
- **响应内容**：
```json
{
  "detail": "checkout create failed: {\"detail\":\"Could not parse your authentication token. Please try signing in again.\"}"
}
```
- **结论**：后端透传 token 给 OpenAI checkout API 做真实校验

### 2.6 不存在的端点（404）
| 端点 | HTTP 状态 |
|---|---|
| `/api/proxy-pool` | 404 |
| `/api/proxy-check` | 404 |
| `/api/long-link-stream` | 404 |

---

## 三、前端架构线索

### 3.1 认证系统
- **登录浮层**：全屏覆盖式登录卡片，需输入密码
- **API 端点**：
  - `GET /api/auth-status` — 检测是否启用认证
  - `POST /api/auth-verify` — 验证已保存的 token，body: `{token}`
  - `POST /api/auth` — 密码登录，body: `{password}`，返回 `{token:""}`
- **当前状态**：`auth_enabled: false`，认证被禁用
- **客户端**：localStorage key=`pp_auth_token`，注销时清除
- **请求鉴权**：所有 API 请求带 `Authorization: Bearer <token>` header
- **401 处理**：自动触发 doLogout() 返回登录页
- **登录回车**：密码框支持 Enter 键提交
- **登出按钮**：固定顶栏右侧

### 3.2 主题切换
- **亮色/暗色双主题**：CSS 变量方案，通过 `[data-theme="dark"]` 切换
- **持久化**：localStorage key=`theme`
- **自动检测**：`prefers-color-scheme` 媒体查询
- **切换按钮**：固定顶栏，太阳/月亮 SVG 图标

### 3.3 UI 布局
- **标题**：PP 链提取器
- **Badge**：PayPal · Plus（蓝色小圆点 + 文字）
- **配色**：蓝色系 accent (`#0969da`)，GitHub 风格
- **卡片式布局**：`max-width: 1100px`，圆角 10px，阴影
- **自定义滚动条**：Webkit + Firefox 双兼容
- **固定顶栏**：`position: fixed; top: 0; right: 0`，含主题切换和登出按钮
- **可折叠高级选项**：默认隐藏，点击箭头展开
- **提示条**：灰色底提示："确认账号拥有试用资格且符合所选模式要求后，遇到红字报错可多试几次，多次重试后几乎100%会成功"

### 3.4 表单字段
| 字段 | 类型 | 说明 |
|---|---|---|
| Access Token | textarea (200px高) | 支持粘贴 session JSON，自动解析邮箱 |
| 提取模式 | select | 模式1-仅手机号未绑邮箱 / 模式2-通用（所有资格号） |
| 地区 | input readonly | 固定 US |
| 支付页语言 | select | 10 种语言 |
| 付款邮箱 | input email | 可选，留空随机生成 |
| 自定义出口代理 | input（单行） | 留空自动获取动态代理 |
| Stripe Key | input | 高级选项，默认折叠 |
| Device ID | input | 高级选项 |
| User Agent | input | 高级选项 |

### 3.5 生成流程（前端模拟 7 步进度条）
```
1/7: 获取代理并验证连通性  →  POST /api/check-proxy
2/7: 创建 checkout session   →  POST /api/long-link
3/7: Stripe init 校验        →  (后端处理)
4/7: 校验优惠券              →  (后端处理)
5/7: 切换 US 代理            →  (后端处理)
6/7: Provider 流程执行中     →  (后端处理)
7/7: 完成                    →  显示结果
```
- 进度条用 `setTimeout` 模拟（非实时 SSE，时间硬编码 2s/5s/7s/9s/20s）
- 步骤 1 代理检测**失败则终止**，不进入主流程

### 3.6 Token 智能解析
- 支持粘贴完整 session JSON 对象
- 自动提取嵌套的 `accessToken`/`access_token`/`token` 字段
- JWT 解码后识别邮箱 → 自动切换为模式2（有邮箱=强制模式2）
- Token meta 显示"关联邮箱：xxx@xxx.com（已自动选择模式2）"

### 3.7 结果展示
- PayPal 链接（success 绿色高亮）
- 会话信息：`cs_id · US · USD · paypal`
- 状态：成功（绿）/ 失败（红）
- Provider Redirect URL
- Stripe Redirect URL
- Stripe Hosted URL
- 操作按钮：打开 PP 链 / 复制链接
- 复制成功后按钮文字变"已复制 ✓" 1.5s 后恢复

---

## 四、架构关键差异

### 4.1 代理管理模型（核心差异）

| 维度 | 基准网站 | 我们的项目 |
|---|---|---|
| 代理来源 | **服务端预配置**，/api/check-proxy 自动返回 | 用户手动填写 Kookeey API 或固定代理 |
| 用户操作 | 一键提取，无需关心代理 | 需理解 JP/US 代理、Kookeey API |
| 代理字段 | 单行 input，可选（留空=自动） | textarea 多行，需粘贴完整 API URL |
| 易用性 | 极高，零配置 | 需要专业知识 |

### 4.2 功能范围差异

| 维度 | 基准网站 | 我们的项目 |
|---|---|---|
| 链路类型 | 仅 PayPal | PayPal + GoPay + Hosted |
| 批量模式 | 无 | 支持多 token 并发 |
| 实时日志 | 无（setTimeout 模拟进度） | SSE 流式推送 |
| 代理池展示 | 无 | 有代理池面板 |
| 时间线可视化 | 无 | 有 10 步时间线 |
| 主题切换 | 有（亮/暗） | 无 |
| 认证系统 | 有（当前禁用） | 无 |

### 4.3 API 端点映射

| 基准网站 | 我们的项目 | 说明 |
|---|---|---|
| `/api/check-proxy` (POST) | `/api/proxy-check` (POST) | 功能相似但参数不同：基准无需参数，我们需要传 proxy/dynamic_proxy_api |
| `/api/long-link` (POST) | `/api/long-link` (POST) | 基准多了 mode/payment_email 参数 |
| `/api/auth-status` | 无 | 新增需求 |
| `/api/auth` | 无 | 新增需求 |
| `/api/auth-verify` | 无 | 新增需求 |
| 无 | `/api/long-link-stream` | 我们的优势（SSE） |
| 无 | `/api/proxy-pool` | 我们的优势 |


---

## 二、与我们项目的差距

### A. 我们缺少的功能
1. **密码认证系统**（/api/auth 系列 + 前端登录浮层）
2. **暗色主题切换**（CSS 变量 + 切换器）
3. **提取模式参数**（mode: 1/2）
4. **付款邮箱参数**（payment_email）
5. **生成前代理预检**（/api/check-proxy 集成到流程中）
6. **蓝色 UI 配色** 和更现代的视觉风格
7. **自定义滚动条样式**
8. **固定顶栏导航**
9. **可折叠高级选项**
10. **提示条**："确认账号拥有试用资格..."

### B. 目标网站缺少的功能（我们保留）
1. 批量模式（多 token 并发）
2. SSE 实时日志流
3. GoPay 链路支持
4. 代理池可视化
5. 时间线可视化
6. 动态代理 API 字段
7. 详细日志面板
8. 多代理 textarea 支持

---

## 五、真实运行结果快照（关键发现！）

### 5.1 成功案例：DE + EUR PayPal 链接

目标网站实际跑出的完整结果：

```
PayPal 链接
https://www.paypal.com/agreements/approve?ba_token=BA-36K051521C926330G

会话
cs_live_a18LnvEkUm4DYMzHBZJ1KtiFoYMJ9o9o4z5l1IMCo4KpnpIRaOIzupViqq · DE · EUR · paypal

状态
成功

Provider Redirect
https://www.paypal.com/agreements/approve?ba_token=BA-36K051521C926330G

Stripe Redirect
https://pm-redirects.stripe.com/authorize/acct_1Pj377KslHRdbaPg/sa_nonce_Uf7ZSOU0VjYLbDhwGRTU6f9Inj3wS8t?useWebAuthSession=true&followRedirectsInSDK=true

Stripe Hosted URL
https://checkout.stripe.com/c/pay/cs_live_a18LnvEkUm4DYMzHBZJ1KtiFoYMJ9o9o4z5l1IMCo4KpnpIRaOIzupViqq#fidnandhYHdWcXxpYCc%2FJ2FgY2RwaXEnKSdpamZkaWAnPydgaycpJ3ZwZ3Zmd2x1cWxqa1BrbHRwYGtgdnZAa2RnaWBhJz9jZGl2YCknZHVsTmB8Jz8ndW5aaWxzYFowNFVvNjIyTnZpTVdhZ2RVYlFPXG9RbX9NNmMwYXE0SzRzTjJJUHU1dG01fEtWZHdtY18za2NnQjJDQ2ltPU5JfVNuc2FIUkswajNIZjFTYWQzS01kVmtkUzU1RjdWZ2k9X3YnKSdjd2poVmB3c2B3Jz9xd3BgKSdnZGZuYndqcGthRmppancnPycmY2NjY2NjJyknaWR8anBxUXx1YCc%2FJ3Zsa2JpYFpscWBoJyknYGtkZ2lgVWlkZmBtamlhYHd2Jz9xd3BgeCUl
```

### 5.2 逐项对比（基准 vs 我们）

| 字段 | 基准实际值 | 我们的代码行为 | 差异 |
|---|---|---|---|
| PayPal 链接 | `paypal.com/agreements/approve?ba_token=BA-xxx` | 同格式 | ✅ 一致 |
| cs_id | `cs_live_a18L...` | `cs_live_...` | ✅ 一致 |
| **结算国家** | **DE（德国）** | PayPal 强制 `"US"` | ❌ **我们写死了 US** |
| **币种** | **EUR** | PayPal 强制 `"USD"` | ❌ **我们写死了 USD** |
| Stripe Redirect | `pm-redirects.stripe.com/authorize/acct_xxx/sa_nonce_xxx` | 同格式 | ✅ 一致 |
| Stripe Hosted URL | `checkout.stripe.com/c/pay/cs_live_xxx#fidna...` (长 hash) | 同格式 | ✅ 一致 |

### 5.3 核心发现：目标网站不强制 PayPal=US！

虽然 HTML 前端 `billingCountry` input 写死 `value="US" readonly`，
但实际运行结果却是 **DE + EUR**。

可能原因：
1. **后端从 token JWT 解析出账号地区**（如 DE），自动覆盖前端参数
2. **后端根据 token 的 OpenAI profile.country 决定结算国家**

我们的 `extract_email_from_token()` 只提取了邮箱，没提取 `profile.country`。

### 5.4 我们的关键 Bug：effective_country() 强制 US

```python
# app.py:550-556 当前代码
def effective_country(req: LongLinkRequest) -> str:
    link_type = normalize_link_type(req.link_type)
    if link_type == "paypal":
        return "US"  # ← BUG：不管账号是 DE/JP/BR 都强制 US
    ...
```

应该改为：从 token 解析账号所属国家，paypal 也允许非 US 地区。
