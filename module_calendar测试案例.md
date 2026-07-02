# module_calendar 测试案例

> **版本**：V1.0
> **日期**：2026-07-01
> **用途**：日历提醒模块的测试用例集，覆盖后端、前端、端到端。联调时逐条执行。
> **关联**：[module_calendar架构说明(前端-后端).md](module_calendar架构说明(前端-后端).md)
> **状态**：⏳ 尚未联调（用户先 review 代码）；下表"结果"列联调时填写。

**环境**：后端 `feat/module_calendar` 分支；前端 `feat/calendar` 分支（`ruoyi-fastapi-app-base`）；联调库 `ruoyi_fastapi_cal`（PG）+ Redis db=3；账号 admin / 测试用户。

---

## 〇、用例编号规则

`TC-<层>-<序号>`：`BE`后端 / `FE`前端 / `E2E`端到端。优先级：P0 必须 / P1 重要 / P2 兼容。

---

## 一、后端测试（BE）

### 1.1 建表与模型

| 用例 | 优先级 | 前置 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|---|
| TC-BE-01 启动自动建表 | P0 | 联调库已建 | `python app.py` 启动 | 日志 `✅️ 数据库连接成功`；DB 出现 `cal_event`/`cal_reminder`/`cal_notification`/`cal_ai_parse_log`/`push_device` 5 表 | ⏳ |
| TC-BE-02 server_default 生效 | P1 | TC-BE-01 | `INSERT INTO cal_event(user_id,title,start_at) VALUES(1,'x',now())` | 插入成功，`event_type='reminder'`、`is_repeat='0'`、`status='active'`、`remind_offset_min=0` 由默认值兜底 | ⏳ |
| TC-BE-03 路由上线 Swagger | P0 | 启动成功 | 访问 `/docs` | 出现"日历提醒""消息推送"分组，含全部 `/calendar/*`、`/push/*` 接口 | ⏳ |
| TC-BE-04 回归不破框架 | P0 | 启动成功 | admin 登录、`/getInfo`、`/getRouters` | 全部 200，原有功能不受影响 | ⏳ |

### 1.2 语义解析（event_parser）

| 用例 | 优先级 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|
| TC-BE-10 明天下午3点 | P0 | `heuristic_parse('明天下午3点提醒我开庭')` | `title='开庭'`，start_at=明天15:00，is_repeat='0' | ✅（已单测） |
| TC-BE-11 30分钟后 | P0 | `heuristic_parse('30分钟后提醒我打电话')` | start_at=now+30min，title='打电话' | ✅（已单测） |
| TC-BE-12 每天重复 | P0 | `heuristic_parse('每天晚上8点吃药')` | is_repeat='1'，repeat_rule='daily'，start_at=今天20:00 | ✅（已单测） |
| TC-BE-13 下周一 | P1 | `heuristic_parse('下周一上午9点开周会')` | start_at=下周一09:00（非本周一） | ✅（已单测） |
| TC-BE-14 解析接口（无AI） | P0 | `POST /calendar/event/parse {text:'后天上午10点开会'}`（未配AI模型） | 200，`data.title='开会'`，start_at=后天10:00，source='heuristic' | ⏳ |
| TC-BE-15 解析失败兜底 | P1 | `POST /calendar/event/parse {text:'!!!@@@'}` | 200（不报错），返回草稿（title 取原文本片段，start_at=now） | ⏳ |
| TC-BE-16 AI 增强（可选） | P2 | 配置某 AI 模型后 `POST /calendar/event/parse?modelId=N {text}` | `source='ai'`，置信度更高；模型不可用时自动回退 heuristic | ⏳ |

### 1.3 事件 CRUD + 调度联动

| 用例 | 优先级 | 前置 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|---|
| TC-BE-20 创建一次性事件 | P0 | 已登录 | `POST /calendar/event` 一条"2分钟后提醒" | 200；`cal_event`+`cal_reminder` 各一条；`cal_reminder.job_id` 非空；`apscheduler_jobs` 出现该 job | ⏳ |
| TC-BE-21 到点触发 | P0 | TC-BE-20 | 等待到 remind_at | `fire_reminder` 被调用；`cal_notification` 落一条；`cal_reminder.status='fired'` | ⏳ |
| TC-BE-22 创建重复事件 | P0 | 已登录 | `POST /calendar/event` interval:1分钟，repeat_start=now，repeat_end=now+5min | job 注册；每分钟触发一次，每次写一条 `cal_notification` | ⏳ |
| TC-BE-23 改期 reschedule | P0 | 已有事件 | `PUT /calendar/event` 改 startAt | 旧 job 取消（apscheduler_jobs 移除旧 id），新 job 注册 | ⏳ |
| TC-BE-24 删除取消提醒 | P0 | 已有事件 | `DELETE /calendar/event/{id}` | event 删除；reminder 删除/取消；apscheduler job 移除 | ⏳ |
| TC-BE-25 标记完成 | P1 | 已有事件 | `PUT /calendar/event/{id}/done` | `status='done'`；后续 reminder 取消 | ⏳ |
| TC-BE-26 重复校验 | P1 | — | `POST` is_repeat='1' 但缺 repeatRule | 400/业务异常，提示"重复任务需填写提醒频率" | ⏳ |
| TC-BE-27 用户隔离 | P0 | A/B 两用户 | A 建事件；B 调 `GET /calendar/event/{A的id}` | B 拿不到（无权查看） | ⏳ |
| TC-BE-28 重启恢复 | P0 | TC-BE-22 运行中 | 重启后端 | SQLAlchemyJobStore 自动恢复 job，重复任务继续按计划触发 | ⏳ |

