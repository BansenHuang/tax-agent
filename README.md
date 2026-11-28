# Tax Agent

**面向跨境企业的 AI 税务辅助分析工作台。**

[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)](backend/pyproject.toml)
[![React 19](https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white)](frontend/package.json)
[![PostgreSQL 18](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)](compose.yml)

Tax Agent 按开发计划中的四个系统底座和七个业务功能组织。当前版本以 Workspace 中的资料、人工确认的集团事实和 2026 年简化 Pillar Two 计算为主线；法律、判例、风险与方案由模型生成待审核草稿。

## 系统底座

| 系统底座 | 当前实现 |
| --- | --- |
| Workspace | 按用户和项目隔离资料、事实、聊天与分析结果；重新进入项目可继续工作。 |
| 文件上传与文字输入 | 接收 PDF、UTF-8 TXT 和文字输入；上传文件存本地 data/，输入元数据与文字内容存 PostgreSQL。 |
| 数据持久化 | Workspace、事实版本、来源、分析结果和流程状态保存到 PostgreSQL；原始上传文件保存到本地目录。 |
| 分析结果复用与缓存 | 已确认且未过期的结果从 Workspace 复用；主动生成或重新生成时才调用模型。复杂检索缓存尚未实现。 |

## 业务功能

| 业务功能 | 当前版本 |
| --- | --- |
| 集团画像 | 从 Workspace 资料提取实体、股权、税收居民地、职能与交易，展示结构化草稿和来源，人工确认后供下游使用。 |
| 税法与协定分析 | 从已导入的法规与协定资料中检索相关原文，生成带出处的待审核分析。 |
| 税务计算器 | 当前正式计算范围是 2026 年简化 Pillar Two / GloBE，按辖区展示 ETR 和补足税；不提供一般跨境交易税额的正式计算。 |
| 判例分析 | 从已导入的判决书中检索可比较案例，生成争点、裁判结果及可比性草稿，人工核对来源。 |
| 税务风险诊断 | 结合已确认的集团事实、法律、判例与计算结果生成风险卡及风险关系，由用户审核确认。 |
| 单项风险调整 | 当前支持调整某个实体的三类 Pillar Two 财务数值，比较补足税前后变化；不重算地点、股权或职能变化后的法律、风险和成本。 |
| 方案 | 基于已确认结果生成 A/B/C 建议草稿和对比展示。 |

## 使用流程

```mermaid
flowchart TD
    A["Workspace"] --> I["文件上传与文字输入"]
    I --> B["集团画像"]
    B --> C["税法与协定分析"]
    C --> D["税务计算器"]
    D --> E["判例分析"]
    E --> F["税务风险诊断"]
    F -->|可选| G["单项风险调整"]
    F --> H["方案"]
    G --> H
```

Workspace Assistant 引导用户推进流程，在画像、法律、判例、风险和方案草稿处等待人工审核；已确认且未过期的上游结果会复用。Chat 可以追问或提出事实修改。系统先显示旧值与拟修改值，用户确认后写入新版本，并使依赖旧事实的结果过期。侧栏可随时回看已完成的业务功能。

## Architecture · 技术架构

这是一套全栈 Web 应用。Assistant 用 LangGraph 的固定流程调用现有业务服务；画像 Agent 在 LangChain 中使用文件工具；税务计算器由 Python 确定性执行。下图按实际目录归纳调用关系。

```mermaid
flowchart LR
    subgraph FRONT["frontend/src"]
        UI["Workspace 业务页面"]
        ASSIST["Workspace Assistant / Chat"]
    end

    subgraph BACK["backend/app"]
        API["api/routes：HTTP 与鉴权"]
        FLOW["services/workspace_flow：LangGraph 编排"]
        SERVICE["services：Workspace、资料、事实、分析、计算、聊天"]
        AGENT["agents + tools：画像提取与文件解析"]
        REPO["repositories：数据访问"]
    end

    subgraph EXT["持久化与模型"]
        PG[("PostgreSQL：业务数据、知识文本、检查点")]
        FILES[("data/：原始上传文件")]
        DS["DeepSeek"]
        QWEN["Qwen 多模态"]
    end

    UI --> API
    ASSIST --> API
    API --> FLOW
    API --> SERVICE
    FLOW --> SERVICE
    SERVICE --> AGENT
    SERVICE --> REPO
    SERVICE --> DS
    AGENT --> REPO
    AGENT --> DS
    AGENT --> QWEN
    REPO --> PG
    REPO --> FILES
    FLOW -->|checkpoint| PG
```

