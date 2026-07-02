from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CalEventModel(BaseModel):
    """
    日历事件/任务 模型（新增/编辑/详情通用）

    说明：服务端为同步源，提醒由客户端按所挂标签的 remind_rule 本地展开，
    故本模型携带 tag_ids 仅用于服务端维护 cal_event_tag 关联。
    """

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)

    event_id: int | None = Field(default=None, description='事件ID')
    user_id: int | None = Field(default=None, description='归属用户ID（→ sys_user.user_id）')
    title: str | None = Field(default=None, description='任务名称/事件标题')
    contact_name: str | None = Field(default=None, description='任务联系人')
    event_type: Literal['reminder', 'task'] | None = Field(default='reminder', description='事件类型（reminder提醒 / task任务）')
    description: str | None = Field(default=None, description='任务详细描述（非必填）')
    location: str | None = Field(default=None, description='事件地点')
    start_at: datetime | None = Field(default=None, description='开始/提醒基准时间（标签提前量相对它计算）')
    end_at: datetime | None = Field(default=None, description='结束时间（可空）')
    is_repeat: Literal['0', '1'] | None = Field(default='0', description='是否重复提醒（0否 1是）')
    repeat_rule: str | None = Field(default='none', description='重复规则（none/daily/weekly/interval:<分钟>/cron:<表达式>）')
    repeat_start: datetime | None = Field(default=None, description='重复提醒开始时间（is_repeat=1必填）')
    repeat_end: datetime | None = Field(default=None, description='重复提醒结束时间（is_repeat=1必填）')
    remind_offset_min: int | None = Field(default=0, description='提前提醒分钟数（手工提醒用）')
    # —— Phase A 新增（模块/优先级）——
    module_id: int | None = Field(default=None, description='归属模块（→cal_module，空=未分类）')
    priority: int | None = Field(default=0, description='事件优先级（0低 1中 2高 3紧急）')
    tag_ids: list[int] | None = Field(default=None, description='所挂标签ID列表（创建/编辑时传入，驱动提醒展开）')
    status: Literal['active', 'done', 'cancelled'] | None = Field(default='active', description='状态（active生效 / done已完成 / cancelled已取消）')
    ai_parsed_raw: str | None = Field(default=None, description='语音/文本原始输入（调优用）')
    deleted_at: datetime | None = Field(default=None, description='软删除时间（同步用，空=未删除）')
    create_time: datetime | None = Field(default=None, description='创建时间')
    update_time: datetime | None = Field(default=None, description='更新时间')


class CalEventPageQueryModel(BaseModel):
    """
    日历事件分页查询模型（我的日历列表）

    查询条件语义见各字段 description：标题模糊、类型/状态精确、开始时间范围。
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    title: str | None = Field(default=None, description='任务名称/事件标题（模糊匹配）')
    event_type: Literal['reminder', 'task'] | None = Field(default=None, description='事件类型（精确匹配：reminder提醒 / task任务）')
    status: Literal['active', 'done', 'cancelled'] | None = Field(default=None, description='状态（精确匹配：active/done/cancelled；不传则默认排除 cancelled）')
    begin_time: str | None = Field(default=None, description='开始时间下界（范围查询，YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS）')
    end_time: str | None = Field(default=None, description='开始时间上界（范围查询，YYYY-MM-DD 或 YYYY-MM-DD HH:MM:SS）')
    page_num: int = Field(default=1, description='当前页码（从1开始）')
    page_size: int = Field(default=20, description='每页记录数')


class CalEventParseRequestModel(BaseModel):
    """
    语音/文本 → 事件草稿 解析请求
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    text: str = Field(description='输入文本（前端 ASR 后的文本 或 直接输入）')