### 1.4 多 worker / 提醒投递

| 用例 | 优先级 | 前置 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|---|
| TC-BE-30 多 worker 不重复 | P0 | `APP_WORKERS=2` | 两实例同跑，建一条提醒，到点 | `cal_notification` 只落**一条**（leader 锁） | ⏳ |
| TC-BE-31 非 leader 补单 | P1 | `APP_WORKERS>1` | 请求落到非 leader worker 建事件 | cal_reminder.job_id 暂空 → reconcile（≤10s）后 leader 补注册 → 到点正常触发 | ⏳ |
| TC-BE-32 站内通知必达 | P0 | 提醒触发且推送未配 | 到点 | `cal_notification` 仍落库（推送失败不阻断） | ⏳ |
| TC-BE-33 推送失败降级 | P1 | 极光凭证错误 | 到点触发 | 推送返回失败，日志告警，站内通知正常；`cal_reminder` 仍标记 fired | ⏳ |
| TC-BE-34 未读角标 | P1 | 有未读通知 | `GET /calendar/notification/unread-count` | 返回正确未读数；标记已读后数量减少 | ⏳ |

### 1.5 推送模块（module_push）

| 用例 | 优先级 | 前置 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|---|
| TC-BE-40 设备注册去重 | P0 | 已登录 | 同一 registrationId 连续 `POST /push/device` 两次 | 只产生一条 `push_device`（更新而非新增） | ⏳ |
| TC-BE-41 多设备 | P1 | 用户绑2台设备 | `POST /push/test` | 两台设备都收到（或返回成功台数=2） | ⏳ |
| TC-BE-42 极光真实推送 | P1 | 配极光凭证 + 真实 registrationId | `POST /push/test` | 手机收到系统通知 | ⏳ |
| TC-BE-43 通道降级 | P2 | 极光凭证留空 | `POST /push/test` | 返回"无可达设备"，不报错 | ⏳ |

---

## 二、前端测试（FE）

> 前端用 H5 模式联调最便捷：`pnpm dev:h5`（同一套代码覆盖 App/小程序/桌面）。

### 2.1 页面与导航

| 用例 | 优先级 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|
| TC-FE-01 工作台入口 | P0 | 登录 → 工作台 | "系统管理"区有"日历提醒"入口 | ⏳ |
| TC-FE-02 进入日历首页 | P0 | 点"日历提醒" | 进入月视图，显示当月日历网格、今日高亮、未读角标 | ⏳ |
| TC-FE-03 月份切换 | P1 | 点 ◀ / ▶ | 月份正确增减，事件标记刷新 | ⏳ |
| TC-FE-04 选日查事件 | P0 | 点某天 | 下方列表显示该日事件 | ⏳ |

### 2.2 新建事件（语音→解析→保存）

| 用例 | 优先级 | 前置 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|---|
| TC-FE-10 手输解析 | P0 | — | 输入"明天下午3点提醒我开庭" → 点"智能解析" | 表单回填 title/startAt | ⏳ |
| TC-FE-11 H5 语音识别 | P0 | H5 + 浏览器支持 | 点"语音"说话 | rawText 实时显示识别文本；停止后可解析 | ⏳ |
| TC-FE-12 语音不可用兜底 | P1 | App/小程序未装语音插件 | 点"语音" | 提示"请直接输入文本"，不崩溃 | ⏳ |
| TC-FE-13 创建一次性 | P0 | — | 填表单（不勾重复）→ 创建 | 提示成功，返回首页见新事件 | ⏳ |
| TC-FE-14 创建重复 | P0 | — | 勾"重复"→ 选"每天"+开始+结束 → 创建 | 创建成功；首页该事件带"重复"标 | ⏳ |
| TC-FE-15 必填校验 | P1 | — | 不填 title / 不选时间 → 创建 | 提示对应错误，不发请求 | ⏳ |
| TC-FE-16 重复时间校验 | P1 | — | 重复结束早于开始 → 创建 | 提示"结束提醒时间必须晚于开始" | ⏳ |

### 2.3 详情与操作

| 用例 | 优先级 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|
| TC-FE-20 查看详情 | P0 | 首页点事件 | 显示全部字段、重复信息、状态 | ⏳ |
| TC-FE-21 编辑改期 | P0 | 详情→编辑→改时间→保存 | 成功；提醒 reschedule | ⏳ |
| TC-FE-22 标记完成 | P1 | 详情→标记完成 | 确认后状态=已完成，返回 | ⏳ |
| TC-FE-23 删除 | P0 | 详情→删除 | 确认后删除，返回；首页不再显示 | ⏳ |

