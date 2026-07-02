# module_calendar 架构说明（前端 ↔ 后端）

> **版本**：V2.0（**本地优先 + 同步** 架构）｜ **日期**：2026-07-01
> **本版相对 V1.0 的根本变化**：提醒的"算时间 + 到点响"从**服务端 APScheduler** 改为**客户端本地调度**；服务端退化为**同步 + 鉴权薄层**。动机见 [`需求.md`](需求.md) R7（数据留本地、Obsidian 式）与"服务器压力小"。
> **决策记录**（按需翻阅）：[`日历提醒_需求对照与重构方案.md`](日历提醒_需求对照与重构方案.md) · [`日历提醒_PhaseA详细设计(模块-标签-优先级).md`](日历提醒_PhaseA详细设计(模块-标签-优先级).md) · [`日历提醒_实现逻辑(本地优先+同步+导航).md`](日历提醒_实现逻辑(本地优先+同步+导航).md)

---

## 一、模块全景（本地优先）

```
┌─────────────────────────────────────────────────────────────────┐
│            终端（同一套 uni-app Vue3 代码）                        │
│   App(iOS/Android) · 桌面(Tauri 套 H5) · H5(仅预览)              │
│                                                                  │
│   ┌─ 本地 SQLite（全量镜像，离线可读写）─────────────────────┐    │
│   │  cal_event / cal_module / cal_tag / cal_event_tag        │    │
│   │  cal_reminder（本地派生：标签规则展开）                    │    │
│   │  cal_reminder_fire（本地：已触发/已确认）  sync_cursor    │    │
│   └──────────────────────────────────────────────────────────┘    │
│        │ 读/写                          │ 标签 remind_rule 展开    │
│   ┌─ 本地提醒引擎 utils/local_reminder.js ───────────────────┐    │
│   │  expand()  schedule(系统本地通知)  foreground 扫描        │    │
│   │  catchUp(补发)  ack(确认→静音)                           │    │
│   └──────────────────────────────────────────────────────────┘    │
│        │ HTTPS（登录后增量同步）                                   │
└────────┼─────────────────────────────────────────────────────────┘
         ▼
┌─────────────────────────────────────────────────────────────────┐
│        服务端 FastAPI（薄同步层 · 鉴权）                          │
│   · 登录/注册（RuoYi）                                            │
│   · /calendar/sync/pull · /sync/push（delta, last-write-wins）   │
│   · /calendar/ack（跨端确认事实源 cal_reminder_fire）             │
│   · event / module / tag CRUD（也被同步复用）                     │
│   ✗ 不跑 APScheduler  ✗ 无 leader 锁  ✗ 无 apscheduler_jobs      │
│   （可选·未来）module_push 极光：全端离线兜底                      │
└─────────────────────────────────────────────────────────────────┘
```

**一句话**：客户端拥有数据、自己调度提醒；服务端只帮多端对齐数据 + 记录"谁已确认"。打开 App 即日历页，底栏 `[日历, 我的]`。

**端能力**（决定能否"关进程也响"）：
| 端 | 可靠本地提醒 | 实现 | 定位 |
|---|---|---|---|
| App(iOS/Android) | ✅ | `plus.push.createMessage({delay})` 系统本地通知 | 主力 |
| 桌面(Tauri) | ✅ | 通知插件 + 托盘常驻 | 主力 |
| H5(浏览器) | ❌（关页就没） | 仅 setTimeout 预览 | 开发预览 |
| 微信小程序 | ❌ | 需服务端订阅消息 | 未来 |

---

## 二、数据归属（哪些本地、哪些同步）

| 表 | 客户端 | 服务端 | 备注 |
|---|---|---|---|
| `cal_event` / `cal_module` / `cal_tag` / `cal_event_tag` | 全量镜像 | 同步源 | `updated_at`/`deleted_at` 增量同步 |
| `cal_reminder`（下次响计划） | **本地派生** | 不存 | 各端按标签 `remind_rule` 本地算 |
| `cal_reminder_fire`（触发/确认） | 本地写 | 同步（ack 事实源） | 一端 ack→别端据此静音 |
| `sync_cursor` | 仅本地 | — | 每台设备各自记上次同步时间 |
| `sys_user` | token | 源 | 登录才同步 |

> **关键**：`cal_reminder` 不上服务端。服务端只存"事件+标签+规则"，每台设备自己算提醒时间、自己调系统通知。服务端连"提醒计划"都不用管。

---

## 三、核心链路

### 3.1 创建事件（本地建 + 同步）
```
App 新建事件（选模块→选标签→预览提醒→startAt+priority）
  → 写本地 cal_event + cal_event_tag
  → expandReminders(): 按标签 remind_rule 本地展开 cal_reminder
  → scheduleLocal(): plus.push.createMessage({delay}) 注册系统通知
  → （登录则）sync.push 增量推服务端 → 别端 pull 后同样展开+注册
```

### 3.2 到点提醒（客户端自己响）
```
系统本地通知到点（App 杀进程也响）→ 点通知拉起 App
或 App 前台：foreground 扫描发现 remind_at<=now 且未 ack
  → 检查是否已被别端 ack（pull 同步来的）→ 是则 cancelLocal 静音
  → 否则弹 in-app 提醒，写本地 cal_reminder_fire(fired)
```

### 3.3 跨端确认静音（R7 核心）
```
设备A 用户点"知道了" → 本地 fire.ack + cancelLocal(本端通知)
                    → sync.push ack(rule_key, ack_at, device=A)
设备B pull 到 ack   → cancelLocal(rule_key) + 本地标 acked → 不再响
```

