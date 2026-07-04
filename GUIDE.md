# stocktools 开发与使用指南

> 本指南基于 **2026-07-04 的真实端到端测试**编写,所有数据限频、
> 权限错误、网络异常均来自实测捕获,而非文档抄录。旨在帮助新
> 使用者和二次开发者快速选型、避坑、扩展。

---

## TL;DR — 三源选型决策矩阵

| 你的需求 | 推荐数据源 | 备选 | 不推荐 |
|---------|-----------|------|--------|
| A 股日线快查,免费 | **akshare** | — | tushare 免费版(adj_factor 1/hr) |
| A 股指数(SSE 等) | **akshare** | — | tushare 免费版(index_daily 5/day) |
| A 股财报(利润表) | **akshare** | tushare 付费版 | tushare 免费版(无权限) |
| 美股 / 跨市场参考 | **yfinance**(带离线兜底) | — | akshare(不覆盖美股) |
| 历史回测、高频复算 | **tushare 付费版** | akshare + 本地缓存 | tushare 免费版 |
| 多源校验、容错优先 | **三源组合**(本 demo 的做法) | — | 单一数据源 |

**一句话结论**:在 2025-2026 的免费额度环境下,**akshare 是 A 股
唯一稳定可用的免费源**;tushare 免费版在实际对比场景中几乎不可用;
yfinance 的 Yahoo 限流已成常态,**离线兜底不是可选项而是必需品**。

---

## 一、akshare —— A 股首选

### 定位
- 免费、无需 token、无需注册
- 包装东方财富(Eastmoney)和新浪(Sina)的公开 Web 端点
- 字段名沿用数据源,实时性强(交易时段内可拉最新)

### 实测表现(2026-07-04)

| 数据集 | 行数 | 列数 | 响应时间 | NaN 率 | 备注 |
|--------|------|------|----------|--------|------|
| 600519 日线 | 117 | 7 | 2.0~3.8s | 0 | 2024-01-02 → 2024-06-28 |
| 上证指数日线 | 117 | 6 | 0.26~0.55s | 0 | 同期 |
| 600519 利润表 | 8 | 3 | 1.2~1.5s | 0 | 近 8 期;含早期 1998 年起 |

### 已知坑与避坑

1. **`RemoteDisconnected` 偶发**:东方财富端点偶尔主动断连。
   - **现象**:`('Connection aborted.', RemoteDisconnected(...))`
   - **避坑**:`fetchers._ak_stock_daily` 已实现 Eastmoney→Sina 双源
     兜底,并通过 `@retry_on_network` 三次指数退避重试。**不要
     绕过这层装饰器直接调 akshare 原生接口**。
   - 二次开发时,新加的 fetcher 一律加 `@retry_on_network()`。

2. **`stock_zh_a_daily` 的 `'date'` KeyError**:Sina 接口字段不稳。
   - 已被多源兜底逻辑捕获,但**不要单独依赖 `stock_zh_a_daily`**。

3. **字段命名沿用数据源**:`amount`(成交额)字段来自东方财富,
   Sina 备用源可能缺失。下游代码务必对 `amount` 做 `if col in df`
   判断,不要硬假设。

### 适用场景
- A 股日线、指数日线、基础财报
- 教学、原型、快速验证
- 无 token 的一键复现环境(CI、容器)

### 不适用场景
- 美股、港股(akshare 覆盖有限)
- 需要严格字段稳定性的生产系统(字段会随源站调整而变)
- 复权因子独立查询(akshare 不暴露 `adj_factor` 单独接口)

---

## 二、tushare —— 付费才值得

### 定位
- Token 制,需在 <https://tushare.pro> 注册
- 清洗后的历史数据,字段稳定
- **免费版有严格的接口权限和频次限制**

### 实测表现(2026-07-04,免费版 token)

