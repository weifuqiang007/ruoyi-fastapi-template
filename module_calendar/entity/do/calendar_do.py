"""
module_calendar 实体（本地优先 + 同步 架构 V2.0）

服务端只存：事件 / 模块 / 标签 / 事件标签 / 确认(ack)事实源。
- cal_event / cal_module / cal_tag / cal_event_tag / cal_reminder_fire：服务端同步源。
- cal_reminder / cal_notification：本地优先架构下不再由服务端写入（客户端本地派生），
  保留 ORM 以兼容历史与 create_all，服务端代码不再向其调度/写入。
"""

from datetime import datetime

from sqlalchemy import CHAR, JSON, BigInteger, Column, DateTime, ForeignKey, Integer, SmallInteger, String, Table, Text
from sqlalchemy.dialects.postgresql import JSONB

from config.database import Base


class CalEvent(Base):
    """
    日历事件/任务表（服务端同步源）
    """

    __tablename__ = 'cal_event'
    __table_args__ = {'comment': '日历事件/任务表'}

    event_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='事件ID')
    user_id = Column(BigInteger, nullable=False, comment='归属用户ID（→ sys_user.user_id）')
    title = Column(String(255), nullable=False, comment='任务名称/事件标题')
    contact_name = Column(String(64), nullable=True, comment='任务联系人')
    event_type = Column(String(20), nullable=False, default='reminder', server_default='reminder', comment='事件类型（reminder提醒 / task任务）')
    description = Column(Text, nullable=True, comment='任务详细描述（非必填）')
    location = Column(String(255), nullable=True, comment='事件地点')
    start_at = Column(DateTime, nullable=False, comment='开始/提醒基准时间（标签提前量相对它算）')
    end_at = Column(DateTime, nullable=True, comment='结束时间（可空）')
    is_repeat = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='是否重复提醒（0否 1是）')
    # 取值：none / daily / weekly / interval:<分钟> / cron:<表达式>
    repeat_rule = Column(String(64), nullable=True, default='none', server_default='none', comment='重复规则')
    repeat_start = Column(DateTime, nullable=True, comment='重复提醒开始时间（is_repeat=1必填）')
    repeat_end = Column(DateTime, nullable=True, comment='重复提醒结束时间（is_repeat=1必填）')
    remind_offset_min = Column(Integer, nullable=False, default=0, server_default='0', comment='提前提醒分钟数（手工提醒用）')
    # —— Phase A 新增（模块/优先级）——
    module_id = Column(BigInteger, nullable=True, comment='归属模块（→cal_module，空=未分类）')
    priority = Column(SmallInteger, nullable=False, default=0, server_default='0', comment='事件优先级 0低 1中 2高 3紧急')
    deleted_at = Column(DateTime, nullable=True, comment='软删除（同步用）')
    status = Column(String(20), nullable=False, default='active', server_default='active', comment='状态（active/done/cancelled）')
    ai_parsed_raw = Column(Text, nullable=True, comment='语音/文本原始输入（调优用）')
    create_by = Column(String(64), nullable=True, default='', comment='创建者')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
    update_by = Column(String(64), nullable=True, default='', comment='更新者')
    update_time = Column(DateTime, nullable=True, default=datetime.now, comment='更新时间')


class CalModule(Base):
    """
    日历模块表（用户自定义事务集合，如 刑法案件/日常生活）
    """

    __tablename__ = 'cal_module'
    __table_args__ = {'comment': '日历模块表（用户自定义事务集合）'}

    module_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='模块ID')
    user_id = Column(BigInteger, nullable=False, comment='归属用户；0=系统预置（全员可见）')
    name = Column(String(64), nullable=False, comment='模块名')
    icon = Column(String(64), nullable=True, comment='图标标识 i-mdi-xxx')
    color = Column(String(16), nullable=False, default='#2E75B6', server_default='#2E75B6', comment='主题色 #RRGGBB')
    sort = Column(Integer, nullable=False, default=0, server_default='0', comment='排序')
    is_preset = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='0自建 1系统预置（不可删，可复制）')
    deleted_at = Column(DateTime, nullable=True, comment='软删除（同步用）')
    create_by = Column(String(64), nullable=True, default='', comment='创建者')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
    update_by = Column(String(64), nullable=True, default='', comment='更新者')
    update_time = Column(DateTime, nullable=True, default=datetime.now, comment='更新时间')


class CalTag(Base):
    """
    日历标签表（含提醒规则模板 remind_rule）★核心
    remind_rule JSON 驱动"挂该标签的事件→自动展开多条提醒"（详见架构说明 §4.2）。
    """

    __tablename__ = 'cal_tag'
    __table_args__ = {'comment': '日历标签表（含提醒规则模板）'}

    tag_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='标签ID')
    module_id = Column(BigInteger, nullable=False, comment='所属模块（→cal_module）')
    user_id = Column(BigInteger, nullable=False, comment='归属用户（冗余便于隔离）；0=预置')
    name = Column(String(64), nullable=False, comment='标签名')
    color = Column(String(16), nullable=False, default='#1A3A5C', server_default='#1A3A5C', comment='标签色（便利贴色）')
    remind_rule = Column(JSON().with_variant(JSONB(), 'postgresql'), nullable=True, comment='提醒规则 JSON（schedule[] + nag，如 {"schedule":[{"offset":-7,"unit":"day","at":"10:00","priority":1,"label":"7天前"}],"nag":{"interval_min":30,"max_times":3}}）')
    sort = Column(Integer, nullable=False, default=0, server_default='0', comment='排序')
    deleted_at = Column(DateTime, nullable=True, comment='软删除（同步用）')
    create_by = Column(String(64), nullable=True, default='', comment='创建者')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
    update_by = Column(String(64), nullable=True, default='', comment='更新者')
    update_time = Column(DateTime, nullable=True, default=datetime.now, comment='更新时间')