### 2.4 多端与登录

| 用例 | 优先级 | 步骤 | 预期 | 结果 |
|---|---|---|---|---|
| TC-FE-30 注册 | P0 | 打开 sys_config `sys.account.registerUser=true`；填注册表单 | 注册成功，可登录 | ⏳ |
| TC-FE-31 登录 | P0 | 账号密码登录 | 进首页，token 存 `App-Token` | ⏳ |
| TC-FE-32 多端同登 | P0 | H5 + App 同账号同时登录 | 两端都在线，互不踢（`app_same_time_login`） | ⏳ |
| TC-FE-33 token 过期 | P1 | token 失效后请求 | 弹"登录过期"确认 → 重登 | ⏳ |

---

## 三、端到端测试（E2E）—— 你最关心的场景

### E2E-01 多端数据同步 ⭐P0
**前置**：H5、App、桌面三端同账号登录。
**步骤**：
1. H5 创建事件"明天 10 点 开会"。
2. App 打开日历首页（下拉刷新）。
3. 桌面端打开日历首页。
**预期**：App、桌面都能看到该事件；任一端改期/完成/删除，其他端刷新后一致。
**结果**：⏳

### E2E-02 手机 App 到点提醒（关进程也响）⭐P0
**前置**：App 绑定极光 registrationId（`POST /push/device`）；极光凭证已配。
**步骤**：
1. App 创建事件"1 分钟后提醒 开庭"。
2. **把 App 切后台 / 杀进程**。
3. 等到点。
**预期**：手机收到**系统级推送通知**（锁屏/通知栏），点击可进 App；`cal_notification` 同时落库。
**结果**：⏳

### E2E-03 电脑端到点提醒 ⭐P0
**前置**：Tauri 桌面端运行（套 H5）。
**步骤**：
1. 桌面端创建事件"1 分钟后提醒"。
2. 保持桌面端运行，到点。
**预期**：系统通知弹出（任务栏/Mac 通知中心）；`cal_notification` 落库。
**结果**：⏳

### E2E-04 语音说任务 ⭐P0
**前置**：H5（或支持语音的端）。
**步骤**：
1. 新建事件页点"语音"，说"明天下午 3 点提醒我开庭"。
2. 点"智能解析"。
3. 核对时间后"创建事件"。
**预期**：语音→文本→草稿回填（title=开庭，时间=明天 15:00）→落库；首页可见。
**结果**：⏳

### E2E-05 重复提醒持续触发 ⭐P1
**步骤**：
1. 创建"每隔 1 分钟提醒 喝水"，开始=现在，结束=现在+5 分钟。
2. 保持后端运行 5 分钟。
**预期**：约触发 5 次，每次落一条 `cal_notification`；结束后不再触发。
**结果**：⏳

### E2E-06 多 worker 安全 ⭐P1
**前置**：`APP_WORKERS=2`，两实例。
**步骤**：建一条提醒，到点观察。
**预期**：只触发一次（一条 `cal_notification`）。
**结果**：⏳

### E2E-07 离线/弱网（后置，v1 可跳过）P2
**预期**：v1 不做离线编辑；弱网下请求失败有明确提示，不脏数据。
**结果**：⏳（后置）

---

## 四、联调 Checklist（按顺序执行）

1. [ ] 后端起 `python app.py --env test`（指向 `ruoyi_fastapi_cal` + redis db=3）
2. [ ] TC-BE-01/03/04：建表、Swagger 上线、回归
3. [ ] 后台 `sys_menu` 加日历权限点（或直接用 admin 账号）
4. [ ] TC-BE-14/20/21：解析→创建→到点触发（先不接推送，验证站内通知）
5. [ ] 前端 `pnpm dev:h5`，`config.js` 的 `baseUrl` 指向后端
6. [ ] TC-FE-01~14：页面导航 + 语音 + 解析 + 创建
7. [ ] E2E-01/04：多端同步 + 语音
8. [ ] 接极光：配凭证 + App 注册设备 → TC-BE-42 + E2E-02/03（真机推送）
9. [ ] TC-BE-30/31 + E2E-06：多 worker 验证

---

## 五、已知限制（v1）

| 项 | 说明 | 后续 |
|---|---|---|
| 实时推送 | 无 WebSocket/SSE，靠下拉刷新/轮询 | 后置加 `common/websocket.py` |
| App 端 ASR | 需装语音插件（小程序自带/App 原生） | H5 先行，App 按需接入 |
| 桌面关机不响 | 桌面端关机后无法提醒 | 桌面常态，可接受 |
| uni-push | 仅 stub，未接 DCloud | 按需补 `UniPushChannel.send` |
| 离线编辑 | 不支持 | 后期本地缓存 + 增量合并 |

---

*联调完成后，把各用例"结果"列从 ⏳ 改为 ✅/❌ 并附 bug 号。*
