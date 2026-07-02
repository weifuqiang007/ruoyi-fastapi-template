# 日历提醒 · Phase A 详细设计（模块 / 标签 / 优先级）

> **版本**：V1.0 ｜ **日期**：2026-07-01
> **所属**：[`日历提醒_需求对照与重构方案.md`](日历提醒_需求对照与重构方案.md) 的 **Phase A**
> **满足诉求**：R3（便利贴风格 + 优先级）、R4（自定义模块/标签 + 颜色 + 提醒规则）
> **状态**：待你过目 → 确认后据此写代码
> **原则**：不破坏现有已联调通过的事件增删改查；新能力增量叠加。

---

## 0. Phase A 做什么、不做什么

**做**：
1. 数据模型：新增"模块 / 标签 / 事件-标签"三表；`cal_event` 加"模块/优先级"；`cal_reminder` 加"标签/规则键/优先级"。
2. 核心能力：**标签的提醒规则（JSON）→ 自动展开成多条提醒**（把 V2.0 写死的 D-7/D-3/D-1 变成用户可配）。
3. 接口：模块/标签 CRUD、事件挂标签、规则展开预览。
4. 两个预置模板（民事 / 刑事），开箱即用、可复制。
5. 前端：模块编辑页、新建事件选模块/标签、便利贴日历 UI。

**不做**（留给后续 Phase）：
- 跨端确认静音（Phase B）
- 强制置顶弹窗 / 桌面玩偶（Phase C/F）
- 本地优先离线同步（Phase D）
- 微信登录（Phase E）
- `nag`（未确认反复响）只**存配置**，触发逻辑放 Phase B

---

## 1. 数据模型

> 用 SQLAlchemy ORM（项目靠 `Base.metadata.create_all` 自动建表）。新增列建议同步给 `cal_*` 表加 `server_default`（沿用现有约定，避免 NOT NULL 插空）。

### 1.1 新增表：`cal_module`（用户模块）

> 一个"模块" = 一类事务集合，如「刑法案件」「民法案件」「日常生活」。决定便利贴主色、聚合标签。

```python
class CalModule(Base):
    __tablename__ = 'cal_module'
    __table_args__ = {'comment': '日历模块表（用户自定义事务集合）'}

    module_id   = Column(BigInteger, primary_key=True, autoincrement=True, comment='模块ID')
    user_id     = Column(BigInteger, nullable=False, comment='归属用户（→sys_user）')
    name        = Column(String(64), nullable=False, comment='模块名，如 刑法案件')
    icon        = Column(String(64), nullable=True, comment='图标标识（i-mdi-xxx）')
    color       = Column(String(16), nullable=False, default='#2E75B6', server_default='#2E75B6', comment='主题色 #RRGGBB')
    sort        = Column(Integer, nullable=False, default=0, server_default='0', comment='排序')
    is_preset   = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='是否系统预置模板（0否 1是，预置不可删，可复制）')
    create_by   = Column(String(64), nullable=True, default='')
    create_time = Column(DateTime, nullable=True, default=datetime.now)
    update_by   = Column(String(64), nullable=True, default='')
    update_time = Column(DateTime, nullable=True, default=datetime.now)
```

### 1.2 新增表：`cal_tag`（标签，承载提醒规则）★核心

> 标签属于某模块，如「开庭」「取保候审」「证据锁定」。**`remind_rule` 是灵魂**——它定义"挂这个标签的事件，会在何时生成哪些提醒"。

```python
class CalTag(Base):
    __tablename__ = 'cal_tag'
    __table_args__ = {'comment': '日历标签表（含提醒规则模板）'}

    tag_id       = Column(BigInteger, primary_key=True, autoincrement=True, comment='标签ID')
    module_id    = Column(BigInteger, nullable=False, comment='所属模块（→cal_module）')
    user_id      = Column(BigInteger, nullable=False, comment='归属用户（冗余便于隔离）')
    name         = Column(String(64), nullable=False, comment='标签名，如 开庭')
    color        = Column(String(16), nullable=False, default='#1A3A5C', server_default='#1A3A5C', comment='标签色（便利贴色）')
    remind_rule  = Column(JSON, nullable=True, comment='提醒规则 JSON，见 §2')   # postgres jsonb
    sort         = Column(Integer, nullable=False, default=0, server_default='0', comment='排序')
    create_by    = Column(String(64), nullable=True, default='')
    create_time  = Column(DateTime, nullable=True, default=datetime.now)
    update_by    = Column(String(64), nullable=True, default='')
    update_time  = Column(DateTime, nullable=True, default=datetime.now)
```

