from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from module_calendar.entity.do.calendar_do import CalReminder


class ReminderDao:
    """
    日历提醒计划数据库操作层
    """

    @classmethod
    async def get_reminder_by_id(cls, db: AsyncSession, reminder_id: int) -> CalReminder | None:
        """根据提醒ID获取详情"""
        return (await db.execute(select(CalReminder).where(CalReminder.reminder_id == reminder_id))).scalars().first()

    @classmethod
    async def get_reminders_by_event_id(cls, db: AsyncSession, event_id: int) -> list[CalReminder]:
        """获取事件下所有提醒计划"""
        return list(
            (await db.execute(select(CalReminder).where(CalReminder.event_id == event_id))).scalars().all()
        )

    @classmethod
    async def get_pending_reminders_by_user(
        cls, db: AsyncSession, user_id: int, begin: datetime, end: datetime
    ) -> list[CalReminder]:
        """获取用户某时间段内的待触发提醒（今日待提醒）"""
        return list(
            (
                await db.execute(
                    select(CalReminder).where(
                        CalReminder.user_id == user_id,
                        CalReminder.status == 'pending',
                        CalReminder.remind_at.between(begin, end),
                    ).order_by(CalReminder.remind_at)
                )
            ).scalars().all()
        )

    @classmethod
    async def add_reminder_dao(cls, db: AsyncSession, reminder: CalReminder) -> CalReminder:
        """新增提醒计划"""
        db.add(reminder)
        await db.flush()
        return reminder

    @classmethod
    async def update_reminder_status_dao(
        cls,
        db: AsyncSession,
        reminder_id: int,
        status: str,
        job_id: str | None = None,
        fired_at: datetime | None = None,
        remind_at: datetime | None = None,
        fail_reason: str | None = None,
    ) -> None:
        """更新提醒状态"""
        values: dict[str, Any] = {'status': status}
        if job_id is not None:
            values['job_id'] = job_id
        if fired_at is not None:
            values['fired_at'] = fired_at
        if remind_at is not None:
            values['remind_at'] = remind_at
        if fail_reason is not None:
            values['fail_reason'] = fail_reason
        await db.execute(update(CalReminder).where(CalReminder.reminder_id == reminder_id).values(**values))

    @classmethod
    async def delete_reminders_by_event_id(cls, db: AsyncSession, event_id: int) -> None:
        """删除事件下所有提醒计划"""
        from sqlalchemy import delete

        await db.execute(delete(CalReminder).where(CalReminder.event_id == event_id))