class CalEventDraftModel(BaseModel):
    """
    语义结构化输出的事件草稿（解析结果）
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    title: str | None = Field(default=None, description='任务名称')
    contact_name: str | None = Field(default=None, description='任务联系人')
    description: str | None = Field(default=None, description='详细描述')
    location: str | None = Field(default=None, description='地点')
    start_at: datetime | None = Field(default=None, description='开始/提醒时间')
    end_at: datetime | None = Field(default=None, description='结束时间')
    is_repeat: Literal['0', '1'] = Field(default='0', description='是否重复提醒（0否 1是）')
    repeat_rule: str = Field(default='none', description='重复规则（none/daily/weekly/interval:<分钟>/cron:<表达式>）')
    repeat_start: datetime | None = Field(default=None, description='重复开始时间')
    repeat_end: datetime | None = Field(default=None, description='重复结束时间')
    confidence: float = Field(default=0.0, description='解析置信度（0~1）')
    source: str = Field(default='heuristic', description='解析来源（heuristic启发式 / ai大模型）')


class CalReminderModel(BaseModel):
    """
    提醒计划模型（V1 遗留；本地优先架构下提醒由客户端本地派生，本模型仅作历史兼容/同步读取）
    """

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True)

    reminder_id: int | None = Field(default=None, description='提醒ID')
    event_id: int | None = Field(default=None, description='关联事件ID')
    user_id: int | None = Field(default=None, description='归属用户ID')
    remind_at: datetime | None = Field(default=None, description='下次触发时间')
    channel: Literal['in_app', 'push', 'both'] | None = Field(default='both', description='投递通道（in_app站内 / push推送 / both两者）')
    status: Literal['pending', 'fired', 'cancelled', 'failed'] | None = Field(default='pending', description='状态（pending待触发 / fired已触发 / cancelled已取消 / failed失败）')
    job_id: str | None = Field(default=None, description='调度 job id（V1 遗留）')
    fired_at: datetime | None = Field(default=None, description='实际触发时间')


class CalNotificationModel(BaseModel):
    """
    站内通知模型（V1 遗留；本地优先架构下通知由客户端本地管理，本模型仅作历史兼容/同步读取）
    """

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True)

    notification_id: int | None = Field(default=None, description='通知ID')
    user_id: int | None = Field(default=None, description='收件用户ID')
    event_id: int | None = Field(default=None, description='关联事件ID')
    reminder_id: int | None = Field(default=None, description='关联提醒ID')
    title: str | None = Field(default=None, description='通知标题')
    content: str | None = Field(default=None, description='通知正文')
    is_read: Literal['0', '1'] | None = Field(default='0', description='是否已读（0未读 1已读）')
    read_at: datetime | None = Field(default=None, description='阅读时间')
    channel: Literal['in_app', 'push'] | None = Field(default='in_app', description='实际投递通道（in_app站内 / push推送）')
    create_time: datetime | None = Field(default=None, description='创建时间')


class DeleteCalEventModel(BaseModel):
    """
    删除事件模型
    """

    model_config = ConfigDict(alias_generator=to_camel)

    event_ids: str = Field(description='需要删除的事件ID（逗号分隔，如 "1,2,3"）')


# =====================================================================
# Phase A：模块 / 标签 / 触发确认
# =====================================================================


class CalModuleModel(BaseModel):
    """日历模块模型（CRUD + 同步条目）"""

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)

    module_id: int | None = Field(default=None, description='模块ID')
    user_id: int | None = Field(default=None, description='归属用户（0=系统预置，全员可见）')
    name: str | None = Field(default=None, description='模块名')
    icon: str | None = Field(default=None, description='图标标识（i-mdi-xxx）')
    color: str | None = Field(default='#2E75B6', description='主题色（#RRGGBB）')
    sort: int | None = Field(default=0, description='排序（升序）')
    is_preset: Literal['0', '1'] | None = Field(default='0', description='是否预置（0用户自建 1系统预置，预置不可删可复制）')
    deleted_at: datetime | None = Field(default=None, description='软删除时间（同步用，空=未删除）')
    create_time: datetime | None = Field(default=None, description='创建时间')
    update_time: datetime | None = Field(default=None, description='更新时间')


class CalTagModel(BaseModel):
    """日历标签模型（含 remind_rule，提醒规则模板）"""

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)

    tag_id: int | None = Field(default=None, description='标签ID')
    module_id: int | None = Field(default=None, description='所属模块（→cal_module）')
    user_id: int | None = Field(default=None, description='归属用户（0=预置，冗余便于隔离）')
    name: str | None = Field(default=None, description='标签名')
    color: str | None = Field(default='#1A3A5C', description='标签色（便利贴色，#RRGGBB）')
    remind_rule: dict | None = Field(default=None, description='提醒规则 JSON（schedule[] + nag，如 {"schedule":[{"offset":-7,"unit":"day","at":"10:00","priority":1,"label":"7天前"}]}）')
    sort: int | None = Field(default=0, description='排序（升序）')
    deleted_at: datetime | None = Field(default=None, description='软删除时间（同步用，空=未删除）')
    create_time: datetime | None = Field(default=None, description='创建时间')
    update_time: datetime | None = Field(default=None, description='更新时间')


class CalEventTagModel(BaseModel):
    """事件-标签 关联（同步条目）"""

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)

    event_id: int | None = Field(default=None, description='事件ID（→cal_event）')
    tag_id: int | None = Field(default=None, description='标签ID（→cal_tag）')


class CalReminderFireModel(BaseModel):
    """提醒触发/确认 记录（跨端静音事实源）"""

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)

    fire_id: int | None = Field(default=None, description='触发实例ID')
    user_id: int | None = Field(default=None, description='归属用户ID')
    event_id: int | None = Field(default=None, description='关联事件ID')
    rule_key: str | None = Field(default=None, description='规则键（如 12:0，即 tag_id:rule_index）')
    scheduled_at: datetime | None = Field(default=None, description='应触发时间')
    fired_at: datetime | None = Field(default=None, description='实际触发时间')
    is_resent: Literal['0', '1'] | None = Field(default='0', description='是否补发（0首次 1补发）')
    ack_at: datetime | None = Field(default=None, description='任一端确认时间（空=未确认）')
    ack_device: str | None = Field(default=None, description='确认的设备标识')
    status: Literal['pending', 'fired', 'acked', 'suppressed'] | None = Field(default='pending', description='状态（pending待触发 / fired已触发 / acked已确认 / suppressed已抑制）')
    update_time: datetime | None = Field(default=None, description='更新时间')


class TagPreviewRequestModel(BaseModel):
    """标签规则展开预览请求：给定基准时间，预览会生成哪些提醒"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    base_at: datetime = Field(description='基准时间（通常 = 事件 startAt）')


