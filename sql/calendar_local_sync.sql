-- =====================================================================
-- module_calendar · 本地优先 + 同步 架构 DDL（PostgreSQL）
-- 文件：sql/calendar_local_sync.sql
-- 用途：日历模块（本地优先版）的库表结构 + 预置模板 seed。
--       供部署/环境同步使用（与 ORM Base.metadata.create_all 对齐）。
-- 目标库：ruoyi_fastapi_cal（隔离库）。可重复执行（幂等）。
--
-- 设计要点（见 module_calendar架构说明(前端-后端).md V2.0）：
--   · 服务端只存：事件/模块/标签/事件标签/确认(ack)事实源。
--   · cal_reminder 不再上服务端（各端按标签 remind_rule 本地派生）。
--   · cal_reminder_fire 为"跨端确认静音"的事实源：一端 ack → 别端静音。
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. 模块表 cal_module（用户自定义事务集合，如 刑法案件/日常生活）
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cal_module (
    module_id   BIGSERIAL    PRIMARY KEY,
    user_id     BIGINT       NOT NULL,                       -- 归属用户；0=系统预置(全员可见)
    name        VARCHAR(64)  NOT NULL,
    icon        VARCHAR(64),
    color       VARCHAR(16)  NOT NULL DEFAULT '#2E75B6',     -- 主题色 #RRGGBB
    sort        INTEGER      NOT NULL DEFAULT 0,
    is_preset   CHAR(1)      NOT NULL DEFAULT '0',           -- 0用户自建 1系统预置(不可删,可复制)
    create_by   VARCHAR(64)  DEFAULT '',
    create_time TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    update_by   VARCHAR(64)  DEFAULT '',
    update_time TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    deleted_at  TIMESTAMP                                   -- 软删除（同步用）
);
CREATE INDEX IF NOT EXISTS idx_cal_module_user ON cal_module(user_id);

