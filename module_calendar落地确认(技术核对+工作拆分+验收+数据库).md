# module_calendar 落地确认（技术核对 + 工作拆分 + 验收 + 数据库设计）

> **版本**：V1.0
> **日期**：2026-07-01
> **分支**：`feat/module_calendar`（从 `template-backend` @ `6a1833c` 签出）
> **定位**：本文是 [module_calendar实现方案.md](module_calendar实现方案.md) 的**落地前确认书**。原方案讲"要做什么"，本文讲"对着真实代码核对后，能做什么、要修正什么、怎么拆、怎么验收、库怎么建"。
> **状态**：⏳ 待你拍板 §九 的 3 个决策后进入编码。

---

## 〇、九问速答表（结论先行）

| # | 你的问题 | 速答 | 证据/详见 |
|---|---|---|---|
| 1 | 用什么技术框架？ | 后端 **FastAPI + RuoYi 模板**（已抽好）；多端前端 **uni-app(Vue3)**；桌面 **Tauri 套 H5** | §一 |
| 2 | 当前是否具备能力？ | **核心能力 8 成就绪**：调度、多端登录、注册、AI 结构化、对象存储、RBAC、自动建表、钩子。**缺口 4 个**：实时推送、ASR、推送通道、站内按用户通知 | §一能力矩阵 |
| 3 | 是否一次编写多端部署？ | **是**。uni-app 一套 Vue3 代码 → iOS/安卓/H5/小程序；同一份 H5 套 Tauri → Mac/Windows | §二 |
| 4 | 用什么技术栈？ | FastAPI/SQLAlchemy(async)/APScheduler/agno/Redis/MinIO/PostgreSQL；前端 uni-app+Vue3+Pinia+tailwind；桌面 Tauri(Rust) | §一、§二 |
| 5 | 如何拆分工作？ | 按业务模块 `module_*` 纵切：`module_calendar` / `module_push`；前端按端横切 + 业务目录纵切。5 个工作包 WP1–WP5 | §四 |
| 6 | 每个模块实现什么？ | `module_calendar`=事件+提醒+解析+站内通知；`module_push`=多通道推送抽象(极光/uni-push) | §四 |
| 7 | 拆分标准 + 验收案例？ | 标准=**单一业务领域 + 独立表前缀 + 自注册(路由/钩子) + 框架零反向依赖**。每 WP 给 3–5 条可执行验收用例 | §四、§七 |
| 8 | 数据库如何设计？ | `cal_` 前缀 4 张表：`cal_event` / `cal_reminder` / `cal_notification`(新增，原方案漏) / `cal_ai_parse_log`；提醒实例走 APScheduler 自带 `apscheduler_jobs` | §五 |
| 9 | 前端能否也抽成框架？ | **能，但建议后置**。两套前端均已具备"框架层 vs 业务层"雏形；建议先建日历业务，框架化作为 Phase 5.5 同步做轻量抽取 | §六 |

---

## 一、技术核对：对着真实代码，当前框架到底具备什么（Q1 / Q2 / Q4）

### 1.1 技术栈（已在仓库中落实的版本）

