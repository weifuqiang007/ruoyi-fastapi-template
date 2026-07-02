"""
模块 DAO（module_calendar）
user_id=0 为系统预置（全员可见）；查询时取「本人 + 预置」。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from module_calendar.entity.do.calendar_do import CalModule
from module_calendar.entity.vo.calendar_vo import CalModuleModel


class ModuleDao:
    @classmethod
    def _visible(cls, user_id: int):
        """本人 + 系统预置（user_id=0）"""
        from sqlalchemy import or_

        return or_(CalModule.user_id == user_id, CalModule.user_id == 0)

    @classmethod
    async def get_by_id(cls, db: AsyncSession, module_id: int) -> CalModule | None:
        return (await db.execute(select(CalModule).where(CalModule.module_id == module_id))).scalars().first()

    @classmethod
    async def list_by_user(cls, db: AsyncSession, user_id: int) -> list[CalModule]:
        """
        列出本人可见模块（本人 + 预置），排除已软删。
        """
        rows = await db.execute(
            select(CalModule)
            .where(cls._visible(user_id), CalModule.deleted_at.is_(None))
            .order_by(CalModule.sort, CalModule.module_id)
        )
        return list(rows.scalars().all())

    @classmethod
    async def add(cls, db: AsyncSession, model: CalModuleModel, user_id: int, user_name: str) -> CalModule:
        obj = CalModule(
            user_id=user_id,
            name=model.name,
            icon=model.icon,
            color=model.color or '#2E75B6',
            sort=model.sort or 0,
            is_preset='0',
            create_by=user_name,
            create_time=datetime.now(),
            update_by=user_name,
            update_time=datetime.now(),
        )
        db.add(obj)
        await db.flush()
        return obj

    @classmethod
    async def update(cls, db: AsyncSession, model: CalModuleModel, user_id: int, user_name: str) -> None:
        await db.execute(
            update(CalModule)
            .where(CalModule.module_id == model.module_id, cls._visible(user_id))
            .values(
                **{
                    k: v
                    for k, v in model.model_dump(exclude_unset=True).items()
                    if k not in {'module_id', 'user_id', 'is_preset'} and v is not None
                },
                update_by=user_name,
                update_time=datetime.now(),
            )
        )

    @classmethod
    async def soft_delete(cls, db: AsyncSession, module_id: int, user_id: int) -> None:
        """预置（is_preset=1 或 user_id=0）不允许删，由 service 拦截"""
        await db.execute(
            update(CalModule)
            .where(CalModule.module_id == module_id, CalModule.user_id == user_id, CalModule.is_preset == '0')
            .values(deleted_at=datetime.now(), update_time=datetime.now())
        )

    @classmethod
    async def list_changed_since(cls, db: AsyncSession, user_id: int, since: datetime | None) -> list[CalModule]:
        """同步拉取：本人 + 预置，且 update_time > since"""
        from sqlalchemy import or_

        cond = [or_(CalModule.user_id == user_id, CalModule.user_id == 0)]
        if since:
            cond.append(CalModule.update_time > since)
        rows = await db.execute(select(CalModule).where(*cond).order_by(CalModule.update_time))
        return list(rows.scalars().all())

    @classmethod
    def to_dict(cls, obj: CalModule) -> dict[str, Any]:
        d = {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
        return d
