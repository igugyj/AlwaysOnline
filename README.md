# AlwaysOnline

基于 GitHub Actions 的个人自动化工具集：通过邮件心跳确认“人还活着”，并定时抓取公开通知、按订阅汇总发送邮件。

项目包含三个彼此独立的业务模块：

| 模块 | 用途 | 入口 |
| --- | --- | --- |
| 邮件保活 | 定期发询问邮件，检测白名单回信，更新远程仓库状态区块 | `python -m keepalive` |
| 教务处通知爬虫 | 抓取成都信息工程大学教务处四个栏目，按订阅发信 | `python -m web_crawler` |
| 气象人才招聘爬虫 | 抓取中国气象局人才交流中心“通知公告”，按订阅发信 | `python -m cma_crawler` |

三个业务模块互不导入，只共享底层基础设施；每个爬虫独立发信、独立保存状态，互不影响。

---

## 架构

```
AlwaysOnline/
├── .github/workflows/
│   ├── alive.yml                 # 保活定时任务（每周）
│   └── web-crawler.yml           # 两个通知爬虫的定时任务（每天两次）
├── src/
│   ├── common/                   # 底层共享：环境变量、时间、邮箱、SMTP 连接
│   ├── crawler_common/           # 爬虫通用：HTTP、模型、订阅解析、状态、汇总邮件
│   ├── keepalive/                # 保活业务包
│   ├── web_crawler/              # 教务处爬虫业务包
│   │   └── sources/jwc/          # 教务处页面解析与采集
│   └── cma_crawler/              # 气象人才招聘爬虫业务包
├── scripts/
│   ├── run_local.py              # 本地保活入口
│   ├── probe_imap.py             # IMAP 连通性探路
│   └── probe_smtp.py             # SMTP 连通性探路
├── tests/
├── .env.example
├── pyproject.toml
├── uv.lock
└── README.md
```

依赖方向：

```
keepalive ────────┐
web_crawler ──────┼──> common / crawler_common
cma_crawler ──────┘
```

- 业务包之间**零导入**；需要修改保活逻辑、教务处解析或气象人才解析时，只改对应包。
- 共享层不反向依赖任何业务包。
- 配置在运行时通过 `load_config(env)` 读取，不在模块导入时要求环境变量。
- Python 3.13，依赖由 `uv` 管理。

---

## 邮件保活

入口为 `src/keepalive/`，由 `.github/workflows/alive.yml` 每周运行一次。

### 工作原理

```
1. 读取 state.json
2. IMAP 查控制邮箱收件箱，取上一轮之后到达的邮件
3. SMTP 向白名单每个邮箱发一封询问邮件
4. 匹配回信：发件人在白名单 + 非自己发出 + 未处理过
5. 命中则写 Active；未命中则写 Inactive 并累计静默周数
6. 替换目标文件标记区块内的 callout
7. 裁剪并保存 state.json
```

- **一个 Gmail 控制邮箱**负责收信和发信，收发同一账号。
- **白名单邮箱**中任意一个回信即可，回信统一落到控制邮箱收件箱，内容不限。
- **目标文件**只修改 `<!-- alive_start -->` 与 `<!-- alive_end -->` 之间的内容，标记之外不动。
- 流程是先查收件箱、再发新询问，避免本轮询问邮件混入本轮匹配。
- 回信匹配同时要求：发件人在白名单内、`Message-ID` 不在 `sent_message_ids` 中、UID 不在 `processed_uids` 中。

本项目只针对 Gmail 个人账户设计（应用密码认证），其他邮箱服务商未做适配；如需 Outlook、自建邮箱等方案，请自行 fork 改造。

### 目标文件效果

命中时：

```markdown
<!-- alive_start -->

> [!NOTE]
> Active · within 1 week

<!-- alive_end -->
```

未命中时：

```markdown
<!-- alive_start -->

> [!WARNING]
> Inactive · 3 weeks ago

<!-- alive_end -->
```

时间描述按 52 周进年、4 周进月、余数为周，例如 `1 year 1 month 1 week ago`。

---

## 通知爬虫

两个爬虫共用 `.github/workflows/web-crawler.yml` 和同一份 `CRAWLER_SUBSCRIPTIONS` 配置，但业务代码、发信和状态完全独立。