**后端**（`g:/ruoyi-fastapi-template`，本 worktree）：
- FastAPI + SQLAlchemy **异步** ORM + APScheduler + Redis + MinIO
- AI 层是 **agno**（`from agno.agent import Agent`，[module_ai/service/ai_chat_service.py:8](module_ai/service/ai_chat_service.py#L8)），底层多 provider（OpenAI/Anthropic/DeepSeek/DashScope/SiliconFlow/Ollama… 共 40+，[utils/ai_util.py:12](utils/ai_util.py#L12)）
- 数据库支持 MySQL / PostgreSQL（`DataBaseConfig.db_type` 切换）
- 自动建表：`Base.metadata.create_all`（[config/get_db.py:33](config/get_db.py#L33)），新增 `entity/do` 模型即建表
- 同时配了 **alembic**（`alembic/`），生产可走迁移

**前端**（母仓 `g:/zhangyichi`，本期要复制/引用进模板）：
- **终端 App**：`ruoyi-fastapi-app`，uni-app + Vue3 + Pinia + tailwind + vue-i18n
- **后台管理**：`ruoyi-fastapi-frontend`（package name `vfadmin`），Vue3(3.5) + ElementPlus(2.13) + Pinia(3) + Vite(6)
- **桌面**：Tauri（新建，套 uni-app 的 `build:h5` 产物）

### 1.2 能力矩阵（核对结果）

| 需要的能力 | 现状 | 证据（file:line） | 备注/差距 |
|---|---|---|---|
| **模块化挂载**（加 `module_xxx` 即上） | ✅ 就绪 | [common/router.py:304](common/router.py#L304) `*/controller/*.py` 自动挂载；`APIRouterPro(order_num, auto_register)` | 直接用 |
| **自动建表** | ✅ 就绪 | [config/get_db.py:25](config/get_db.py#L25) `init_create_table` | 新模型继承 `Base` 即建 |
| **生命周期钩子** | ✅ 就绪 | [common/lifecycle.py](common/lifecycle.py) `@LifecycleHooks.register_startup`；[server.py:175](server.py#L175) 发现 `*/hooks.py` | 用内存 jobstore 才需要；走 jobstore 则不需要 |
| **定时调度（多 worker 安全）** | ✅ 就绪 | [config/get_scheduler.py:202](config/get_scheduler.py#L202) leader 锁 + SQLAlchemy/Redis jobstore + 重启恢复 | **提醒触发直接复用** |
| **登录（密码+验证码+锁定+IP黑名单）** | ✅ 就绪 | [login_service.py:73](module_admin/service/login_service.py#L73) `authenticate_user` | 直接用 |
| **注册** | ✅ 就绪（默认关） | [login_controller.py:135](module_admin/controller/login_controller.py#L135) `/register`；开关 `sys.account.registerUser` | 需在 sys_config 打开 |
| **多端登录（同账号多设备在线）** | ✅ 就绪（默认开） | [login_controller.py:67](module_admin/controller/login_controller.py#L67) `app_same_time_login=True` 按 `session_id` 存 token | **数据多端同步的地基** |
| **语义结构化（文本→事件）** | 🟡 可行需封装 | agno `Agent(response_model=...)` | 原方案说 litellm，实际是 agno，见 §三修正2 |
| **站内按用户通知** | ❌ 缺口 | [notice_do.py](module_admin/entity/do/notice_do.py) `sys_notice` **无 user_id 列**，是广播表 | 需新增 `cal_notification`，见 §三修正3 |
| **实时推送（WebSocket/SSE）** | ❌ 缺口 | 模板无 WS/SSE | 第一期用「拉取」，后置 |
| **移动端推送通道** | ❌ 缺口 | 无 `module_push` | 本期建极光/uni-push 抽象 |
| **ASR（语音转文字）** | ❌ 缺口 | module_ai 无音频 | 第一期放前端，见 §三 |
| **时区配置** | ❌ 缺口 | `config/env.py` 无 TZ 字段 | 提醒强相关，需补 `APP_TZ`，见 §三修正4 |
| **对象存储** | ✅ 就绪 | [config/get_minio.py](config/get_minio.py) | 录音文件/附件用 |

> **结论**：日历提醒的**地基（调度+多端登录+注册+AI）全部就绪**，缺口集中在"最后一公里投递"（站内通知表、实时推送、移动推送通道、ASR）。这些都可在 `module_calendar`/`module_push` 内补齐，**不动框架主干**。

---

## 二、一次编写多端部署的可行性（Q3）

### 2.1 端矩阵（已核对 uni-app 构建脚本）

[ruoyi-fastapi-app/package.json](../zhangyichi/ruoyi-fastapi-app/package.json) 已具备**全端**脚本：

```
uni-app(Vue3) ─┬─ build:app        → Android / iOS App
               ├─ build:h5         → 网页端（浏览器）
               ├─ build:mp-weixin  → 微信小程序
               └─ build:mp-alipay / mp-qq / …
                       │
                       ▼  同一份 H5 产物
                 Tauri 壳层 ─┬─ Mac (.dmg)
                            └─ Windows (.msi/.exe)
```

- **业务+API 层只写一遍**（`src/api/calendar.js`、`src/pages/calendar/*`），编译期由 uni-app 分发到各端。
- **桌面端复用 H5**：Tauri 的 `frontendDist` 指向 `dist/build/h5`，不重写业务。
- **数据天然多端一致**：手机/网页/桌面 = 同一前端 + 同一账号 + 同一后端 API，数据在服务端，**无需额外同步逻辑**（详见 §七）。

### 2.2 端差异需注意的点

| 点 | 处理 |
|---|---|
| 录音/ASR | 小程序用微信自带；App 用原生插件；H5/桌面用 Web Speech API 或上传后端（后置） |
| 本地推送（App 杀进程后仍响铃） | 需 `module_push`（极光/uni-push）走系统级推送；H5/桌面用页面内提醒+通知 API |
| 桌面系统通知 | Tauri 调 `notification` 权限，或前端 `Notification API` |

> **结论**：✅ 符合"一次编写、多端部署"。**手机 App 与电脑端提醒**用同一份 Vue3 代码，差异仅在「系统级推送通道」——这正是 `module_push` 要解决的。

---

## 三、对原方案的 6 处技术修正（落地前必读）

原 [module_calendar实现方案.md](module_calendar实现方案.md) 总体正确，但核对代码后有 6 处需修正，避免踩坑：

### 修正 1：提醒持久化用 APScheduler 自带 jobstore，**不要**落 sys_job ⭐最关键

- **原方案**：提醒落 `sys_job` 表。
- **核对事实**：`sys_job` 是 **cron-only**（[job_do.py:23](module_admin/entity/do/job_do.py#L23) `cron_expression`；[get_scheduler.py:700](config/get_scheduler.py#L700) `_add_job_to_scheduler` 走 `MyCronTrigger.from_crontab`），且 `invoke_target` 是函数字符串路径，面向**管理员后台维护的周期任务**（如 SQL 种子 `module_task.scheduler_test.job`）。
- **问题**：用户提醒大量是"一次性、任意时刻"（明天 15:00），用 cron 表达"只触发一次"很别扭；且把海量用户提醒塞进 `sys_job` 会污染管理后台。
- **正确做法**：直接用 APScheduler 的 **`SQLAlchemyJobStore`**（已在 [get_scheduler.py:185](config/get_scheduler.py#L185) 配好，别名 `'sqlalchemy'`）：
  - 一次性：`scheduler.add_job(fire_reminder, DateTrigger(run_date=remind_at, tz=APP_TZ), args=[reminder_id], id=job_id, jobstore='sqlalchemy')`
  - 重复：`IntervalTrigger` / `CronTrigger.from_crontab(...)`，同样落 `'sqlalchemy'` jobstore
  - **重启自动恢复**（APScheduler 从 `apscheduler_jobs` 表加载）、**多 worker 只触发一次**（leader 锁保证只有持锁 worker 跑 scheduler，[get_scheduler.py:219](config/get_scheduler.py#L219)）
- **`sys_job` 留给**：全局周期任务（如"每天 8 点清扫过期提醒"）。

### 修正 2：AI 结构化走 agno，不是裸 litellm

- **原方案**：`event_parser` 调 `AiChatService`（litellm）。
- **核对事实**：`AiChatService.chat_services` 是**流式 SSE**、绑定聊天会话（[ai_chat_service.py:258](module_ai/service/ai_chat_service.py#L258)），不适合"一次调用拿结构化 JSON"。
- **正确做法**：用 agno 的结构化输出——
  ```python
  from agno.agent import Agent
  agent = Agent(model=AiUtil.get_model_from_factory(...), response_model=EventDraft, markdown=False)
  draft: RunOutput = await agent.arun(text)
  ```
  `EventDraft` 是 Pydantic 模型（title/start_at/end_at/repeat_rule/offset_min）。失败兜底原样落库。

### 修正 3：站内通知新增 `cal_notification` 表，**不要**复用 sys_notice

- **原方案**：第一期写 `sys_notice`。
- **核对事实**：`sys_notice` **没有 user_id 列**（[notice_do.py](module_admin/entity/do/notice_do.py)），是全平台广播公告表，无法按用户投递提醒。
- **正确做法**：新增 `cal_notification`（user_id + event_id + 已读状态），见 §五。`sys_notice` 仅用于管理员广播。

### 修正 4：补时区配置 `APP_TZ`

- **核对事实**：`config/env.py` **没有时区字段**，APScheduler 与 DB 存的是 naive datetime。
- **风险**：提醒跨端跨地域会时区错位（原方案 §九已预警，但没给落点）。
- **正确做法**：`AppConfig` 增 `app_tz: str = 'Asia/Shanghai'`，`DateTrigger`/`CronTrigger` 全部传 `timezone=AppConfig.app_tz`；前端展示统一用此时区。

### 修正 5：token 无 refresh，24h 过期

- **核对事实**：只有 access_token，`jwt_expire_minutes=1440`（24h），无 refresh token（[env.py:48](config/env.py#L48)）。
- **结论**：日历 App v1 可接受（用户每天打开自动续期）；长尾场景后置加 refresh token。本期不动。

### 修正 6：多端登录已默认开启，无需开发

- **核对事实**：`app_same_time_login = True`（默认，[env.py:33](config/env.py#L33)），每次登录生成独立 `session_id`，token 存 `ACCESS_TOKEN:{session_id}`，**手机+电脑+网页可同时在线**。
- **结论**：数据多端同步的地基已就绪，本期只需保证接口无状态 + 数据全在服务端。

---

## 四、工作拆分与模块功能（Q5 / Q6 / Q7）

### 4.1 拆分标准（什么算一个"module"）

一个后端业务模块必须同时满足：

1. **单一业务领域**：一个 `module_xxx` 解决一类问题（日历≠推送≠案件）。
2. **独立表前缀**：自带 `cal_` / `push_` 前缀表，与 `sys_` 框架表物理隔离。
3. **自注册、零侵入**：路由经 `APIRouterPro` 自动挂载、钩子经 `@register_startup` 自注册，**框架 `server.py` 不反向 import 业务**。
4. **依赖只向"下"**：业务可依赖框架基础设施（SchedulerUtil/AiUtil/MinioUtil/Base），**框架不依赖业务**。
5. **可独立拔插**：删掉 `module_xxx` 目录，框架仍能启动（fail-soft）。

> 前端同理：业务页面/接口独立成 `views/calendar` + `api/calendar.js`，框架层（layout/router/store/utils）不反向依赖。

### 4.2 工作包（WP）拆分

| WP | 模块/位置 | 职责（实现什么） | 依赖 | 产出 |
|---|---|---|---|---|
| **WP1** | 后端 `module_calendar` 核心 | 事件 CRUD + 提醒注册/取消/改期 + 触发回调 + 站内通知 + 语义解析 | SchedulerUtil、agno、Base | `/calendar/*` 接口、4 张 cal_ 表、`fire_reminder` |
| **WP2** | 后端 `module_push` | 多通道推送抽象（极光/JPush + uni-push）+ 设备注册接口 | 无（被 calendar 调用） | `/push/device` 注册、`PushService.send(user_id, msg)` |
| **WP3** | 前端 uni-app 日历 | 月视图 + 新建(语音/文本→parse→确认) + 详情/改期/完成 | WP1 接口 | `pages/calendar/*`、`api/calendar.js`、`utils/asr.js` |
| **WP4** | 桌面 Tauri 壳 | 套 H5 产物 + 系统通知权限 + 自启动 | WP3 的 build:h5 | Mac/Windows 安装包 |
| **WP5** | 后台管理页 | 事件审计 + 提醒投递记录/重试 + 推送配置 | WP1/WP2 | `views/calendar/*`、`views/push/*` |

**依赖顺序**：WP1 →（WP2 并行 WP3）→ WP4 → WP5。**WP1 是关键路径**。

### 4.3 每个工作包的验收案例（可执行）

#### WP1 后端 module_calendar
- **AC1-建表**：`python app.py` 启动后，`/docs` 出现 `/calendar/*` 分组；DB 自动建出 `cal_event`/`cal_reminder`/`cal_notification`/`cal_ai_parse_log` 4 表。
- **AC2-一次性提醒**：调 `POST /calendar/event` 建一条"1 分钟后提醒" → 到点 `fire_reminder` 被调用 → `cal_notification` 落一条 → `cal_reminder.status=fired`。
- **AC3-重复提醒**：建一条"每 5 分钟"重复任务 → 重启后端 → 仍按计划触发（验证 `apscheduler_jobs` 持久化恢复）。
- **AC4-改期/删除**：`PUT /calendar/event/{id}` 改时间 → 旧 job 取消、新 job 注册；`DELETE` → job 取消、`status=cancelled`。
- **AC5-语义解析**：`POST /calendar/event/parse` 传"明天下午3点提醒我开庭" → 返回 `{title:'开庭', start_at:<明天15:00>, repeat_rule:'none'}`。
- **AC6-多 worker**：两实例同跑建同一条提醒 → 只触发一次（leader 锁）。
- **AC7-隔离**：A 用户的提醒 B 用户查不到（`user_id` 过滤）。
- **AC8-回归**：admin 登录、`/getInfo`、`/getRouters` 等框架接口全绿。

#### WP2 后端 module_push
- **AC1-设备注册**：App 登录后调 `POST /push/device`（传 registration_id/平台）→ `push_device` 表落库，绑定 user_id。
- **AC2-下发**：`fire_reminder` 触发时，调 `PushService.send(user_id, payload)` → 极光 API 返回成功 → App 后台收到系统推送。
- **AC3-降级**：极光失败 → 自动落 `cal_notification`（站内），不丢提醒。
- **AC4-多设备**：一用户两台设备 → 两台都收到推送。

#### WP3 前端 uni-app 日历
- **AC1-登录注册**：`pages/login`、`pages/register` 走通（开 `sys.account.registerUser`）。
- **AC2-多端同登**：H5 和 App 同账号同时在线，互不踢。
- **AC3-新建**：`pages/calendar/new` 录音→ASR→`/parse`→确认→`POST /calendar/event` → 日历出现该事件。
- **AC4-视图**：`pages/calendar/index` 月视图标记有事件的日子，点日查当日列表。
- **AC5-到点提醒**：App 在前台时到点弹通知；后台/熄屏时（App 端）收到系统推送（依赖 WP2）。

#### WP4 桌面 Tauri
- **AC1-打包**：`tauri build` 产出 Windows `.msi`，体积 < 20MB。
- **AC2-通知**：桌面端到点弹系统通知（任务栏）。
- **AC3-同账号**：桌面端与手机端数据一致（同一接口）。

#### WP5 后台管理
- **AC1-审计**：管理员可在 `views/calendar/event` 看全平台事件、按用户筛选。
- **AC2-投递记录**：`views/calendar/reminder` 看每条提醒的 fired/failed 状态，失败可重试。
- **AC3-推送配置**：`views/push` 配置极光 AppKey/MasterSecret（加密存 sys_config）。

---

## 五、数据库设计（Q8）

### 5.1 设计原则

- **表前缀 `cal_`**，与框架 `sys_` 物理隔离（与 [实现方案 §5.2](module_calendar实现方案.md) 一致）。
- 模型继承 `config.database.Base`，**启动自动建表**（[get_db.py:33](config/get_db.py#L33)）；生产用 alembic 出迁移。
- 审计列对齐框架约定：`create_by/create_time/update_by/update_time`（参考 [notice_do.py:29](module_admin/entity/do/notice_do.py#L29)）。
- 主键 `BigInteger` 自增（参考 [job_do.py:16](module_admin/entity/do/job_do.py#L16)）。
- 时区：所有 datetime 列存 UTC，展示层用 `APP_TZ` 转（修正4）。

### 5.2 表设计（4 张）

#### 表 1：`cal_event`（日历事件/任务）— 用户可见的"一件事"

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `event_id` | BigInteger PK | ✓ | 主键 |
| `user_id` | BigInteger | ✓ | 归属用户 → `sys_user.user_id`（索引） |
| `title` | String(255) | ✓ | 任务名称/事件标题 |
| `contact_name` | String(64) | | **任务联系人**（你的需求） |
| `event_type` | String(20) | ✓ | `reminder`/`task`，默认 `reminder` |
| `description` | Text | | 任务详细描述（**非必填**） |
| `location` | String(255) | | 事件地点（可选，开庭地点等） |
| `start_at` | DateTime | ✓ | 开始/提醒基准时间 |
| `end_at` | DateTime | | 结束时间（可空） |
| `is_repeat` | CHAR(1) | ✓ | 是否重复 `0/1`，默认 `0` |
| `repeat_rule` | String(64) | | `none`/`daily`/`weekly`/`cron:<expr>`/`interval:<分钟>` |
| `repeat_start` | DateTime | | 重复提醒**开始时间**（你的需求，is_repeat=1 必填） |
| `repeat_end` | DateTime | | 重复提醒**结束时间**（你的需求，is_repeat=1 必填） |
| `remind_offset_min` | Integer | | 提前提醒分钟数，默认 0 |
| `status` | String(20) | ✓ | `active`/`done`/`cancelled`，默认 `active` |
| `ai_parsed_raw` | Text | | 语音/文本原始输入（调优用） |
| `create_by/create_time/update_by/update_time` | | | 审计 |

> 已把你列的字段全部落位：任务名称(title)、联系人(contact_name)、事件(event_type/description)、详细描述(description 非必填)、提醒时间(start_at)、是否重复(is_repeat)、若重复→开始(repeat_start)/结束(repeat_end)/频率(repeat_rule)。

#### 表 2：`cal_reminder`（提醒计划）— 调度层关注"下一次什么时候响"

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `reminder_id` | BigInteger PK | ✓ | |
| `event_id` | BigInteger | ✓ | → `cal_event`（索引） |
| `user_id` | BigInteger | ✓ | 冗余便于查询（索引） |
| `remind_at` | DateTime | ✓ | **下次触发时间** |
| `channel` | String(20) | ✓ | `in_app`/`push`/`both` |
| `status` | String(20) | ✓ | `pending`/`fired`/`cancelled`/`failed` |
| `job_id` | String(64) | | APScheduler job id（取消/改期用，对应 `apscheduler_jobs` 行） |
| `fired_at` | DateTime | | 实际触发时间 |
| `fail_reason` | String(500) | | 失败原因（重试参考） |
| 审计列 | | | |

#### 表 3：`cal_notification`（站内通知）— ⭐新增，替代复用 sys_notice

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `notification_id` | BigInteger PK | ✓ | |
| `user_id` | BigInteger | ✓ | → 收件人（索引） |
| `event_id` | BigInteger | | 关联事件 |
| `reminder_id` | BigInteger | | 关联提醒 |
| `title` | String(255) | ✓ | 通知标题 |
| `content` | Text | | 通知正文 |
| `is_read` | CHAR(1) | ✓ | `0`/`1`，默认 `0` |
| `read_at` | DateTime | | |
| `channel` | String(20) | ✓ | 实际投递通道 `in_app`/`push` |
| 审计列 | | | |

> 新增此表是因为 `sys_notice` 是广播表、无 user_id（修正3）。前端进 App 拉取 `GET /calendar/notification/unread` 即得未读。

#### 表 4：`cal_ai_parse_log`（解析记录，调优用，可选）

| 字段 | 类型 | 说明 |
|---|---|---|
| `log_id` | BigInteger PK | |
| `user_id` | BigInteger | |
| `raw_input` | Text | 原始文本 |
| `parsed_json` | Text | 结构化输出 |
| `model` | String(64) | 用的 provider/model |
| `latency_ms` | Integer | 耗时 |
| `created_at` | DateTime | |

#### 调度持久化：`apscheduler_jobs`（APScheduler 自带，无需建模）
- 由 `SQLAlchemyJobStore`（[get_scheduler.py:185](config/get_scheduler.py#L185)）自动建表与读写，**业务不直接操作**，只通过 `job_id` 引用。

#### 推送相关：`push_device`（WP2）
| 字段 | 类型 | 说明 |
|---|---|---|
| `device_id` | BigInteger PK | |
| `user_id` | BigInteger | 索引 |
| `platform` | String(20) | `android`/`ios`/`web` |
| `registration_id` | String(255) | 极光/uni-push 设备标识（索引） |
| `device_model` | String(128) | |
| `status` | CHAR(1) | `0`正常/`1`失效 |
| 审计列 | | |

### 5.3 关键索引
- `cal_event(user_id, start_at)`、`cal_event(status)`
- `cal_reminder(user_id, remind_at, status)`、`cal_reminder(job_id)`
- `cal_notification(user_id, is_read, create_time)`

---

## 六、前端能否也抽成框架（Q9）

### 6.1 现状评估（已核对两套前端）

| 前端 | 位置 | 框架层 | 业务层（混入） | 模板化程度 |
|---|---|---|---|---|
| 后台 `ruoyi-fastapi-frontend` | `g:/zhangyichi` | `system/`、`layout/`、`router/`、`store/`、`utils/`、`login.vue`、`register.vue` | **`learning/`、`rag/`、`edu/`、`ai/` 已混入** | 🟡 雏形在，但业务未剥离 |
| 终端 `ruoyi-fastapi-app` | `g:/zhangyichi` | `pages/login`、`pages/register`、`pages/mine`、`pages/work`、`utils/`、`store/` | 几乎纯骨架（无 calendar/learning） | ✅ 接近通用模板 |

两套前端都已有清晰的"框架 vs 业务"分界雏形（尤其 uni-app 骨架很干净），**可以抽成模板**。

### 6.2 前端模板化方案（镜像后端的解耦）

```
ruoyi-fastapi-frontend/  (或抽出为独立模板仓)
├── src/
│   ├── framework/          ← 框架层（与后端 module_admin 对应）
│   │   ├── layout/  router/  store/  utils/  components/
│   │   └── views/{system, login, register}
│   └── module_<biz>/       ← 业务层（一个业务一个目录，可整目录搬走）
│       ├── learning/  (views + api)
│       ├── rag/
│       └── calendar/   ← 本期新增
```

**拆分标准**（与后端一致）：业务目录自带 `views + api`，框架层不 import 业务；删掉某 `module_<biz>` 目录，前端仍能编译。

### 6.3 建议：**先建业务，框架化后置**

| 选项 | 做法 | 适合 |
|---|---|---|
| **A（推荐）** | 本期只在 `ruoyi-fastapi-app` / `frontend` 里**新增 `calendar` 业务目录**，不急着整体抽模板 | 尽快出 MVP，验证提醒链路 |
| B | 同步做轻量抽取：把 `learning/rag/edu` 归拢到 `module_*` 目录，确立约定 | 想趁此机会立前端规范 |
| C | 完整前端模板化（独立仓 + 生成器） | 时间充裕、多产品并行 |

> 建议选 **A**：你的核心关切是"手机+电脑提醒 + 数据同步"，这依赖业务先跑通。前端模板化作为 **Phase 5.5**（业务验证后再抽取，风险更低）。是否同步做 B，请见 §九决策2。

---

## 七、你最关心的两件事：多端提醒 + 数据同步

### 7.1 多端提醒（端到端链路）

```
用户在任意端建事件(手机/网页/桌面)
   │ POST /calendar/event
   ▼
module_calendar.EventService.create()
   ├─ 落 cal_event
   ├─ 算出下次 remind_at → 落 cal_reminder(status=pending)
   └─ ReminderScheduler.schedule() ── scheduler.add_job(jobstore='sqlalchemy', tz=APP_TZ)
                                          │
   …到点… ◄────────────────────────────────┘
   ▼
fire_reminder(reminder_id)   [仅 leader worker 触发，多 worker 安全]
   ├─ 查 cal_event + cal_reminder
   ├─ 落 cal_notification(user_id, is_read=0)        ← 站内（必达）
   ├─ PushService.send(user_id, payload)             ← 移动推送（依赖 module_push）
   │     └─ 查 push_device → 极光/uni-push → 手机系统通知（App 杀进程也响）
   ├─ 若 is_repeat：算下次 remind_at，重新 schedule（直到 repeat_end）
   └─ cal_reminder.status = fired
   │
   ▼
各端感知：
   - App/桌面 前台：轮询 GET /calendar/notification/unread（或后置 SSE/WebSocket）
   - App 后台/熄屏：系统级推送（module_push）⭐这才是"手机真提醒"的关键
   - 桌面：Tauri 系统通知
```

**关键点**：
- **手机真提醒（App 关了也响）必须靠系统级推送**（极光/uni-push），不能只靠 App 前台轮询——这是 `module_push` 存在的根本理由。
- **电脑端**（Tauri）运行时用系统通知 API；关机则不响（桌面端常态，可接受）。
- **多 worker 不重复触发**：leader 锁（[get_scheduler.py:219](config/get_scheduler.py#L219)）。

### 7.2 数据同步（为什么天然成立）

- **同一账号 + 同一后端 API + 数据全在服务端** → 手机建的事件，电脑/网页刷新即见，**无需写任何同步代码**。
- **多端同时在线**：`app_same_time_login=True`（默认开，修正6），各端独立 session_id，互不踢。
- **离线编辑（后置）**：v1 不做。后期若要离线建事件，加本地缓存 + 上线用 `updated_at` 做增量合并（`cal_event.updated_at` 已留）。
- **实时刷新（可选增强）**：v1 用下拉刷新/轮询；后置加 WebSocket（需新建 `common/websocket.py`，模板目前没有）。

---

## 八、风险登记表

| 风险 | 等级 | 应对 |
|---|---|---|
| 手机 App 关进程后不响铃 | 🔴高 | **必须**做 `module_push`（系统级推送），不能只靠前台轮询 |
| 多 worker 重复触发 | 🟡中 | 用 APScheduler `sqlalchemy` jobstore + leader 锁（禁内存 jobstore 多实例） |
| 时区错位 | 🟡中 | 补 `AppConfig.app_tz`，全链路统一（修正4） |
| ASR 各端能力不一 | 🟡中 | 第一期语音转文字放前端（小程序自带/App 插件/H5 Web Speech），后端只做结构化 |
| 解析失败 | 🟢低 | `event_parser` 失败兜底原样落库，不阻断创建 |
| sys_notice 误用 | 🟢低 | 已改用 `cal_notification`（修正3） |
| 推送配置泄漏 | 🟡中 | 极光 MasterSecret 加密存 sys_config，复用 `CryptoUtil` |

---

## 九、下一步 + 待你拍板的 3 个决策

### 待决策（影响后续编码方向）

**决策 1：提醒持久化方案**
- ✅ 推荐 A：APScheduler `SQLAlchemyJobStore` + `DateTrigger`（修正1，一次性/重复都自然，重启恢复）
- B：硬塞 `sys_job`（cron-only，别扭，不推荐）
> 我的强烈建议是 A。如无异议即按 A 执行。

**决策 2：推送通道选型 + 是否同步抽前端模板**
- 推送：极光 JPush（国内安卓到达率好） vs uni-push（DCloud，与 uni-app 集成顺） vs 两者都接（抽象层）
- 前端：选 A（只加 calendar 业务）/ B（顺带轻量抽取 `module_*` 约定）/ C（完整模板化）

**决策 3：注册是否要审核流**
- 律师产品若要"注册后人工审核才能登录"，用现成的 `LoginPolicyHooks`（[login_policy.py](common/login_policy.py)）+ `module_lawyer/hooks.py` 即可，fail-fast。
- v1 是否直接放行（不审核）？

### 落地步骤（决策后立即执行）

1. **WP1 后端**（关键路径，先做）：
   - `module_calendar/entity/do/calendar_do.py`（4 表模型）
   - `entity/vo/calendar_vo.py`（请求/响应模型，含你列的所有字段）
   - `service/{event,reminder_scheduler,event_parser,notification}_service.py`
   - `controller/calendar_controller.py`（`APIRouterPro(prefix='/calendar', order_num=20, dependencies=[PreAuthDependency()])`）
   - `config/env.py` 补 `app_tz`
2. **WP2 module_push**（与 WP3 并行）
3. **WP3 uni-app 日历页**（接口联调阶段）
4. **WP4 Tauri 壳**、**WP5 后台页**

### 验收总清单（合并各 WP 的 AC）
见 §4.3，共 8+4+5+3+3 = 23 条可执行用例。完成后 `feat/module_calendar` 合回 `template/main` 并 push。

---

*请你回复 §九 的 3 个决策（或直接说"按推荐方案 A 走"），我即进入 WP1 编码。*
