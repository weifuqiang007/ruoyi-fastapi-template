from datetime import datetime, time
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from common.vo import PageModel
from module_calendar.entity.do.calendar_do import CalEvent
from module_calendar.entity.vo.calendar_vo import CalEventModel, CalEventPageQueryModel
from utils.page_util import PageUtil
from utils.time_format_util import TimeFormatUtil


class EventDao:
    """
    日历事件数据库操作层
    """

    @classmethod
    async def get_event_by_id(cls, db: AsyncSession, event_id: int) -> CalEvent | None:
        """
        根据事件ID获取事件详情
        """
        return (await db.execute(select(CalEvent).where(CalEvent.event_id == event_id))).scalars().first()

    @classmethod
    async def get_event_list(
        cls, db: AsyncSession, user_id: int, query_object: CalEventPageQueryModel, is_page: bool = True
    ) -> PageModel | list[dict[str, Any]]:
        """
        获取指定用户的日历事件列表（标题模糊 / 类型·状态精确 / 开始时间范围 + 分页）
        """
        conditions = [
            CalEvent.user_id == user_id,
            CalEvent.title.like(f'%{query_object.title}%') if query_object.title else True,
            CalEvent.event_type == query_object.event_type if query_object.event_type else True,
            CalEvent.status == query_object.status if query_object.status else CalEvent.status != 'cancelled',
        ]

        # 时间范围：前端传入字符串，必须先经 TimeFormatUtil.parse_datetime 解析为 datetime，
        # 否则 asyncpg 会将 str 绑定为 VARCHAR，与 TIMESTAMP 列比较时触发类型不匹配错误。
        # begin/end 独立处理，只传一边时仅施加单侧约束。
        if query_object.begin_time:
            conditions.append(CalEvent.start_at >= TimeFormatUtil.parse_datetime(query_object.begin_time))
        if query_object.end_time:
            end_dt = TimeFormatUtil.parse_datetime(query_object.end_time)
            # 仅传日期（解析后为当天 00:00:00）时补到 23:59:59，保证结束日全天事件被覆盖
            if isinstance(end_dt, datetime) and end_dt.time() == time(0, 0, 0):
                end_dt = datetime.combine(end_dt.date(), time(23, 59, 59))
            conditions.append(CalEvent.start_at <= end_dt)

        query = select(CalEvent).where(*conditions).order_by(CalEvent.start_at).distinct()
        return await PageUtil.paginate(db, query, query_object.page_num, query_object.page_size, is_page)

    @classmethod
    async def add_event_dao(cls, db: AsyncSession, event: CalEventModel) -> CalEvent:
        """
        新增事件
        """
        db_event = CalEvent(**event.model_dump(exclude_unset=True))
        db.add(db_event)
        await db.flush()
        return db_event

    @classmethod
    async def update_event_dao(cls, db: AsyncSession, event_dict: dict) -> None:
        """
        更新事件（按 event_id）
        """
        await db.execute(update_event_stmt(event_dict))

    @classmethod
    async def delete_event_dao(cls, db: AsyncSession, event_id: int) -> None:
        """
        删除事件
        """
        await db.execute(delete(CalEvent).where(CalEvent.event_id == event_id))


def update_event_stmt(event_dict: dict):
    """构造 UPDATE 语句（避免顶层 import 循环）"""
    from sqlalchemy import update

    return update(CalEvent).where(CalEvent.event_id == event_dict['event_id']).values(event_dict)