class TagPreviewItemModel(BaseModel):
    """单条预览结果"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    remind_at: datetime | None = Field(default=None, description='计算出的触发时间')
    priority: int = Field(default=1, description='优先级（1普通 2重要 3紧急）')
    label: str | None = Field(default=None, description='显示文案')
    rule_key: str | None = Field(default=None, description='规则键（tag_id:idx）')


# =====================================================================
# 同步协议（pull / push / ack）
# =====================================================================


class SyncPullRequest(BaseModel):
    """增量拉取：取 since 之后变更的行"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    since: datetime | None = Field(default=None, description='上次同步时间（增量边界）；空=全量拉取')


class SyncPushRequest(BaseModel):
    """增量推送：客户端把本地脏数据批量上推（last-write-wins 合并）"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    events: list[CalEventModel] = Field(default_factory=list, description='事件变更列表')
    modules: list[CalModuleModel] = Field(default_factory=list, description='模块变更列表（仅本人可写，预置只读）')
    tags: list[CalTagModel] = Field(default_factory=list, description='标签变更列表（仅本人可写）')
    event_tags: list[CalEventTagModel] = Field(default_factory=list, description='事件-标签关联列表')
    acks: list[CalReminderFireModel] = Field(default_factory=list, description='提醒确认（ack）上报列表')


class SyncAckRequest(BaseModel):
    """单条确认上报（跨端静音事实源）"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    rule_key: str = Field(description='规则键（tag_id:rule_index）')
    event_id: int = Field(description='事件ID')
    ack_at: datetime | None = Field(default=None, description='确认时间（空=服务端取 now）')
    ack_device: str | None = Field(default=None, description='确认的设备标识')
    scheduled_at: datetime | None = Field(default=None, description='应触发时间（留痕用）')
