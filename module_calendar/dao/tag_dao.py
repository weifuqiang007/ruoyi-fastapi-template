"""
标签 DAO（module_calendar）
含事件-标签关联（cal_event_tag）的维护与查询。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from module_calendar.entity.do.calendar_do import CalEvent, CalTag, cal_event_tag
from module_calendar.entity.vo.calendar_vo import CalEventTagModel, CalTagModel


class TagDao:
    @classmethod
    def _visible(cls):
        from sqlalchemy import or_

        return or_(CalTag.user_id == 0)  # 占位；实际查询传入 user_id

    @classmethod
    async def get_by_id(cls, db: AsyncSession, tag_id: int) -> CalTag | None:
        return (await db.execute(select(CalTag).where(CalTag.tag_id == tag_id))).scalars().first()

    @classmethod
    async def list_by_module(cls, db: AsyncSession, module_id: int, user_id: int) -> list[CalTag]:
        from sqlalchemy import or_

        rows = await db.execute(
            select(CalTag)
            .where(CalTag.module_id == module_id, or_(CalTag.user_id == user_id, CalTag.user_id == 0), CalTag.deleted_at.is_(None))
            .order_by(CalTag.sort, CalTag.tag_id)
        )
        return list(rows.scalars().all())

    @classmethod
    async def list_by_user(cls, db: AsyncSession, user_id: int) -> list[CalTag]:
        """本人可见标签（本人 + 预置），含所属模块为本人模块或预置模块。"""
        from sqlalchemy import or_

        rows = await db.execute(
            select(CalTag)
            .where(or_(CalTag.user_id == user_id, CalTag.user_id == 0), CalTag.deleted_at.is_(None))
            .order_by(CalTag.module_id, CalTag.sort, CalTag.tag_id)
        )
        return list(rows.scalars().all())

    @classmethod
    async def add(cls, db: AsyncSession, model: CalTagModel, user_id: int, user_name: str) -> CalTag:
        obj = CalTag(
            module_id=model.module_id,
            user_id=user_id,
            name=model.name,
            color=model.color or '#1A3A5C',
            remind_rule=model.remind_rule,
            sort=model.sort or 0,
            create_by=user_name,
            create_time=datetime.now(),
            update_by=user_name,
            update_time=datetime.now(),
        )
        db.add(obj)
        await db.flush()
        return obj

    @classmethod
    async def update(cls, db: AsyncSession, model: CalTagModel, user_id: int, user_name: str) -> None:
        from sqlalchemy import or_

        vals = {
            k: v
            for k, v in model.model_dump(exclude_unset=True).items()
            if k not in {'tag_id', 'user_id'} and v is not None
        }
        vals['update_by'] = user_name
        vals['update_time'] = datetime.now()
        await db.execute(
            update(CalTag)
            .where(CalTag.tag_id == model.tag_id, or_(CalTag.user_id == user_id, CalTag.user_id == 0))
            .values(**vals)
        )

    @classmethod
    async def soft_delete(cls, db: AsyncSession, tag_id: int, user_id: int) -> None:
        await db.execute(
            update(CalTag)
            .where(CalTag.tag_id == tag_id, CalTag.user_id == user_id, CalTag.user_id != 0)
            .values(deleted_at=datetime.now(), update_time=datetime.now())
        )

    # -------- 事件-标签 关联 --------

    @classmethod
    async def get_event_tag_ids(cls, db: AsyncSession, event_id: int) -> list[int]:
        rows = await db.execute(select(cal_event_tag.c.tag_id).where(cal_event_tag.c.event_id == event_id))
        return [r[0] for r in rows.all()]

    @classmethod
    async def set_event_tags(cls, db: AsyncSession, event_id: int, tag_ids: list[int]) -> None:
        """替换式重置事件-标签关联"""
        await db.execute(delete(cal_event_tag).where(cal_event_tag.c.event_id == event_id))
        if tag_ids:
            for tid in tag_ids:
                await db.execute(insert(cal_event_tag).values(event_id=event_id, tag_id=tid))

    @classmethod
    async def list_event_tags_by_user(cls, db: AsyncSession, user_id: int) -> list[CalEventTagModel]:
        """该用户所有事件的 event-tag 关联（同步用）"""
        rows = await db.execute(
            select(cal_event_tag.c.event_id, cal_event_tag.c.tag_id)
            .join(CalEvent, CalEvent.event_id == cal_event_tag.c.event_id)
            .where(CalEvent.user_id == user_id)
        )
        return [CalEventTagModel(event_id=r[0], tag_id=r[1]) for r in rows.all()]

    @classmethod
    async def list_changed_since(cls, db: AsyncSession, user_id: int, since: datetime | None) -> list[CalTag]:
        from sqlalchemy import or_

        cond = [or_(CalTag.user_id == user_id, CalTag.user_id == 0)]
        if since:
            cond.append(CalTag.update_time > since)
        rows = await db.execute(select(CalTag).where(*cond).order_by(CalTag.update_time))
        return list(rows.scalars().all())

    @classmethod
    def to_dict(cls, obj: CalTag) -> dict[str, Any]:
        return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