### 共享订阅规则

`CRAWLER_SUBSCRIPTIONS` 是 JSON 字典，键为邮箱，值为该邮箱订阅的模块列表：

```dotenv
CRAWLER_SUBSCRIPTIONS='{"alice@example.com": ["notice", "teaching", "cma"], "bob@example.com": ["competition", "innovation"]}'
```

支持的全部模块 key：

| key | 含义 | 所属爬虫 |
| --- | --- | --- |
| `notice` | 教务处通知公告 | 教务处爬虫 |
| `teaching` | 教务处教学运行 | 教务处爬虫 |
| `competition` | 教务处学科竞赛 | 教务处爬虫 |
| `innovation` | 教务处创新创业训练计划 | 教务处爬虫 |
| `cma` | 气象人才招聘通知公告 | 气象人才爬虫 |

- 每个爬虫只保留自己负责的模块；同一收件人同时订阅 `notice` 和 `cma` 时，会分别收到两封主题不同的邮件。
- 每个邮箱只会收到自己订阅模块的新通知；没有匹配的新通知时不发信。
- 未知模块会启动报错；模块列表会去重，空列表表示该邮箱暂不接收。
- 发件人均为 `Web_Crawler <CONTROL_EMAIL>`，复用 `CONTROL_EMAIL`、`CONTROL_PASS`、`SMTP_HOST`、`SMTP_PORT`。
- 两个爬虫的通用行为一致：
  - 首次运行会把采集到的现有通知当作新通知发送给对应订阅者；发送成功后才写入状态。
  - 首次运行没有匹配订阅者时不发信，但仍把已采集通知记入状态，避免以后新增订阅时补发历史通知。
  - 之后只发送状态中不存在的新 URL。
  - 默认不访问通知链接的详情页，直接使用列表页的标题和日期；设置 `CRAWLER_FETCH_DETAIL=true` 后才会抓详情页补全标题、日期和摘要，单篇详情页失败不阻断发信。
  - 所有收件人发送成功后才推进对应状态文件；发送失败则保留旧状态，下次重试。
  - `CRAWLER_DRY_RUN=true` 只打印预览，不发信也不写状态。

### 教务处通知爬虫

代码位于 `src/web_crawler/`，状态文件 `crawler_state.json`。

固定只抓取以下四个模块，其他栏目忽略：

| 模块 | 页面 | 来源 |
| --- | --- | --- |
| `notice` | 通知公告 | 首页栏目 + `tzgg.htm` |
| `teaching` | 教学运行 | 首页栏目 + `tzgg/jxyx.htm` |
| `competition` | 学科竞赛 | 首页栏目 + `cxcy/xkjs.htm` |
| `innovation` | 创新创业训练计划 | 首页栏目 + `cxcy/cxcyxljh.htm` |

- 每轮合并首页栏目和专属列表页，并按 URL 去重。
- 只接受 `*.cuit.edu.cn` 上的文章链接；学科竞赛与创新创业训练计划首页没有 `panel-body` 包裹时，解析器会兼容相邻兄弟节点结构。
- 默认只抓首页栏目和列表页；设置 `CRAWLER_FETCH_DETAIL=true` 后才对新通知抓详情页补全标题、日期和摘要。
- 邮件主题：`[Web_Crawler] 教务处新通知（YYYY-MM-DD，N 条）`。
- 可选配置：`CRAWLER_MAX_PAGES`（默认 2）、`CRAWLER_MAX_SEEN`（每模块状态上限，默认 5000）、`CRAWLER_STATE_FILE`（默认 `crawler_state.json`）、`CRAWLER_FETCH_DETAIL`（默认 `false`）、`CRAWLER_TIMEOUT`（默认 20 秒）。

运行：

```bash
PYTHONPATH=src uv run python -m web_crawler
```

### 气象人才招聘爬虫

代码位于 `src/cma_crawler/`，状态文件 `cma_state.json`，只抓取中国气象局人才交流中心网站（`http://zp.cmatec.cn/GZBM/home.do`）的“通知公告”。

抓取规则：

