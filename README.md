# 宏观仪表盘 (MacroView)

中国视角全球大类资产宏观量化仪表盘，全部基于公开数据源（国家统计局 / 人民银行 / 中国货币网 / 中债 / 东方财富 / CBOE / 纽约联储 / 美国商务部 / 美联储 H.4.1，支持可选 FRED API Key 补齐）。

> 完整产品与信号规格见 [SPEC.md](SPEC.md)。

---

## 一句话定位

**「公开数据采集 → 信号合成与牛熊流动性评估 → 观点映射 → 每日简报」** —— 给投顾 / 个人及机构投资者提供中国视角的全球资产配置决策参考。

---

## 技术架构

```text
前端（React + Vite）
   │  GET /api/v1/dashboard, /api/v1/bull-liquidity, /api/v1/liquidity-proxy, /api/v1/brief
   ▼
后端（FastAPI，本地 uvicorn 或 Vercel Python Serverless api/index.py）
   │  TTL 缓存 + 并发补充 + 统一 signal_engine 评分
   ▼
数据层（data/public_snapshot.json & data/bull_liquidity.json）
   └─ scripts/refresh_all.py（或 GitHub Actions 每日北京时间 17:00 定时刷新）
```

---

## 核心 API 端点

| API 端点 | 说明 |
|---|---|
| `GET /api/v1/dashboard` | 统一全景接口（`?refresh=true` 可跳过缓存强制刷新） |
| `GET /api/v1/overview` | 顶层决策锚点（RISK ON/OFF、置信度、总分、仓位建议） |
| `GET /api/v1/bull-liquidity` | A股牛市 / 熊市流动性 8 条条件及所处阶段 |
| `GET /api/v1/bull-liquidity/status` | 本地刷新任务状态 |
| `GET /api/v1/china-core` | 中国内核（PMI、CPI/PPI、社融、M1-M2、LPR、中债、GC001、两融余额） |
| `GET /api/v1/global-macro` | 全球宏观（美国 ISM PMI、核心 PCE、CPI、联邦基金利率、H.4.1、ON RRP） |
| `GET /api/v1/fx-liquidity` | 美元与流动性（DXY、中美利差、USD/CNH、USD/JPY） |
| `GET /api/v1/assets` | 全球核心资产（标普500、纳斯达克、沪深300、恒指、日经、黄金、原油、美债） |
| `GET /api/v1/risk` | 波动率与风险（VIX、MOVE、高收益债 OAS、TED 替代利差、50ETF 波动率） |
| `GET /api/v1/vix-history` | VIX 历史曲线（有 FRED Key 走 FRED，否则自动走 CBOE 公开 CSV） |
| `GET /api/v1/liquidity-proxy` | 全球与中国流动性代理序列 |
| `GET /api/v1/events` | 未来 7–90 天央行会议与宏观数据发布时间窗口 |
| `GET /api/v1/brief` | 每日简报 Markdown 与摘要 |
| `GET /api/v1/health` | 服务、快照生成时间及快照新鲜度 |

> `POST /api/v1/bull-liquidity/refresh` 只允许本机请求或带 `X-Refresh-Token` 的受信请求；Vercel Serverless 不运行后台刷新，请从 GitHub Actions 手动触发 `Update Macro Data` 工作流。

---

## 信号合成规则（5 因子）

每因子打分 `-2` 到 `+2`，缺失因子不参与分母稀释总分，按有效权重归一化后映射到权益/债/金/现仓位：

| 因子 | 权重 |
|---|---:|
| 中美利差 | 20% |
| M1-M2 剪刀差 | 25% |
| VIX | 15% |
| 北向资金 | 15% |
| 高收益债利差 | 25% |

---

## 本地开发与运行

### 1. 安装 Python 依赖并刷新数据

```bash
pip install -r requirements.txt
python scripts/refresh_all.py          # 先拉取 public_snapshot.json，再计算 bull_liquidity.json
# python scripts/refresh_all.py --push # 刷新后自动提交推送到 GitHub
```

### 2. 启动后端

```bash
uvicorn backend.main:app --reload --port 8000
```

### 3. 启动前端

```bash
cd frontend
npm install
npm run dev
```

### 4. 运行单元测试

```bash
python -m unittest discover -s backend -p "test_*.py" -v
```

---

## 部署

- **Vercel**：[vercel.json](vercel.json) 已配置前端静态构建（`frontend/package.json`）与后端 Serverless 入口（[api/index.py](api/index.py)）。
- **定时数据更新**：[.github/workflows/update-data.yml](.github/workflows/update-data.yml) 每日北京时间 17:00 开始刷新，也支持手动触发。校验后推送；若仅刷新时间变化则跳过提交。行情按实际报价日期展示。
- **PR 自动检查**：[.github/workflows/ci.yml](.github/workflows/ci.yml) 运行后端单元测试、快照结构检查和前端生产构建。