> `JSON` 用 `from sqlalchemy import JSON`；postgres 下自动映射 jsonb。规则 Schema 见第 2 节。

### 1.3 新增表：`cal_event_tag`（事件 ↔ 标签，多对多）

```python
cal_event_tag = Table(
    'cal_event_tag', Base.metadata,
    Column('event_id', BigInteger, ForeignKey('cal_event.event_id', ondelete='CASCADE'), primary_key=True),
    Column('tag_id',   BigInteger, ForeignKey('cal_tag.tag_id', ondelete='CASCADE'), primary_key=True),
    comment='事件-标签关联表',
)
```

### 1.4 改 `cal_event`（加模块、优先级）

```python
# 在 CalEvent 现有列后追加：
module_id = Column(BigInteger, nullable=True, comment='归属模块（→cal_module，空=未分类）')
priority  = Column(SmallInteger, nullable=False, default=0, server_default='0',
                   comment='事件优先级 0低 1中 2高 3紧急')
# 说明：base 不新增字段——标签规则的提前量统一相对 cal_event.start_at 计算（见 §3）。
```

> 老数据：`module_id=NULL`（未分类，便利贴灰色）、`priority=0`。

### 1.5 改 `cal_reminder`（加标签溯源 + 规则键 + 优先级）

```python
# 在 CalReminder 现有列后追加：
tag_id    = Column(BigInteger, nullable=True, comment='来源标签（→cal_tag，空=手工提醒）')
rule_key  = Column(String(32), nullable=True, comment='标签规则键，如 "12:0"（tag_id:rule_index）；手工提醒为空。用于去重/改期')
priority  = Column(SmallInteger, nullable=False, default=1, server_default='1', comment='本条提醒优先级 1普通 2重要 3紧急（驱动弹窗配色）')
```

> **去重约束**：同一 `(event_id, tag_id, rule_key)` 最多一条 pending/fired（由 `tag_service.expand_reminders` 重展开前先删旧保证，Phase A 不加数据库唯一索引以免影响手工提醒）。

### 1.6 枚举

| 取值 | 含义 |
|---|---|
| `cal_event.priority` | 0低 / 1中 / 2高 / 3紧急 |
| `cal_reminder.priority` | 1普通 / 2重要 / 3紧急 |
| `cal_module.is_preset` | 0用户自建 / 1系统预置（不可删，可复制） |

---

## 2. `remind_rule` JSON Schema ★（R4 的核心）

一个标签的 `remind_rule` 描述"挂该标签的事件，相对 `event.start_at` 生成哪些提醒"。

### 2.1 Schema

```jsonc
{
  "schedule": [          // 必填，触发档位数组；每个元素 = 一条 cal_reminder
    {
      "offset": -7,      // int，相对 start_at 的偏移；负=提前，正=延后，0=当天
      "unit": "day",     // day | hour | minute
      "at": "10:00",     // "HH:MM" 当天该时刻触发；特殊值 "now" = 立即（事件创建/挂标签时刻）
      "priority": 1,     // 1普通 2重要 3紧急（决定弹窗配色/强度）
      "label": "提前7天" // 显示用，可空
    }
  ],
  "nag": {               // 可空；未确认时的"反复提醒"。Phase A 仅存储，Phase B 生效
    "interval_min": 30,  // 每隔 N 分钟再响
    "max_times": 3       // 最多额外响几次
  }
}
```

### 2.2 三类典型标签的规则（对应 V2.0 的五种提醒，但可配）

**开庭（多档提前）**
```json
{ "schedule": [
    {"offset": -7, "unit": "day", "at": "10:00", "priority": 1, "label": "7天前"},
    {"offset": -3, "unit": "day", "at": "10:00", "priority": 2, "label": "3天前"},
    {"offset": -1, "unit": "day", "at": "10:00", "priority": 3, "label": "明天紧急"} ] }
```

**立案缴费（立即）**
```json
{ "schedule": [ {"offset": 0, "unit": "day", "at": "now", "priority": 3, "label": "立案立即"} ] }
```

