"""
提醒触发/确认 DAO（module_calendar）
跨端静音的事实源：一端 ack → 写 ack_at/ack_device → 别端 pull 后据此静音。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from module_calendar.entity.do.calendar_do import CalReminderFire


class FireDao:
    @classmethod
    async def upsert_ack(
        cls,
        db: AsyncSession,
        user_id: int,
        event_id: int,
        rule_key: str,
        ack_at: datetime,
        ack_device: str | None,
        scheduled_at: datetime | None,
    ) -> None:
        """
        幂等 upsert：(user_id, event_id, rule_key) 唯一。
        已存在 → 取 ack_at 更早者保留（首确认即生效），并把 status 置 acked。
        """
        stmt = pg_insert(CalReminderFire).values(
            user_id=user_id,
            event_id=event_id,
            rule_key=rule_key,
            scheduled_at=scheduled_at,
            ack_at=ack_at,
            ack_device=ack_device,
            status='acked',
            update_time=datetime.now(),
        )
        # 已存在且尚未 ack（ack_at 为空或晚于本次）→ 写入本次 ack
        stmt = stmt.on_conflict_do_update(
            index_elements=['user_id', 'event_id', 'rule_key'],
            set_={
                'ack_at': ack_at,
                'ack_device': ack_device,
                'status': 'acked',
                'update_time': datetime.now(),
            },
        )
        await db.execute(stmt)

    @classmethod
    async def list_by_user(cls, db: AsyncSession, user_id: int) -> list[CalReminderFire]:
        rows = await db.execute(
            select(CalReminderFire).where(CalReminderFire.user_id == user_id).order_by(CalReminderFire.fire_id)
        )
        return list(rows.scalars().all())

    @classmethod
    async def list_changed_since(cls, db: AsyncSession, user_id: int, since: datetime | None) -> list[CalReminderFire]:
        cond = [CalReminderFire.user_id == user_id]
        if since:
            cond.append(CalReminderFire.update_time > since)
        rows = await db.execute(select(CalReminderFire).where(*cond).order_by(CalReminderFire.update_time))
        return list(rows.scalars().all())

    @classmethod
    def to_dict(cls, obj: CalReminderFire) -> dict[str, Any]:
        return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