- 总数接口：`GET /GZBM/paste.do?template=homeload.htm&ggmc=`。
- 列表接口：`POST /GZBM/paste.do?template=loadIndexArticle.htm`，表单字段 `start`、`limit`、`ggmc=`，每页 16 条，最多抓 `CMA_MAX_PAGES` 页（默认 10）；末页空 `li` 自动跳过。
- 默认不访问详情页，直接使用列表页的标题和日期；设置 `CRAWLER_FETCH_DETAIL=true` 后才对新增通知（首次运行视为全部新增）请求 `GET /cms/preview/article.do?id=<id>`，取第一个 `h1` 为标题、第二个 `h1` 为发布日期时间、`div.zw_top_top_neirong` 为摘要。
- 链接规范化为 `http://zp.cmatec.cn/cms/preview/article.do?id=<id>`，按 URL 去重。
- 邮件主题：`[Web_Crawler] 气象人才招聘新通知（YYYY-MM-DD，N 条）`。
- 邮件主题和邮件内日期使用 UTC+8。

可选配置：`CMA_MAX_PAGES`（默认 10）、`CMA_STATE_FILE`（默认 `cma_state.json`）；共享配置 `CRAWLER_FETCH_DETAIL`（默认 `false`）、`CRAWLER_MAX_SEEN`、`CRAWLER_DRY_RUN`、`CRAWLER_TIMEOUT`、`LOG_LEVEL`。

运行：

```bash
PYTHONPATH=src uv run python -m cma_crawler
```

---

## 配置

### 获取 Gmail 应用密码

Gmail 个人账户不能用登录密码做 SMTP/IMAP 认证，必须生成应用密码，且前提是账户已开启两步验证（2FA）。

1. 访问 <https://myaccount.google.com/security>，登录并确认已开启“两步验证”。
2. 访问 <https://myaccount.google.com/apppasswords>。
3. 输入名称（如 `AlwaysOnline`）并创建，复制显示的 16 位密码，填入 `CONTROL_PASS`（只显示一次）。

同时确认 IMAP 已开启：Gmail 网页版 → 设置 → 查看所有设置 → 转发和 POP/IMAP → **启用 IMAP**（默认关闭，不启用则收信失败）。

### 本地 `.env`

从 `.env.example` 复制一份：

```bash
cp .env.example .env
```

