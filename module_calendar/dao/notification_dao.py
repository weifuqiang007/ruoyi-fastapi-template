from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from common.vo import PageModel
from module_calendar.entity.do.calendar_do import CalNotification
from module_calendar.entity.vo.calendar_vo import CalNotificationModel
from utils.page_util import PageUtil


class NotificationDao:
    """
    日历站内通知数据库操作层
    """

    @classmethod
    async def add_notification_dao(cls, db: AsyncSession, notification: CalNotification) -> CalNotification:
        """新增通知"""
        db.add(notification)
        await db.flush()
        return notification

    @classmethod
    async def get_unread_count(cls, db: AsyncSession, user_id: int) -> int:
        """获取未读数"""
        from sqlalchemy import func

        result = await db.execute(
            select(func.count(CalNotification.notification_id)).where(
                CalNotification.user_id == user_id,
                CalNotification.is_read == '0',
            )
        )
        return int(result.scalar() or 0)

    @classmethod
    async def get_notification_list(
        cls, db: AsyncSession, user_id: int, page_num: int = 1, page_size: int = 20, is_page: bool = True
    ) -> PageModel | list[dict[str, Any]]:
        """获取用户通知列表（分页）"""
        query = (
            select(CalNotification)
            .where(CalNotification.user_id == user_id)
            .order_by(CalNotification.notification_id.desc())
            .distinct()
        )
        return await PageUtil.paginate(db, query, page_num, page_size, is_page)

    @classmethod
    async def mark_read_dao(cls, db: AsyncSession, notification_id: int, user_id: int) -> None:
        """标记单条已读（带 user_id 防越权）"""
        await db.execute(
            update(CalNotification)
            .where(
                CalNotification.notification_id == notification_id,
                CalNotification.user_id == user_id,
            )
            .values(is_read='1', read_at=datetime.now())
        )

    @classmethod
    async def mark_all_read_dao(cls, db: AsyncSession, user_id: int) -> None:
        """全部已读"""
        await db.execute(
            update(CalNotification)
            .where(CalNotification.user_id == user_id, CalNotification.is_read == '0')
            .values(is_read='1', read_at=datetime.now())
        )