**结案归档（延后 +7 天）**
```json
{ "schedule": [ {"offset": 7, "unit": "day", "at": "10:00", "priority": 2, "label": "结案7天归档"} ] }
```

**取保候审（自定义，R4 的典型例子）**
```json
{ "schedule": [
    {"offset": -3, "unit": "day", "at": "09:00", "priority": 2, "label": "提前3天"},
    {"offset": -1, "unit": "day", "at": "09:00", "priority": 3, "label": "提前1天"} ],
  "nag": {"interval_min": 60, "max_times": 2} }
```

> 这正是需求.md 原文"需要提前三天提醒我该取保候审了、在什么时间段提醒、提醒多少次"的直接落地。

---

## 3. 标签 → 提醒展开算法（`tag_service.expand_reminders`）

> 把一个事件的标签集合，按各自 `remind_rule` 展开成 `cal_reminder` 行并注册调度。**这是把 V2.0 写死的 `ReminderRules` 变成数据驱动**。

### 3.1 伪代码

```python
async def expand_reminders(db, event, tags):
    """
    事件创建/改期/挂标签时调用。
    先清除该事件下【标签驱动】的旧提醒（rule_key 非空），再按标签重展开。
    手工提醒（rule_key 为空）不动。
    """
    base = event.start_at                       # 提前量基准 = 事件开始时间
    # 1. 清旧（仅标签驱动的）
    await ReminderDao.delete_by_event(db, event.event_id, only_tag_driven=True)

    for tag in tags:
        rule = parse_json(tag.remind_rule) or {"schedule": []}
        for idx, entry in enumerate(rule["schedule"]):
            remind_at = _compute(base, entry)   # 见 3.2
            if remind_at is None: continue
            reminder = CalReminder(
                event_id=event.event_id, user_id=event.user_id,
                remind_at=remind_at, status='pending',
                tag_id=tag.tag_id, rule_key=f"{tag.tag_id}:{idx}",
                priority=entry.get("priority", 1),
                channel='both',
            )
            await ReminderDao.add(db, reminder)
            # 落库后再注册调度（与现有 event_service 一致：先持久化再 schedule）
            schedule_reminder(reminder.reminder_id, remind_at,
                              is_repeat='0', repeat_rule='none', ...)  # 标签提醒默认一次性
```

### 3.2 时间计算 `_compute(base, entry)`

```python
def _compute(base: datetime, entry: dict) -> datetime | None:
    at = entry.get("at", "09:00")
    unit = entry.get("unit", "day")
    offset = int(entry.get("offset", 0))
    if at == "now":                              # 立即（如立案缴费）
        return datetime.now(APP_TZ)             # 注：完整"事件驱动立即触发"在 Phase B
    # 偏移
    if unit == "day":   day = (base + timedelta(days=offset)).date()
    elif unit == "hour": day = (base + timedelta(hours=offset)).date()
    else:               day = (base + timedelta(minutes=offset)).date()
    hh, mm = (int(x) for x in at.split(":"))
    return datetime.combine(day, time(hh, mm), tzinfo=APP_TZ)
```

### 3.3 联动时机（改 `event_service`）

| 触发 | 动作 |
|---|---|
| 创建事件（带 `tagIds`） | 落 event + 关联 cal_event_tag + `expand_reminders` |
| 编辑事件改 `start_at` | 删旧标签提醒 → 重新 `expand_reminders`（同 `rule_key` 幂等） |
| 事件加/减标签 | 同上（按当前标签集合重展开） |
| 删除事件 | 级联删 cal_event_tag、cal_reminder（标签驱动 + 手工全删） |
| 删除标签 | 对所有引用它的 event，删其 `rule_key` 以 `tag_id:` 开头的提醒，再 cancel job |
| 改标签 `remind_rule` | （可选 Phase A）提示"将影响 N 个事件，是否重展开"→ 批量重展开 |

---

## 4. 接口契约

> 沿用 `APIRouterPro` + `UserInterfaceAuthDependency` + `ResponseUtil`；字段 camelCase。权限点需后台 `sys_menu` 配置（超管直接可用）。

### 4.1 模块 `/calendar/module`