法规和判例的导入路径是 [cli/import_knowledge.py](backend/app/cli/import_knowledge.py) → [services/knowledge.py](backend/app/services/knowledge.py) → Repository → PostgreSQL。生成分析时，Service 从已导入文档中选取相关页文，并校验模型给出的来源、页码和引文；当前没有向量库或 embedding 检索。Workspace 业务主要按 Route → Service → Repository 分层，模板遗留的 User/Item 代码仍沿用原结构。

### 目录结构

```text
tax-agent/
├── backend/app/
│   ├── api/routes/       # HTTP 接口与权限
│   ├── services/         # 业务依赖、流程、计算和审核
│   ├── agents/           # 集团画像 Agent
│   ├── tools/            # 资料解析工具
│   ├── repositories/     # PostgreSQL 和本地文件访问
│   ├── models.py         # 数据库模型
│   ├── schemas/          # 分析与接口数据结构
│   └── alembic/          # 数据库迁移
├── frontend/src/         # Workspace 页面、Assistant、Chat
├── examples/             # 演示输入
├── knowledge/            # 本地知识资料与导入清单
├── data/                 # 运行时上传目录，不提交用户文件
├── compose.yml           # 本地 PostgreSQL 等服务
└── .env.example          # 环境变量示例
```

## Prerequisites · 环境要求

- Python 3.14（后端声明为 >=3.14、<4.0）与 uv。
- Bun（前端包管理器；仓库未声明最低版本）。
- Docker 与 Docker Compose v2，用于运行 PostgreSQL 18。
- 要运行真实 AI 分析，需自行配置 DeepSeek API Key；解析 PDF 还需阿里云百炼 API Key。

## Environment Variables · 环境变量

从 [.env.example](.env.example) 复制根目录 .env。表中的“必需”按本地开发路径填写；示例文件中的开发密码不能用于公开部署。

| Variable | Description | Type | Default | Required |
| --- | --- | --- | --- | --- |
| PROJECT_NAME | FastAPI 标题，建议改为 Tax Agent | string | 示例文件为模板名称 | 是 |
| FASTAPI_ENV | 启用开发环境行为 | string | 示例文件为 development；代码默认未设置 | 否 |
| SECRET_KEY | 登录令牌签名密钥 | secret string | 无安全默认值 | 是 |
| FIRST_SUPERUSER | 初始化管理员邮箱 | email | 示例文件提供开发邮箱 | 是 |
| FIRST_SUPERUSER_PASSWORD | 初始化管理员密码 | secret string | 无安全默认值 | 是 |
| POSTGRES_PASSWORD | Docker PostgreSQL 密码 | secret string | 无安全默认值 | 是 |
| DATABASE_URL | 后端 PostgreSQL 连接 | URI | 示例指向 localhost:5432/app | 是 |
| DEEPSEEK_API_KEY | 集团画像、分析和 Chat 模型调用 | secret string | 空 | 使用 AI 时 |
| DASHSCOPE_API_KEY | PDF 多模态解析 | secret string | 空 | 解析 PDF 时 |
| DASHSCOPE_BASE_URL | 百炼兼容 API 地址 | URI | 代码内有官方兼容地址 | 否 |
| FRONTEND_HOST | 后端 CORS 允许的前端来源 | URL | http://localhost:5173 | 否 |
| DATA_DIR | 原始上传文件根目录 | path | 仓库根目录 data/ | 否 |
| VITE_API_URL | 前端开发服务器请求的 API 地址，配置于 frontend/.env | URL | http://localhost:8000 | 本地双进程开发时 |
| SMTP_HOST、SMTP_PORT、SMTP_TLS | 开发邮件服务连接 | string / number / boolean | localhost、1025、false（示例文件） | 邮件功能时 |
| EMAILS_FROM_EMAIL | 邮件发件人 | email | 示例文件提供开发地址 | 邮件功能时 |
| MAILPIT_HOST | 前端邮件 E2E 使用的 Mailpit 地址 | URL | frontend/.env 指向 localhost:8025 | 邮件 E2E 时 |
| SENTRY_DSN | 非开发环境的错误监控 | URL | 未设置 | 否 |