所有可用环境变量：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CONTROL_EMAIL` | 必填 | 控制邮箱地址，负责收信和发信 |
| `CONTROL_PASS` | 必填 | 控制邮箱应用密码（16 位），不是登录密码 |
| `IMAP_HOST` / `IMAP_PORT` | `imap.gmail.com` / `993` | IMAP 服务器 |
| `SMTP_HOST` / `SMTP_PORT` | `smtp.gmail.com` / `465` | SMTP 服务器；465 走 SSL，其他端口走 STARTTLS |
| `WHITELIST_EMAILS` | 空 | 逗号分隔的保活白名单 |
| `REMOTE_REPO` | 必填 | 保活目标仓库，格式 `owner/repo` |
| `REMOTE_FILE` | `alive.txt` | 保活目标文件 |
| `REMOTE_BRANCH` | `main` | 目标分支 |
| `REMOTE_TOKEN` | 必填 | 目标仓库 PAT，需 Contents 读写权限 |
| `REMOTE_BLOCK_START` / `REMOTE_BLOCK_END` | `<!-- alive_start -->` / `<!-- alive_end -->` | 目标文件标记行 |
| `MAX_SENT_IDS` / `MAX_PROCESSED_UIDS` | `30` / `100` | 保活状态保留条数上限 |
| `DRY_RUN` | `false` | 保活：`true` 时不写远程仓库，只打印 |
| `MAIL_DRY` | `false` | 保活：`true` 时不发询问邮件，只打印 |
| `CRAWLER_SUBSCRIPTIONS` | 必填 | 爬虫订阅 JSON 字典，见上文 |
| `CRAWLER_MAX_PAGES` | `2` | 教务处爬虫最多翻页数 |
| `CRAWLER_MAX_SEEN` | `5000` | 爬虫每个模块状态保留文章数上限 |
| `CRAWLER_STATE_FILE` | `crawler_state.json` | 教务处爬虫状态文件 |
| `CRAWLER_DRY_RUN` | `false` | 爬虫：`true` 时不发信也不写状态 |
| `CRAWLER_FETCH_DETAIL` | `false` | 爬虫：是否抓取详情页补全标题、日期和摘要 |
| `CRAWLER_TIMEOUT` | `20` | 爬虫 HTTP 超时秒数 |
| `CMA_MAX_PAGES` | `10` | 气象人才爬虫最多翻页数 |
| `CMA_STATE_FILE` | `cma_state.json` | 气象人才爬虫状态文件 |
| `LOG_LEVEL` | `INFO` | 日志级别 |

`.env` 已在 `.gitignore` 中，不会提交。

### GitHub Secrets 与 Variables

在仓库 `Settings -> Secrets and variables -> Actions` 中创建。

**Secrets（加密，适合凭据与个人信息）**

| 名称 | 说明 |
| --- | --- |
| `CONTROL_EMAIL` | 控制邮箱地址 |
| `CONTROL_PASS` | 应用密码（16 位） |
| `REMOTE_TOKEN` | 目标仓库 PAT |
| `WHITELIST_EMAILS` | 保活白名单（含真实邮箱，放 Secrets） |
| `CRAWLER_SUBSCRIPTIONS` | 爬虫订阅 JSON（不含外层单引号，含真实邮箱，放 Secrets） |

**Variables（明文，适合非敏感配置）**

| 名称 | 说明 |
| --- | --- |
| `IMAP_HOST` / `IMAP_PORT` | IMAP 服务器与端口 |
| `SMTP_HOST` / `SMTP_PORT` | SMTP 服务器与端口 |
| `REMOTE_REPO` / `REMOTE_FILE` / `REMOTE_BRANCH` | 保活目标仓库、文件、分支 |
| `MAX_SENT_IDS` / `MAX_PROCESSED_UIDS` | 保活状态保留条数（可选） |

`DRY_RUN`、`MAIL_DRY`、`CRAWLER_DRY_RUN` 在 workflow 中固定为 `"false"`。爬虫的分页数、状态文件名、超时上限等默认值可在 workflow 的 `env` 中调整。

### 日志脱敏

日志中的邮箱地址经 `mask_email` 处理，只显示首字符和域名，例如 `k***@gmail.com`。Message-ID 不写入日志；排查去重问题时查看对应状态文件中的 `sent_message_ids`、`processed_uids` 或已见 URL。

---

## 本地运行

安装依赖：

```bash
uv sync
```

运行全部测试：

```bash
uv run pytest tests/ -v
```

探路脚本（先确认邮箱能连上）：

```bash
uv run python scripts/probe_imap.py
uv run python scripts/probe_smtp.py
```

运行保活主流程：

```bash
uv run python scripts/run_local.py
# 或
PYTHONPATH=src uv run python -m keepalive
```

运行两个爬虫：

```bash
PYTHONPATH=src uv run python -m web_crawler
PYTHONPATH=src uv run python -m cma_crawler
```

本地安全调试建议：

- 保活按 `DRY_RUN` / `MAIL_DRY` 分档验证：

  | 档位 | `DRY_RUN` | `MAIL_DRY` | 验证内容 |
  | --- | --- | --- | --- |
  | 纯逻辑 | `true` | `true` | 查、匹配、生成文本，无副作用 |
  | 邮件链路 | `true` | `false` | 真发真收、白名单命中、去重 |
  | 端到端 | `false` | `false` | 真实写入目标仓库标记区块 |

- 爬虫本地调试使用 `CRAWLER_DRY_RUN=true`，并建议用临时 `CMA_STATE_FILE` / `CRAWLER_STATE_FILE` 避免改动真实状态。
- 不要在本地或日志中输出真实 `.env` 内容。

---

## GitHub Actions

| 工作流 | 定时（UTC） | 北京时间 | 行为 |
| --- | --- | --- | --- |
| `.github/workflows/alive.yml` | `32 10 * * 3`（每周三） | 每周三 18:32 | 运行 `python -m keepalive`，提交 `state.json` |
| `.github/workflows/web-crawler.yml` | `0 0,12 * * *`（每天） | 每天 08:00 / 20:00 | 依次运行教务处和气象人才爬虫，统一提交 `crawler_state.json` 与 `cma_state.json` |

`web-crawler.yml` 中后执行的爬虫和状态提交步骤使用 `if: ${{ !cancelled() }}`：一个爬虫失败不会阻止另一个爬虫运行，两个状态文件也会一起提交。

部署步骤：

1. 提交代码，包含 `state.json` 当前内容（如已存在）。
2. 配置好 Secrets 和 Variables。
3. 确认 `Settings -> Actions -> General -> Workflow permissions` 允许读写，或依赖 workflow 中的 `permissions: contents: write`。
4. 手动触发一次 `workflow_dispatch`，检查日志。
5. 之后按 cron 自动运行；GitHub 可能延迟数分钟到数十分钟，不影响结果。

---

## 状态文件

### `state.json`（保活）

只存记忆，不存配置：

| 字段 | 含义 |
| --- | --- |
| `last_alive_at` | 上次确认存活的 UTC 时间 |
| `last_ping_at` | 上次发出询问的时间 |
| `silent_weeks` | 当前静默整周数 |
| `sent_message_ids` | 最近发出的询问邮件 Message-ID，用于排除自己发出的邮件 |
| `processed_uids` | 最近处理过的回信 UID，用于去重 |
| `enabled` | 手动开关，设为 `false` 可暂停 |

`sent_message_ids` 与 `processed_uids` 只保留最近若干条，裁剪不影响 `last_alive_at`。上限由 `MAX_SENT_IDS` 与 `MAX_PROCESSED_UIDS` 控制，默认 30 / 100。

### `crawler_state.json` 与 `cma_state.json`（爬虫）

两个爬虫状态结构相同，都只保存对应模块的已见文章：

```json
{
  "version": 1,
  "updated_at": "2026-12-27T12:00:00+00:00",
  "seen": {
    "notice": {
      "https://jwc.cuit.edu.cn/info/1161/1.htm": "2026-12-27T12:00:00+00:00"
    }
  }
}
```

- `crawler_state.json` 的模块 key 为 `notice`、`teaching`、`competition`、`innovation`。
- `cma_state.json` 的模块 key 只有 `cma`。
- `seen[模块][URL] = 首次发现 UTC 时间`；每个模块保留最近 `CRAWLER_MAX_SEEN` 条。
- 状态文件由对应工作流自动提交，不要手动删除，否则下次运行会把当前已有通知重新当作新通知发送。

---

## 常见问题

**IMAP/SMTP 登录失败（535）**

Gmail 不能用登录密码做 SMTP/IMAP 认证，必须使用应用密码。若报 `Basic authentication is disabled`，先检查 Gmail 设置里 IMAP 是否启用。

**目标仓库写入失败**

403 通常是 token 权限不足，404 通常是 `REMOTE_REPO` 或 `REMOTE_FILE` 路径错误。fine-grained token 需要单独勾选目标仓库的 Contents 读写权限。

**保活标记缺失**

目标文件中必须恰好各出现一次 `<!-- alive_start -->` 和 `<!-- alive_end -->`，且顺序正确；缺失、重复或顺序反了会直接报错，不写文件。

**爬虫第一次运行会发信吗**

会。首次运行会把当前抓取范围内的全部通知补全详情后发给匹配订阅者，并在全部发送成功后写入状态文件。若没有匹配订阅者则不发送邮件，但仍记录为已见；状态文件被删除或缺失时，下次运行同样会重新发送当前通知。

**爬虫有新通知但没收到邮件**

检查目标收件人在 `CRAWLER_SUBSCRIPTIONS` 中是否订阅了对应模块 key（教务处用 `notice` / `teaching` / `competition` / `innovation`，气象人才用 `cma`），以及对应状态文件是否已记录该 URL。日志中邮箱会脱敏显示，可结合发送记录排查。

**爬虫详情页失败**

默认不抓取详情页。启用 `CRAWLER_FETCH_DETAIL=true` 后，详情页失败只记录警告，邮件仍会使用列表页的标题和日期发送，不阻断整轮任务。

**日志里看不到完整邮箱**

这是设计行为。日志通过 `mask_email` 脱敏，只保留首字符和域名，避免邮箱出现在公开的 Actions 日志中。