| 方法 | 路径 | 入参 | 返回 |
|---|---|---|---|
| POST | `/calendar/module` | `{name, icon?, color, sort?}` | `data=Module` |
| GET | `/calendar/module/list` | — | `data=Module[]`（仅本人 + 预置） |
| PUT | `/calendar/module` | `{moduleId, name?, color?, sort?}` | `msg` |
| DELETE | `/calendar/module/{moduleId}` | path | `msg`（预置不可删；有标签时提示先删标签） |
| POST | `/calendar/module/{moduleId}/copy` | path + `{newName}` | `data=Module`（复制预置模板成自己的） |

### 4.2 标签 `/calendar/tag`

| 方法 | 路径 | 入参 | 返回 |
|---|---|---|---|
| POST | `/calendar/tag` | `{moduleId, name, color, remindRule}` | `data=Tag` |
| GET | `/calendar/tag/list` | query `moduleId?` | `data=Tag[]` |
| PUT | `/calendar/tag` | `{tagId, name?, color?, remindRule?}` | `msg` |
| DELETE | `/calendar/tag/{tagId}` | path | `msg`（级联清提醒） |
| **POST** | **`/calendar/tag/{tagId}/preview`** | `{baseAt:"2026-07-10T00:00:00"}` | `data=[{remindAt, priority, label}]` ★建事件前预览会生成几条提醒 |

> `remindRule` 即 §2 的 JSON；前后端约定用对象传，后端 `JSON` 列存。

### 4.3 事件（扩展现有 `/calendar/event`）

`POST /calendar/event` 与 `PUT` 在原 body 基础上**新增可选字段**：

```jsonc
{
  "title": "王某交通事故案",
  "startAt": "2026-07-10T14:00:00",   // 既有：开庭日（=标签提前量基准）
  "module": { "moduleId": 5 },         // 新增：归属模块
  "priority": 2,                       // 新增：事件优先级 0/1/2/3
  "tagIds": [12, 18],                  // 新增：挂的标签（决定自动提醒）
  ... 既有字段（contactName/description/location/isRepeat...）不变
}
```

返回同既有 `data=Event`，并多带 `tags:[{tagId,name,color}]`、`priority`、`module`。

> **兼容**：`tagIds/module/priority` 全可选；不传则与现有行为完全一致（手工提醒走 `is_repeat/repeat_rule`）。

### 4.4 权限点（新增）

`calendar:module:add` / `calendar:module:list` / `calendar:module:edit` / `calendar:module:remove`
`calendar:tag:add` / `calendar:tag:list` / `calendar:tag:edit` / `calendar:tag:remove`

---

## 5. 预置模板（seed，开箱即用）

> 预置模块 `is_preset='1'`、`user_id=0`（系统级，所有用户可见）；用户"复制"后变 `user_id=本人`、`is_preset='0'`。

**模块①「律师-民事」**（色 `#1A3A5C` 深蓝）
| 标签 | color | remind_rule（简） |
|---|---|---|
| 立案缴费 | `#1A3A5C` | 立即，priority 3 |
| 开庭 | `#2E75B6` | D-7/D-3/D-1 @10:00，priority 1/2/3 |
| 结案归档 | `#C8380F` | +7d @10:00，priority 2 |

**模块②「律师-刑事」**（色 `#6A1B9A` 紫，在民事基础上加）
| 标签 | color | remind_rule |
|---|---|---|
| 证据锁定 | `#E65100` | D-3/D-1 @09:00，priority 2/3 |
| 取保候审 | `#00838F` | D-3/D-1 @09:00，priority 2/3，nag 60min×2 |

> 这两套覆盖需求.md 里"民法/刑法不同关注点"的例子，并直接对应 V2.0 的五种提醒——但现在是**可改可删可新建**的模板，不是写死的代码。

seed 落地：在 `module_calendar/` 加一个 `seed/preset_modules.py`（或 `sql/` 加 `cal_preset.sql`），由 `hooks.py` 启动时幂等插入（`ON CONFLICT DO NOTHING`，按 `module_id`/`tag_id` 预占固定 ID）。

---

## 6. 前端

### 6.1 页面/文件清单（`ruoyi-fastapi-app`，分支 `feat/calendar`）