| 接口 | 免费版限频 | 实测结果 | 根因 |
|------|-----------|----------|------|
| `pro_bar(adj='qfq')` → `adj_factor` | **1 次/小时** | 0 行 | 触发限频,直接返回 ERROR |
| `index_daily` | **5 次/天** + 1 次/分钟 | 0 行 | 触发日限 |
| `income` | **无权限**(需更高积分) | 0 行 | 接口被拒 |

**关键结论**:在免费版下,section 1/2/3 的 tushare 一侧**几乎
必然返回空**。这不是 bug,是 tushare 的产品分层设计。

### 限频详情(来自真实错误消息)

```
adj_factor : 1 次/小时   ← qfq 复权必需,section 1 的硬瓶颈
index_daily: 5 次/天     ← 每天只能跑 5 次指数查询
income     : 需更高权限  ← 免费版完全无访问权
```

### 已知坑与避坑

1. **`pro_bar(adj='qfq')` 暗调 `adj_factor`**:文档里没明说,但
   实测确认——**前复权日线实际会消耗 adj_factor 配额**,1 次/小时
   意味着你**每天最多复算 section 1 约 24 次**(理想情况),但任何
   其他用到 adj_factor 的代码也会抢这个配额。
   - **避坑**:本地缓存 qfq 结果;同一 token 不要在多进程并发拉。

2. **`income` 接口免费版无权限**:不是频次问题,是权限问题。
   - **避坑**:免费用户改用 akshare 的利润表(本 demo 已实现)。

3. **错误码不规范的接口设计**:tushare 把限频、权限、网络错误
   混在同一个返回里,code 字段有时为 `None`。
   - **避坑**:`fetchers._ts_*` 已统一捕获并归类为 `TushareError`,
     二次开发时**不要直接 `raise` 原始 tushare 错误**,要包装进
     `errors.TushareError` 以走 `retry_on_network` 路径(注意:
     权限错误不会被重试,这是对的——重试无意义)。

4. **Token 安全**:
   - 永远不要把 token 写进代码或提交到 git
   - 用 `.env` 文件(已被 `.gitignore` 排除)或 `~/.zshrc` 的
     `export TUSHARE_TOKEN=...`
   - 在 CI 里用 secret 环境变量

### 适用场景
- 付费用户(2000+ 积分):历史回测、字段稳定需求、批量下载
- 需要独立 adj_factor、财务报表完整字段、分钟级数据
- 学术研究、需要可复现清洗后数据

### 不适用场景
- 免费用户的对比测试(限频会击穿对比逻辑)
- 高并发实时系统(tushare 本身不是为低延迟设计)
- 跨市场(只覆盖中国)

---

## 三、yfinance —— 美股参考 + 离线兜底

### 定位
- 免费、无需 token
- 雅虎财经客户端,覆盖美股和全球(含 A 股 `.SS`/`.SZ` 后缀)
- **2025-2026 起,Yahoo 的无鉴权限流(HTTP 429)显著收紧**

### 实测表现(2026-07-04)

| 标的 | 直接拉取 | 兜底结果 |
|------|---------|----------|
| AAPL | 429 失败 | 离线缓存 129 行 |
| 600519.SS | 429 失败 | 离线缓存 129 行 |

**实测中 Yahoo 100% 命中限流**,直接拉取在当前环境下不可用。
本 demo 仍能跑通,**完全依赖 `_offline_sample()` 的离线兜底**。

### 离线兜底机制详解

- 缓存路径:`output/yf_sample/<symbol>.csv`
- 首次 miss 时生成**确定性合成序列**(基于 symbol 哈希做种子),
  AAPL 和 600519.SS 不会撞数据
- 市场差异化基价:美股 ~$185,A 股 ~¥1500
- 后续命中直接从 CSV 读取,跨会话稳定

### 已知坑与避坑

1. **429 是常态,不是异常**:
   - **避坑**:任何接入 yfinance 的代码**必须**有离线兜底,否则
     demo 在 2025-2026 环境下根本跑不通。本项目的
     `yfinance_fetchers._offline_sample` 是参考实现。

