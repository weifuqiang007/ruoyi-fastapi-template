"""
通知下发服务（module_calendar）

第一期：写站内通知表 cal_notification（按用户投递，替代无 user_id 的 sys_notice，见落地确认书 §三修正3）。
推送通道由 module_push 负责，本服务只负责"落库一条按用户的通知"。
"""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from module_calendar.dao.notification_dao import NotificationDao
from module_calendar.entity.do.calendar_do import CalEvent, CalNotification, CalReminder
from module_calendar.entity.vo.calendar_vo import CalNotificationModel
from utils.common_util import CamelCaseUtil
from utils.log_util import logger


class NotificationService:
    """
    日历站内通知服务
    """

    @classmethod
    async def write_in_app(cls, db: AsyncSession, reminder: CalReminder, event: CalEvent) -> CalNotification:
        """
        落库一条站内通知（必达）。在调用方事务内执行。
        """
        content = cls._build_content(event)
        notif = CalNotification(
            user_id=reminder.user_id,
            event_id=event.event_id,
            reminder_id=reminder.reminder_id,
            title=event.title,
            content=content,
            is_read='0',
            channel='in_app',
        )
        return await NotificationDao.add_notification_dao(db, notif)

    @classmethod
    def _build_content(cls, event: CalEvent) -> str:
        """组装通知正文"""
        parts = []
        if event.contact_name:
            parts.append(f'联系人：{event.contact_name}')
        if event.location:
            parts.append(f'地点：{event.location}')
        if event.description:
            parts.append(event.description)
        return '\n'.join(parts) if parts else f'提醒事项：{event.title}'

    @classmethod
    async def get_unread_count(cls, db: AsyncSession, user_id: int) -> int:
        return await NotificationDao.get_unread_count(db, user_id)

    @classmethod
    async def get_my_notifications(
        cls, db: AsyncSession, user_id: int, page_num: int = 1, page_size: int = 20
    ) -> list[CalNotificationModel]:
        rows = await NotificationDao.get_notification_list(db, user_id, page_num, page_size)
        # PageUtil.paginate 返回 PageModel(rows=...) 或 list[dict]
        if hasattr(rows, 'rows'):
            return [CalNotificationModel(**CamelCaseUtil.transform_result(r)) for r in rows.rows]
        return [CalNotificationModel(**CamelCaseUtil.transform_result(r)) for r in (rows or [])]

    @classmethod
    async def mark_read(cls, db: AsyncSession, notification_id: int, user_id: int) -> None:
        await NotificationDao.mark_read_dao(db, notification_id, user_id)

    @classmethod
    async def mark_all_read(cls, db: AsyncSession, user_id: int) -> None:
        await NotificationDao.mark_all_read_dao(db, user_id)
        logger.info(f'用户 {user_id} 全部通知已读')