| 文件 | 动作 | 说明 |
|---|---|---|
| `src/api/calendar.js` | 改 | 加 module/tag CRUD + preview + event 带 tagIds/priority/moduleId |
| `src/pages/calendar/index.vue` | 改 | 便利贴风格重做（见 6.2） |
| `src/pages/calendar/new.vue` | 改 | 选模块→选标签→预览提醒→startAt+priority（见 6.3） |
| `src/pages/calendar/modules.vue` | 新 | 模块编辑 + 标签管理 + 规则配置器（见 6.4） |
| `src/pages/calendar/components/RemindRuleEditor.vue` | 新 | `remind_rule` 可视化编辑组件（增删 schedule 行、nag 配置） |
| `src/pages.json` | 改 | 注册 `pages/calendar/modules` |

### 6.2 便利贴日历（`index.vue` 改造）

```
┌─ 2026年 7月 ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐   [📅模块]  [➕新建]
│  ◀  7月  ▶      今天: 7/1(二)
├──┬──┬──┬──┬──┬──┬──┤
│一│二│三│四│五│六│日│
│  │ 1│ 2│ 3│ 4│ 5│ 6│
│  │  ┃│  │  │  │  │  │
├──┼──┼──┼──┼──┼──┼──┤
│ 7│ 8│ 9│10│11│12│13│
│  │  │  │▒▒│  │  │  │      ← 7/10 那格贴便利贴
│  │  │  │▒▒│  │  │  │
├──┴──┴──┴──┴──┴──┴──┤
│ 当日事件（便利贴卡）:                  │
│  ┌─────────────┐ ┌─────────────┐     │
│  │🟦开庭 优先级:高 │ │🟪取保候审 中  │     │  ← 卡片色=标签色，大小/折角=优先级
│  │王某交通案     │ │李某盗窃案     │     │
│  │7/10 14:00     │ │7/10 09:00    │     │
│  └─────────────┘ └─────────────┘     │
└──────────────────────────────────────┘
```

- 有事件的日期右上角小圆点（标签色）；选中某日 → 下方/右侧出便利贴卡列表。
- 卡片：背景 = 标签色浅色版，左边竖条 = 标签色；优先级越高卡片越"突出"（边框/折角/置顶）。
- 点卡片 → `detail.vue`；点空白日 → `new.vue?date=...`。

### 6.3 新建事件（`new.vue` 增强）

```
新建事件
┌───────────────────────────────────────────┐
│ 模块: [刑事案件 ▼]   (决定可选标签 + 主色)    │
│ 标签: ☑开庭  ☑取保候审  ☐证据锁定  ☐立案缴费  │
│ ───────────────────────────────────────── │
│ 📌将生成 5 条提醒（基于开始时间）:           │   ← 调 /tag/preview 实时算
│   · 7/3 10:00 开庭·7天前                   │
│   · 7/9 10:00 开庭·明天紧急                 │
│   · 7/7 09:00 取保候审·3天前 …              │
│ ───────────────────────────────────────── │
│ 标题: [李某盗窃案___________]               │
│ 联系人:[________] 地点:[________]           │
│ 开始时间:[2026-07-10 14:00] 📅             │   ← = 标签提前量基准
│ 优先级: [低] [中●] [高] [紧急]              │
│ 描述: [_____________________]              │
│                          [取消] [创建事件]   │
└───────────────────────────────────────────┘
```

- 选模块后标签联动；勾选标签后调 `preview`（传 startAt）显示将生成的提醒，**用户改 startAt 自动刷新预览**。
- 不挂标签也能用（退化为现有手工提醒）。

### 6.4 模块编辑（`modules.vue` 新）

```
模块管理                              [➕新建模块]  [从模板复制]
┌─────────────────────────┐
│ 🟪 刑事案件  (我的)       │  展开 ▼
│   标签:                  │
│   · 🟪开庭   D-7/3/1   编辑│
│   · 🟦取保候审 D-3/1 nag 编辑│   ← 进 RemindRuleEditor
│   · 🟧证据锁定 D-3/1   编辑│
│   [+ 加标签]             │
├─────────────────────────┤
│ 🟦 律师-民事  (预置)      │  [复制成我的]
├─────────────────────────┤
│ 🟩 日常生活  (我的)       │
└─────────────────────────┘

RemindRuleEditor（弹层）:
  触发档位:
   [提前][-7][天] 于 [10:00] 优先级[普通▼] ✕
   [提前][-3][天] 于 [10:00] 优先级[重要▼] ✕
   [+ 加一档]
  未确认反复响(可空): 每 [30] 分钟，最多 [3] 次
  [保存]
```