-- ---------------------------------------------------------------------
-- 2. 标签表 cal_tag（承载提醒规则 remind_rule）★核心
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cal_tag (
    tag_id       BIGSERIAL    PRIMARY KEY,
    module_id    BIGINT       NOT NULL,
    user_id      BIGINT       NOT NULL,                      -- 冗余便于隔离；0=预置
    name         VARCHAR(64)  NOT NULL,
    color        VARCHAR(16)  NOT NULL DEFAULT '#1A3A5C',
    remind_rule  JSONB,                                      -- 提醒规则 JSON（见架构说明 §4.2）
    sort         INTEGER      NOT NULL DEFAULT 0,
    create_by    VARCHAR(64)  DEFAULT '',
    create_time  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    update_by    VARCHAR(64)  DEFAULT '',
    update_time  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    deleted_at   TIMESTAMP,
    CONSTRAINT fk_cal_tag_module FOREIGN KEY (module_id)
        REFERENCES cal_module(module_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_cal_tag_module ON cal_tag(module_id);
CREATE INDEX IF NOT EXISTS idx_cal_tag_user ON cal_tag(user_id);

-- ---------------------------------------------------------------------
-- 3. 事件-标签 关联表 cal_event_tag（多对多）
--    依赖 cal_event 已存在（由 Base.metadata.create_all 创建）。
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cal_event_tag (
    event_id  BIGINT  NOT NULL,
    tag_id    BIGINT  NOT NULL,
    PRIMARY KEY (event_id, tag_id),
    CONSTRAINT fk_cet_event FOREIGN KEY (event_id)
        REFERENCES cal_event(event_id) ON DELETE CASCADE,
    CONSTRAINT fk_cet_tag FOREIGN KEY (tag_id)
        REFERENCES cal_tag(tag_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_cal_event_tag_tag ON cal_event_tag(tag_id);

-- ---------------------------------------------------------------------
-- 4. 确认事实源 cal_reminder_fire（跨端静音用）
--    rule_key = "{tag_id}:{rule_index}"，唯一标识一个事件下某标签某档提醒。
--    一端 ack 后写 ack_at/ack_device，别端 pull 后据此 cancel 本地通知。
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cal_reminder_fire (
    fire_id      BIGSERIAL    PRIMARY KEY,
    user_id      BIGINT       NOT NULL,
    event_id     BIGINT       NOT NULL,
    rule_key     VARCHAR(64)  NOT NULL,                      -- 如 "12:0"
    scheduled_at TIMESTAMP,                                  -- 应触发时间
    fired_at     TIMESTAMP,                                  -- 实际触发时间
    is_resent    CHAR(1)      DEFAULT '0',                   -- 0首次 1补发
    ack_at       TIMESTAMP,                                  -- 任一端确认时间(null=未确认)
    ack_device   VARCHAR(64),                                -- 确认的设备
    status       VARCHAR(16)  DEFAULT 'pending',             -- pending/fired/acked/suppressed
    create_time  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    update_time  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_crf_event FOREIGN KEY (event_id)
        REFERENCES cal_event(event_id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_cal_reminder_fire_key
    ON cal_reminder_fire(user_id, event_id, rule_key);

-- ---------------------------------------------------------------------
-- 5. 现有 cal_event 增列（模块归属 + 优先级）。幂等。
-- ---------------------------------------------------------------------
ALTER TABLE cal_event ADD COLUMN IF NOT EXISTS module_id BIGINT;             -- 归属模块
ALTER TABLE cal_event ADD COLUMN IF NOT EXISTS priority SMALLINT NOT NULL DEFAULT 0;  -- 0低 1中 2高 3紧急
ALTER TABLE cal_event ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP;         -- 软删除(同步用)

-- 注：cal_reminder / cal_notification 在本地优先架构下不再由服务端写入（客户端本地派生），
--     保留旧表不删以免影响历史数据；服务端代码不再向其写入/调度。


-- ---------------------------------------------------------------------
-- 6. 表/字段注释（持久化到 pg_catalog，与 DO 层 Column(comment=...) 保持一致）
--    说明：PostgreSQL 不支持 CREATE TABLE 内联 comment，须用独立的 COMMENT ON 语句；
--          上面各表中的 "-- " 仅为 SQL 文件阅读注释，不会被数据库存储。
--    幂等：COMMENT ON 可重复执行，永远覆盖为最新文案。
-- ---------------------------------------------------------------------

-- 6.1 cal_module
COMMENT ON TABLE  cal_module              IS '日历模块表（用户自定义事务集合）';
COMMENT ON COLUMN cal_module.module_id    IS '模块ID';
COMMENT ON COLUMN cal_module.user_id      IS '归属用户；0=系统预置（全员可见）';
COMMENT ON COLUMN cal_module.name         IS '模块名';
COMMENT ON COLUMN cal_module.icon         IS '图标标识（i-mdi-xxx）';
COMMENT ON COLUMN cal_module.color        IS '主题色（#RRGGBB）';
COMMENT ON COLUMN cal_module.sort         IS '排序';
COMMENT ON COLUMN cal_module.is_preset    IS '是否预置（0用户自建 1系统预置，预置不可删可复制）';
COMMENT ON COLUMN cal_module.create_by    IS '创建者';
COMMENT ON COLUMN cal_module.create_time  IS '创建时间';
COMMENT ON COLUMN cal_module.update_by    IS '更新者';
COMMENT ON COLUMN cal_module.update_time  IS '更新时间';
COMMENT ON COLUMN cal_module.deleted_at   IS '软删除时间（同步用，空=未删除）';

-- 6.2 cal_tag
COMMENT ON TABLE  cal_tag                 IS '日历标签表（含提醒规则模板）';
COMMENT ON COLUMN cal_tag.tag_id          IS '标签ID';
COMMENT ON COLUMN cal_tag.module_id       IS '所属模块（→cal_module）';
COMMENT ON COLUMN cal_tag.user_id         IS '归属用户（冗余便于隔离）；0=预置';
COMMENT ON COLUMN cal_tag.name            IS '标签名';
COMMENT ON COLUMN cal_tag.color           IS '标签色（便利贴色）';
COMMENT ON COLUMN cal_tag.remind_rule     IS '提醒规则 JSON（schedule[] + nag，如 {"schedule":[{"offset":-7,"unit":"day","at":"10:00","priority":1,"label":"7天前"}]}）';
COMMENT ON COLUMN cal_tag.sort            IS '排序';
COMMENT ON COLUMN cal_tag.create_by       IS '创建者';
COMMENT ON COLUMN cal_tag.create_time     IS '创建时间';
COMMENT ON COLUMN cal_tag.update_by       IS '更新者';
COMMENT ON COLUMN cal_tag.update_time     IS '更新时间';
COMMENT ON COLUMN cal_tag.deleted_at      IS '软删除时间（同步用，空=未删除）';

-- 6.3 cal_event_tag
COMMENT ON TABLE  cal_event_tag           IS '事件-标签关联表';
COMMENT ON COLUMN cal_event_tag.event_id  IS '事件ID（→cal_event）';
COMMENT ON COLUMN cal_event_tag.tag_id    IS '标签ID（→cal_tag）';

-- 6.4 cal_reminder_fire
COMMENT ON TABLE  cal_reminder_fire               IS '提醒触发/确认事实源（跨端静音）';
COMMENT ON COLUMN cal_reminder_fire.fire_id       IS '触发实例ID';
COMMENT ON COLUMN cal_reminder_fire.user_id       IS '归属用户ID';
COMMENT ON COLUMN cal_reminder_fire.event_id      IS '关联事件ID';
COMMENT ON COLUMN cal_reminder_fire.rule_key      IS '规则键（如 12:0，即 tag_id:rule_index）';
COMMENT ON COLUMN cal_reminder_fire.scheduled_at  IS '应触发时间';
COMMENT ON COLUMN cal_reminder_fire.fired_at      IS '实际触发时间';
COMMENT ON COLUMN cal_reminder_fire.is_resent     IS '是否补发（0首次 1补发）';
COMMENT ON COLUMN cal_reminder_fire.ack_at        IS '任一端确认时间（null=未确认）';
COMMENT ON COLUMN cal_reminder_fire.ack_device    IS '确认的设备标识';
COMMENT ON COLUMN cal_reminder_fire.status        IS '状态（pending/fired/acked/suppressed）';
COMMENT ON COLUMN cal_reminder_fire.create_time   IS '创建时间';
COMMENT ON COLUMN cal_reminder_fire.update_time   IS '更新时间';

-- 6.5 cal_event 增列注释（表本身及其余字段注释由 cal_event 对应 ORM/DDL 维护）
COMMENT ON COLUMN cal_event.module_id             IS '归属模块（→cal_module，空=未分类）';
COMMENT ON COLUMN cal_event.priority              IS '事件优先级（0低 1中 2高 3紧急）';
COMMENT ON COLUMN cal_event.deleted_at            IS '软删除时间（同步用，空=未删除）';


-- =====================================================================
-- 7. 预置模板 seed（民事 / 刑法）。is_preset='1', user_id=0（全员可见）。
--    固定 module_id/tag_id 便于幂等（ON CONFLICT DO UPDATE/NOTHING）。
-- =====================================================================

-- 6.1 预置模块
INSERT INTO cal_module (module_id, user_id, name, icon, color, sort, is_preset)
VALUES
  (9001, 0, '律师-民事', 'i-mdi-scale-balance', '#1A3A5C', 1, '1'),
  (9002, 0, '律师-刑事', 'i-mdi-gavel',         '#6A1B9A', 2, '1')
ON CONFLICT (module_id) DO UPDATE SET
  name = EXCLUDED.name, icon = EXCLUDED.icon, color = EXCLUDED.color,
  sort = EXCLUDED.sort, is_preset = '1', deleted_at = NULL;

-- 6.2 预置标签（remind_rule 见架构说明 §4.2）
--     民事：立案缴费(立即) / 开庭(D-7/3/1) / 结案归档(+7d)
INSERT INTO cal_tag (tag_id, module_id, user_id, name, color, remind_rule, sort)
VALUES
  (9001, 9001, 0, '立案缴费', '#1A3A5C',
   '{"schedule":[{"offset":0,"unit":"day","at":"now","priority":3,"label":"立案立即"}]}'::jsonb, 1),
  (9002, 9001, 0, '开庭', '#2E75B6',
   '{"schedule":[{"offset":-7,"unit":"day","at":"10:00","priority":1,"label":"7天前"},{"offset":-3,"unit":"day","at":"10:00","priority":2,"label":"3天前"},{"offset":-1,"unit":"day","at":"10:00","priority":3,"label":"明天紧急"}]}'::jsonb, 2),
  (9003, 9001, 0, '结案归档', '#C8380F',
   '{"schedule":[{"offset":7,"unit":"day","at":"10:00","priority":2,"label":"结案7天归档"}]}'::jsonb, 3)
ON CONFLICT (tag_id) DO UPDATE SET
  name = EXCLUDED.name, color = EXCLUDED.color,
  remind_rule = EXCLUDED.remind_rule, sort = EXCLUDED.sort, deleted_at = NULL;

--     刑事：在民事基础上加 证据锁定 / 取保候审（nag 未确认反复响）
INSERT INTO cal_tag (tag_id, module_id, user_id, name, color, remind_rule, sort)
VALUES
  (9004, 9002, 0, '立案缴费', '#1A3A5C',
   '{"schedule":[{"offset":0,"unit":"day","at":"now","priority":3,"label":"立案立即"}]}'::jsonb, 1),
  (9005, 9002, 0, '开庭', '#2E75B6',
   '{"schedule":[{"offset":-7,"unit":"day","at":"10:00","priority":1,"label":"7天前"},{"offset":-3,"unit":"day","at":"10:00","priority":2,"label":"3天前"},{"offset":-1,"unit":"day","at":"10:00","priority":3,"label":"明天紧急"}]}'::jsonb, 2),
  (9006, 9002, 0, '结案归档', '#C8380F',
   '{"schedule":[{"offset":7,"unit":"day","at":"10:00","priority":2,"label":"结案7天归档"}]}'::jsonb, 3),
  (9007, 9002, 0, '证据锁定', '#E65100',
   '{"schedule":[{"offset":-3,"unit":"day","at":"09:00","priority":2,"label":"3天前"},{"offset":-1,"unit":"day","at":"09:00","priority":3,"label":"1天前"}]}'::jsonb, 4),
  (9008, 9002, 0, '取保候审', '#00838F',
   '{"schedule":[{"offset":-3,"unit":"day","at":"09:00","priority":2,"label":"3天前"},{"offset":-1,"unit":"day","at":"09:00","priority":3,"label":"1天前"}],"nag":{"interval_min":60,"max_times":2}}'::jsonb, 5)
ON CONFLICT (tag_id) DO UPDATE SET
  name = EXCLUDED.name, color = EXCLUDED.color,
  remind_rule = EXCLUDED.remind_rule, sort = EXCLUDED.sort, deleted_at = NULL;

-- =====================================================================
-- 完成。校验：
--   SELECT module_id, name, is_preset FROM cal_module ORDER BY module_id;
--   SELECT tag_id, module_id, name, remind_rule FROM cal_tag ORDER BY tag_id;
-- =====================================================================