### 3.4 待机/离线补发
```
App 启动/onShow → catchUp(): 扫"到期未触发"的本地提醒 → 立即弹(标"补发")
                → 开庭日已过 → 升级"紧急补发"文案
                → 重注册未来提醒的系统通知
```

---

## 四、领域模型（Phase A：模块/标签/优先级）

满足 R3（优先级）、R4（自定义模块/标签 + 颜色 + 提醒规则）。**`remind_rule` 是灵魂**。

### 4.1 表（DDL 见 `sql/calendar_local_sync.sql`）
- `cal_module`：用户模块（刑法案件/民法案件/日常生活…），主色。
- `cal_tag`：标签，属于模块；`remind_rule` JSON 驱动提醒展开。
- `cal_event_tag`：事件↔标签多对多。
- `cal_event` 加：`module_id`、`priority`（0低/1中/2高/3紧急）。
- `cal_reminder_fire`：`rule_key, user_id, ack_at, ack_device, status`（ack 事实源）。

### 4.2 `remind_rule` JSON
```jsonc
{ "schedule":[ {"offset":-7,"unit":"day","at":"10:00","priority":1,"label":"7天前"} ],
  "nag": {"interval_min":30,"max_times":3} }   // nag 配置先存，触发放未来
```
- `offset`：相对 `event.start_at`（负=提前，正=延后，0=当天）；`unit` day/hour/minute；`at` "HH:MM" 或 `"now"`(立即)。
- 典型：开庭 D-7/3/1、立案立即、归档 +7d、取保候审 D-3/1+nag。

### 4.3 展开算法（客户端 `local_reminder.js`）
事件挂标签 → 每标签按 `schedule` 各档算 `remind_at = start_at ± offset，置 at 时刻` → 写本地 `cal_reminder(rule_key=f"{tag_id}:{idx}")` → 注册系统通知。改 `start_at` → 删旧（按 rule_key）重展开。

### 4.4 预置模板
`cal_module.is_preset='1'`、`user_id=0`（系统级，全员可见，可复制）：
- **律师-民事**：立案缴费(立即)/开庭(D-7/3/1)/结案归档(+7d)。
- **律师-刑事**：民事基础 + 证据锁定 + 取保候审（D-3/1+nag）。

---

## 五、同步协议

每张同步表带 `id, user_id, updated_at, deleted_at`。
```
pull: GET /calendar/sync/pull?since={cursor}
      ← {events,modules,tags,event_tags,acks,server_now}
      本地按 updated_at 合并；cursor=server_now
push: 本地脏数据(updated_at>cursor 或 local_dirty) → POST /calendar/sync/push
      服务端 last-write-wins 落库；回填最终 updated_at；清 local_dirty
ack : POST /calendar/ack {rule_key,ack_at,ack_device}  // 单条快速上报
```
冲突：`updated_at` 大者赢；删 vs 改 → `deleted_at` 优先。触发：登录后、onShow(>60s)、写后防抖、下拉刷新。

---

## 六、导航（打开即日历 + 我的）

- `pages.json`：`pages` 首项 = `pages/calendar/index`（启动直达日历）；`tabBar.list = [日历, 我的]`。
- 「我的」= 登录/注册 + 同步开关；未登录也能用日历（纯本地）。
- 模块管理：日历页头部按钮 → `pages/calendar/modules`（不占 tab）。

---

## 七、代码落点

### 7.1 服务端（分支 `feat/calendar-local-sync`）
| 文件 | 职责 |
|---|---|
| `sql/calendar_local_sync.sql` | 新表 DDL + `cal_event/cal_reminder` ALTER + 预置 seed（部署/同步用） |
| `entity/do/calendar_do.py` | `CalModule/CalTag/cal_event_tag/CalReminderFire`；`CalEvent`加 module_id/priority |
| `entity/vo/calendar_vo.py` | Module/Tag/Fire/Sync VO |
| `dao/{module,tag,fire,sync}_dao.py` | CRUD + 增量查询 |
| `service/tag_service.py` | 规则展开 **预览**（供 H5/调试；正式展开在客户端） |
| `service/sync_service.py` | pull/push 合并、ack 落库 |
| `controller/sync_controller.py` | `/calendar/sync/*`、`/calendar/ack` |
| `controller/{module,tag}_controller.py` | 模块/标签 CRUD |
| ~~`service/reminder_scheduler.py`~~ | **弃用**（不删文件，标注 deprecated，不再注册） |
| ~~`hooks.py` reconcile~~ | **移除** reconcile 启动钩子 |

### 7.2 客户端（分支 `feat/calendar-local-sync`）
| 文件 | 职责 |
|---|---|
| `utils/localdb.js` | SQLite 封装（建表/CRUD） |
| `utils/local_reminder.js` | expand/scheduleLocal/foreground/catchUp/ack |
| `utils/sync.js` | pull/push/ack |
| `api/calendar.js` | sync + module/tag 接口 |
| `pages/calendar/index.vue` | 便利贴日历（启动页） |
| `pages/calendar/new.vue` | 选模块/标签→预览提醒→创建 |
| `pages/calendar/modules.vue` + `components/RemindRuleEditor.vue` | 模块/标签/规则编辑 |
| `pages/mine/index.vue` | 登录 + 同步开关 |
| `pages.json` | tabBar=[日历,我的]，首项日历 |

---

## 八、与多产品的关系

本模块是**共享积木**：律师代理助理 App、反身性研修系统都长在这套框架上。本地优先 + 同步的设计让每个产品都能"断网可用、多端一致"。

---

*下一步：联调按本文 §三 链路验证；测试用例见 [`module_calendar测试案例.md`](module_calendar测试案例.md)（需补本地展开/同步/ack 静音用例）。*