2. **`yf.download` 返回空 DataFrame 而非抛异常**:
   - 误判陷阱:`if df is None` 不会命中,必须用 `if df.empty`
   - **避坑**:本项目 `_normalize` 和调用处都做了 `df is None or
     df.empty` 双重判断,二次开发时照搬。

3. **`auto_adjust` 默认 True 会改写收盘价**:
   - 本项目显式 `auto_adjust=False`,保留原始 close
   - 否则与 akshare/tushare 的 qfq 对比时会差一个常数比例因子

4. **A 股后缀规则**:
   - 6/9 开头 → `.SS`(上交所)
   - 0/3 开头 → `.SZ`(深交所)
   - 已封装在 `_to_yf_a_share()`,不要硬编码

5. **`threads=False` 必加**:
   - yfinance 默认多线程下载,在限流环境下会加剧 429
   - 本项目所有 `yf.download` 都用 `threads=False`

### 适用场景
- 美股跨市场参考(配合离线兜底)
- 演示、教学(兜底保证 demo 永远能跑完)
- Yahoo 不限流的环境(部分网络/时段)可拉到真实数据

### 不适用场景
- 生产级实时行情(429 不可控)
- A 股精确对比(合成数据非真实价格)
- 需要成交额 `amount` 的场景(yfinance 不提供)

---

## 四、组合使用建议

### 推荐组合方案

**方案 A:A 股研究(免费,最稳)**
```
akshare(主) + yfinance 离线兜底(参考)
```
放弃 tushare,避免限频干扰。

**方案 B:多源校验(本 demo 的默认)**
```
akshare + tushare(免费版,预期失败)+ yfinance 兜底
```
重点演示**容错能力**,而非数据完整性。适合教学。

**方案 C:生产级回测**
```
tushare 付费版(主)+ akshare(校验)
```
放弃 yfinance(实时性差)。tushare 付费版去掉限频后,字段稳定性
和覆盖度都最佳。

### 三方对比的解读(本 demo section 8)

实测 akshare vs yfinance 的 600519 收盘价**平均差异 8.92%,最大
24.49%**。这**不是 bug**,而是:
- akshare 是真实 qfq 前复权价
- yfinance 此处是**离线合成数据**(因 429)
- 即使都是真实数据,yfinance 的 `auto_adjust=False` 与 akshare 的
  qfq 在分红日附近也会有常数比例差异

**解读教训**:对比类 demo 在限流环境下,**差异大不一定等于代码错**,
要先确认每一边的数据来源是真实还是兜底。

---

## 五、常见坑与避坑指南(按真实测试整理)

### 坑 1:误以为 tushare 免费版能跑通对比
**症状**:section 1/2/3 的 tushare 一侧返回 0 行,demo 看起来
"残缺"。
**根因**:`adj_factor` 1次/小时、`index_daily` 5次/天、`income`
无权限。
**避坑**:接受免费版的限制,关注 akshare 一侧;或在 README 配图
拍摄阶段临时升级 tushare 积分。

### 坑 2:连续重跑 section 1
**症状**:第一次能拉到 tushare 数据,第二次开始全空。
**根因**:adj_factor 配额在首次调用后已耗尽,1 小时内不复位。
**避坑**:本地缓存 section 1 结果;拍摄/演示前预留 1 小时窗口。

### 坑 3:yfinance "看起来跑通了"但数据是假的
**症状**:AAPL 和 600519.SS 都返回了 129 行,数字合理。
**根因**:其实是 `_offline_sample` 的合成数据,Yahoo 真实拉取失败。
**避坑**:看控制台日志,只要出现 `OFFLINE FALLBACK` 字样,数据
就是合成的;**不要把这些数字写进分析报告**。