---

## 7. 改动点清单（写代码时的 checklist）

### 后端 `module_calendar`
| 文件 | 动作 | 内容 |
|---|---|---|
| `entity/do/calendar_do.py` | 改 | 加 `CalModule`、`CalTag`、`cal_event_tag`；`CalEvent` 加 `module_id/priority`；`CalReminder` 加 `tag_id/rule_key/priority` |
| `entity/vo/calendar_vo.py` | 改 | 加 `CalModuleModel/CalTagModel/RemindRuleModel`；`CalEventModel` 加 `moduleId/priority/tagIds` |
| `dao/module_dao.py`、`dao/tag_dao.py` | 新 | CRUD |
| `dao/reminder_dao.py` | 改 | `delete_by_event(only_tag_driven)`、按 `rule_key` 批量删 |
| `service/tag_service.py` | 新 | `expand_reminders`、`compute_rule_preview`、`on_tag_deleted_cascade` |
| `service/event_service.py` | 改 | add/edit/delete 联动 `expand_reminders`；改 `start_at` 重展开 |
| `controller/calendar_controller.py` | 改 | 加 `/module/*`、`/tag/*`、`/tag/{id}/preview`；event 接口接新字段 |
| `seed/preset_modules.py` | 新 | 幂等插民事/刑事预置 |
| `hooks.py` | 改 | 启动调预置 seed |

### 前端 `ruoyi-fastapi-app`
见 §6.1 表。

---

## 8. 兼容与迁移

- **老事件**：`module_id=NULL`（便利贴灰底）、`priority=0`；老 `cal_reminder`（手工）`tag_id/rule_key=NULL`，继续按 `is_repeat/repeat_rule` 工作，互不干扰。
- **建表**：`Base.metadata.create_all` 自动建新表；`cal_event/cal_reminder` 加列需 `ALTER TABLE`（项目用 create_all 不自动加列，建议补一个 alembic 迁移或一次性 `ALTER` 脚本，给 `.env.cal` 库执行）。`server_default` 保证老行有默认值。
- **灰度**：前端不挂标签 = 现有体验；挂标签 = 新体验。可并行。

---

## 9. 验收用例（Phase A）

| 用例 | 预期 |
|---|---|
| 建模块"刑法"+建标签"取保候审"(D-3/D-1 @09:00, nag 60×2) | 落库 `cal_module/cal_tag`，`remind_rule` JSON 正确 |
| 复制预置"律师-民事" | 生成自己的模块+3 个标签，规则与预置一致 |
| 建事件挂"开庭"标签，startAt=7/10 14:00 | 自动生成 3 条 `cal_reminder`（7/3、7/7、7/9 的 10:00），`rule_key` 各异，job 注册 |
| `POST /tag/{id}/preview {baseAt:7/10}` | 返回上述 3 条预计提醒 |
| 改事件 startAt 为 7/15 | 旧 3 条标签提醒被删、按新日期重生成 3 条（手工提醒不动） |
| 删"开庭"标签 | 该事件下开庭相关提醒被清 + job 取消 |
| 便利贴日历 | 事件以标签色便利贴展示，优先级影响卡片样式 |
| 不挂标签建事件 | 与现有行为一致（手工提醒） |
| 老数据回归 | 历史 event 仍可见可编辑，未分类灰色便利贴 |

---

## 10. 留给后续 Phase 的接口（先不实现，仅确保设计不挡路）

- `cal_reminder.priority` / 标签 `nag` 配置 → Phase B（跨端静音 + nag 触发）读取。
- 弹窗配色按 `priority` → Phase C（强弹窗）读取。
- `cal_event_tag` 的本地镜像 → Phase D（本地优先同步）。
- 预置模板的"复制"是 Phase A 内；后续可加"模板市场/分享"。

---

*确认本设计后，我按 §7 checklist 从后端建表 + `tag_service` + 预置模板 开始落码，再接前端。如有字段/规则要调整（比如 priority 档位、remind_rule 结构、预置模板内容），现在改成本最低。*