### 环境变量

复制 `.env.example` 为后端运行目录下的 `.env`，按需填写：`FRED_API_KEY`（可选）、`CORS_ORIGINS`、`CACHE_TTL_SECONDS`、`BULL_LIQUIDITY_REFRESH_TOKEN` 和告警 Webhook。跨域部署时，将 [frontend/.env.example](frontend/.env.example) 复制为 `frontend/.env.local` 并设置 `VITE_API_URL`。不要把真实密钥提交到仓库。GitHub Actions 告警使用仓库 Secret `ALERT_WEBHOOK_URL`；生产环境应将 `CORS_ORIGINS` 限制为实际前端域名。

**美元与流动性 K 线**：后端设置 `FRED_API_KEY` 后，会优先走 [FRED 官方历史数据 API](https://fred.stlouisfed.org/docs/api/fred/series_observations.html)。未配置、API 请求失败或无有效数据时，使用同一序列的公开 CSV，再退回官方历史数据表。数据单位和 K 线计算不变。

本地从仓库根目录启动。若已将密钥填入根目录的 `.env`，请用 `uvicorn backend.main:app --reload --port 8000 --env-file .env` 显式加载；若已设置进程环境变量，则无需 `--env-file`。线上部署请在后端托管平台的环境变量中设置，不要将密钥写入前端变量或提交到 GitHub。

### 数据口径与限制

- 两融数据来自东方财富融资融券账户统计，快照保留融资余额、融券余额、合计余额及最近 1,300 个交易日历史（约五年）；K 线支持日、周、月周期，可缩放查看历史。页面按实际指标日期展示，数据通常滞后交易日。
- 事件日历中的央行议息日为已录入日程，常规经济数据发布日期是按历史规律估算的窗口，不能替代发布机构的正式日历。
- 顶层 `updated_at` 表示快照生成时间，不代表所有指标同日更新；请以每张指标卡片的日期和来源为准。
- 两融余额目前用于展示和趋势观察，不纳入现有五因子仓位模型。
- A股流动性面板补充融资余额近 20 个交易日涨跌及历史分位、人民银行社融存量分项同比、沪深 A 股周度市场宽度。市场宽度使用具有 `stk_factor_pro` 权限的 Tushare Pro 令牌，本地设为 `TUSHARE_TOKEN`，线上用同名 GitHub Actions Secret。无令牌时继续刷新其余指标。
- 本地也可用 NewTruView 日线计算市场宽度。在根目录 `.env` 填写 `NEWTRUVIEW_TOKEN`，并设 `NEWTRUVIEW_ENABLE=1` 后更新回测。该数据商要求 HTTP 和查询参数鉴权。限时数据卡首次成功取数后开始计时，默认关闭。
- 宽基 ETF 面板显示 6 只样本的总份额及 1、5、20 个交易日变化，按 NewTruView 与交易所的份额数据比较。货币与社融面板优先用 NewTruView 的 M1、M2 存量和同比，缺少新月时从国家统计局补齐。社融优先采用人民银行更新到的最新月份，扣除政府债券后的同比由央行公布的分项余额计算。
- 牛熊历史回测优先用数据的 `available_date`。没有发布日期的月度或季度宏观观测延至下一月月末，历史修订值仍可能影响结果。观测指标对照使用次月首个交易日收盘起算的沪深 300 后续 1、3、6 个月收益与最大回撤。


### 美联储利率历史

- 全球宏观区的阶梯线展示 1982 年 9 月以来的政策目标利率，2008 年 12 月起显示目标上下限；实际联邦基金利率使用自 1954 年 7 月起的 FRED 月均值。
- 调息表按美国生效日列出目标变动，不计维持利率不变的会议。1994 年前的单点目标为 FRED 历史重建。
- `python scripts/fetch_fed_policy_history.py` 从 FRED 公开 CSV 更新快照（无需 API 密钥）；已接入 `scripts/refresh_all.py`，下载失败时保留上次快照。

### 宏观事件日历每日刷新

与现有 GitHub Actions 数据任务共用北京时间每日 17:07 的刷新流程。也可单独在本地运行
`python scripts/fetch_macro_calendar.py`（`--dry-run` 仅检查）；数据写入 `data/macro_events.json`。
读取华尔街见闻公开财经日历，覆盖近14天与未来31天的中美英欧日重点数据和央行事件；
日本央行数字缺失时尝试从官方决议 PDF 提取政策目标。无需新增 API 密钥。
日程尚未获官方确认时标为预计；预测只保存公布前看到的快照，不能用公布后的预测反推市场共识。
已有核实的官方结果、人工来源与严格口径的预期比较不被覆盖；缺值和异常时不编造。
请求失败时保留上次快照，并在运行日志注明；若本日未有新事件或信息变化，不重复提交空更新。
美国晚间公布的结果通常在下一次每日任务同步。需要更快时可手动运行刷新。