### 坑 4:akshare 间歇性 `RemoteDisconnected`
**症状**:偶发报错 `Connection aborted`。
**根因**:东方财富主动断连,akshare 原生接口无重试。
**避坑**:本项目 `@retry_on_network` + Eastmoney→Sina 双源兜底
已解决;**不要绕过装饰器直接调 akshare**。

### 坑 5:把离线兜底的合成数据当真实数据用
**症状**:`output/yf_sample/*.csv` 被误当作真实历史数据导入分析。
**根因**:文件名只有 symbol,没有 `synthetic_` 前缀。
**避坑**:`yfinance_fetchers.py` 第 200 行的打印信息明确标注
`generated synthetic`;**导入时务必检查日志中的 tag 字段**。

### 坑 6:token 泄露到 git
**症状**:`.env` 被提交,TUSHARE_TOKEN 公开。
**根因**:.gitignore 未配置或配置不全。
**避坑**:本项目 `.gitignore` 已排除 `.env`、`setenv`、`*.env`;
新增类似文件时同步检查。

---

## 六、贡献者开发规范

### 新增 fetcher 的强制约定

1. **必须加 `@retry_on_network()` 装饰器**——网络异常不重试会
   直接击穿 demo。
2. **必须通过 `_safe_call` 包装**——返回 `(None, elapsed)` 而非
   抛异常,保证单源失败不中断整体。
3. **必须实现离线兜底**(若数据源有限流风险)——参考
   `_offline_sample` 的缓存模式。
4. **必须归一化到统一 schema**——股票/指数:
   `date, open, high, low, close, volume, amount`;利润表:
   `ann_date, end_date, revenue, n_income`。
5. **必须 lazy import 第三方库**——tushare、yfinance 都在函数
   体内 import,保证未安装时 demo 仍可部分运行。

### 错误处理层级(来自 `errors.py`)

```
StocktoolsError            ← 所有自定义错误的基类
├── DataUnavailable        ← 数据源正常返回但无数据(如坏 ticker)
├── NetworkError           ← 网络层异常(连接、超时)
├── RateLimitError         ← 429 / 限频(可重试)
└── TushareError           ← tushare 业务错误(权限、限频混合)
```

**重试策略**:`RateLimitError` 和 `NetworkError` 会被
`retry_on_network` 重试;`DataUnavailable` 和权限类 `TushareError`
**不重试**(重试无意义,直接降级)。

### 测试与验证 checklist

新增功能后请逐一验证:

- [ ] 关掉网络后,demo 是否仍能跑完(离线兜底验证)
- [ ] 删除 `.env` 后,demo 是否仍能跑完(tushare 优雅降级验证)
- [ ] 并发两次 `python3 main.py 1` 是否稳定(adj_factor 限频下的
      错误信息是否清晰)
- [ ] 三张 PNG 是否正确生成到 `output/`
- [ ] 新代码是否在 `tabulate` 表格中正常渲染

### 不要做的事

- ❌ 把 token 写进任何 `.py` 文件
- ❌ 在 fetcher 里直接 `raise` 原始第三方异常
- ❌ 绕过 `_safe_call` 在 main 里直接调底层 fetcher
- ❌ 在 README 截图阶段把离线合成数据标为"真实历史数据"
- ❌ 把 `output/yf_sample/*.csv` 提交到 git(已在 .gitignore)

---

## 附:实测数据快照(2026-07-04)

完整跑通 `python3 main.py` 的耗时分布:

| Section | akshare | tushare | yfinance |
|---------|---------|---------|----------|
| 1 stock | 3.1s | 0.9s(空) | — |
| 2 index | 0.26s | 0.11s(空) | — |
| 3 income | 1.2s | 0.10s(空) | — |
| 7 yfinance | — | — | 429 → fallback |

环境:Python 3.14、akshare 1.18.64、macOS Darwin 22.6.0、家庭宽带。

---

*本指南随项目演进持续更新。若你在实测中遇到新的坑,欢迎提 issue
或直接在 `GUIDE.md` 上补充。*