# 事件 ↔ 标签 多对多
cal_event_tag = Table(
    'cal_event_tag',
    Base.metadata,
    Column('event_id', BigInteger, ForeignKey('cal_event.event_id', ondelete='CASCADE'), primary_key=True),
    Column('tag_id', BigInteger, ForeignKey('cal_tag.tag_id', ondelete='CASCADE'), primary_key=True),
    comment='事件-标签关联表',
)


class CalReminderFire(Base):
    """
    提醒触发/确认 事实源（跨端静音用）

    rule_key = "{tag_id}:{rule_index}" 唯一标识一个事件下某标签某档提醒。
    任一端确认后写 ack_at/ack_device，其他端 pull 后据此 cancel 本地通知。
    """

    __tablename__ = 'cal_reminder_fire'
    __table_args__ = {'comment': '提醒触发/确认事实源（跨端静音）'}

    fire_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='触发实例ID')
    user_id = Column(BigInteger, nullable=False, comment='归属用户')
    event_id = Column(BigInteger, nullable=False, comment='关联事件ID')
    rule_key = Column(String(64), nullable=False, comment='规则键 如 12:0')
    scheduled_at = Column(DateTime, nullable=True, comment='应触发时间')
    fired_at = Column(DateTime, nullable=True, comment='实际触发时间')
    is_resent = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='0首次 1补发')
    ack_at = Column(DateTime, nullable=True, comment='任一端确认时间（null=未确认）')
    ack_device = Column(String(64), nullable=True, comment='确认的设备')
    status = Column(String(16), nullable=False, default='pending', server_default='pending', comment='pending/fired/acked/suppressed')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
    update_time = Column(DateTime, nullable=True, default=datetime.now, comment='更新时间')


# =====================================================================
# 以下为 V1（服务端调度）遗留表，本地优先架构下服务端不再写入，
# 保留模型以兼容历史数据与 create_all。客户端在本地库自建同名结构。
# =====================================================================

class CalReminder(Base):
    """日历提醒计划表（V1 遗留；本地优先架构下由客户端本地派生，服务端不再写入）"""

    __tablename__ = 'cal_reminder'
    __table_args__ = {'comment': '日历提醒计划表（V1遗留，客户端本地派生）'}

    reminder_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='提醒ID')
    event_id = Column(BigInteger, nullable=False, comment='关联事件ID（→ cal_event）')
    user_id = Column(BigInteger, nullable=False, comment='归属用户ID（冗余便于查询）')
    remind_at = Column(DateTime, nullable=False, comment='下次触发时间')
    channel = Column(String(20), nullable=False, default='both', server_default='both', comment='投递通道（in_app/push/both）')
    status = Column(String(20), nullable=False, default='pending', server_default='pending', comment='状态（pending/fired/cancelled/failed）')
    job_id = Column(String(64), nullable=True, comment='APScheduler job id（V1 遗留）')
    fired_at = Column(DateTime, nullable=True, comment='实际触发时间')
    fail_reason = Column(String(500), nullable=True, comment='失败原因（重试参考）')
    tag_id = Column(BigInteger, nullable=True, comment='来源标签（标签驱动提醒）')
    rule_key = Column(String(32), nullable=True, comment='标签规则键 tag_id:idx（去重用）')
    priority = Column(SmallInteger, nullable=False, default=1, server_default='1', comment='本条提醒优先级 1普通 2重要 3紧急')
    create_by = Column(String(64), nullable=True, default='', comment='创建者')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
    update_by = Column(String(64), nullable=True, default='', comment='更新者')
    update_time = Column(DateTime, nullable=True, default=datetime.now, comment='更新时间')


class CalNotification(Base):
    """日历站内通知表（V1 遗留；本地优先架构下提醒通知由客户端本地管理）"""

    __tablename__ = 'cal_notification'
    __table_args__ = {'comment': '日历站内通知表（V1遗留，客户端本地管理）'}

    notification_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='通知ID')
    user_id = Column(BigInteger, nullable=False, comment='收件用户ID')
    event_id = Column(BigInteger, nullable=True, comment='关联事件ID')
    reminder_id = Column(BigInteger, nullable=True, comment='关联提醒ID')
    title = Column(String(255), nullable=False, comment='通知标题')
    content = Column(Text, nullable=True, comment='通知正文')
    is_read = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='是否已读（0未读 1已读）')
    read_at = Column(DateTime, nullable=True, comment='阅读时间')
    channel = Column(String(20), nullable=False, default='in_app', server_default='in_app', comment='实际投递通道（in_app/push）')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')


class CalAiParseLog(Base):
    """日历语义解析记录表（语音/文本 → 结构化事件的解析留痕，便于调优）"""

    __tablename__ = 'cal_ai_parse_log'
    __table_args__ = {'comment': '日历语义解析记录表'}

    log_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='日志ID')
    user_id = Column(BigInteger, nullable=False, comment='用户ID')
    raw_input = Column(Text, nullable=True, comment='原始输入文本')
    parsed_json = Column(Text, nullable=True, comment='结构化输出JSON')
    model = Column(String(64), nullable=True, comment='使用的 provider/model')
    latency_ms = Column(Integer, nullable=True, comment='解析耗时（毫秒）')
    created_at = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