其余可选 SMTP 字段及应用默认值见 [backend/app/core/config.py](backend/app/core/config.py)。模型密钥和数据库密码只放服务端环境；不要以 VITE_ 前缀暴露给浏览器。

## Quick Start · 本地运行

以下命令从仓库根目录执行。先复制示例配置：

```bash
cp .env.example .env
```

编辑 .env，替换 SECRET_KEY、管理员密码和数据库密码；真实分析还须填写上述模型密钥，并让 DATABASE_URL 的密码与 POSTGRES_PASSWORD 一致。然后启动数据库、安装依赖并执行迁移：

```bash
docker compose up -d db mailpit
uv sync
(cd backend && uv run alembic upgrade head && uv run python -m app.initial_data)
```

分别在两个终端启动后端和前端：

```bash
cd backend
uv run fastapi dev
```

```bash
cd frontend
bun install
bun run dev
```

打开 <http://localhost:5173>；交互式 API 文档位于 <http://localhost:8000/docs>。首次管理员账号来自 FIRST_SUPERUSER 与 FIRST_SUPERUSER_PASSWORD。根目录 Compose 配置没有给容器后端传入两个模型 API Key；本机后端运行方式适用于真实 AI 演示。

## Usage · 使用示例

1. 登录并创建 Workspace，上传企业 PDF/TXT 或输入文字。上传文件上限为 10 MB；PDF 最多 256 页。
2. 点击“开始分析”。集团画像草稿生成后，核对实体、关系、数值和来源，再人工确认。
3. Assistant 依次推进税法与协定分析、税务计算器、判例分析、税务风险诊断和方案；草稿审核节点由用户确认。单项风险调整是可选步骤。
4. 可在 Chat 中提出“某公司的税收居民地需要更正”等针对已有事实的修改。先核对旧值与新值预览，再确认；依赖旧事实的结果会过期，需要重新生成。

服务启动后可先检查 API：

```bash
curl -s http://127.0.0.1:8000/api/v1/utils/health-check/
# 预期输出：true
```

税法与判例分析需要先导入共享资料。若本地已有 [知识库清单](knowledge/catalog.json) 引用的文件或 ZIP，且清单中的外部地址可访问，可执行：

```bash
(cd backend && uv run python -m app.cli.import_knowledge ../knowledge/catalog.json)
```

导入脚本从清单读取 URL、本地文件或 ZIP，并按文件 SHA256 去重。仓库中的 OECD PDF 不会因为存在于 knowledge/ 就自动进入当前法规检索库。演示输入在 [examples](examples)；运行后可在 <http://localhost:8000/docs> 查看 API 文档。

## Testing · 测试与当前状态

后端测试必须使用独立的 _test 数据库；[backend/conftest.py](backend/conftest.py) 会拒绝直接连接开发数据库。首次测试前创建 app_test（若已存在则跳过第一行）：

```bash
docker compose exec -T db createdb -U postgres app_test
(cd backend && uv run pytest -q)
(cd frontend && bun run build)
```

前端 Playwright 测试脚本是 frontend/package.json 的 bun run test；运行它还需要对应浏览器及服务环境。本轮没有执行完整 E2E。**截至 2026-11-28**，本地后端为 78 passed、前端 TypeScript/生产构建通过。

## 当前边界

- 税务计算器仅验收 2026 年简化 Pillar Two / GloBE，不涵盖真实 QDMTT/IIR/UTPR 义务、完整全球税制或一般跨境交易税额。
- 单项风险调整只比较支持的 Pillar Two 数值；不对迁移地点、改变股权或职能重新匹配法律并计算风险、成本。
- 方案是 A/B/C 待审核建议；三个方案尚未分别完成法律复核、税额重算及风险、成本核算。
- 引文校验能核对来源、页码与原文片段，不能证明法律适用、时效或分析结论正确。

## Contributing · 参与开发

欢迎通过 Issue 报告可复现的问题，通过 Pull Request 提交范围明确的改进。涉及业务规则、计算结果或事实版本机制的改动，请附测试与依据，并同步更新 README 中相关说明。

## License · 许可与资料

仓库现有 [LICENSE](LICENSE) 是 MIT 许可文本，并保留原 FastAPI 模板作者的版权声明。法规、判例、知识库文件和演示输出可能受各自的版权或使用条件约束，不自动受代码许可证覆盖；公开发布前须逐项核对。
