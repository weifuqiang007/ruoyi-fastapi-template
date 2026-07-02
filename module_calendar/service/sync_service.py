"""
同步服务（module_calendar · 本地优先架构）

服务端只做：增量 pull、增量 push（last-write-wins）、ack 事实源。
- pull: 取 since 之后变更的 events/modules/tags/event_tags/acks。
- push: 客户端脏数据上推；按 update_time LWW 合并；新行（id 为空）由服务端分配 id 并回填。
- ack: 幂等 upsert 到 cal_reminder_fire（跨端静音事实源）。

说明：离线新建的 ID 对齐采用「服务端分配 id + 按数组顺序回传 new_ids」，
客户端据此把本地临时 id 替换为正式 id。完整的 CRDT/双向合并不在 v1 范围。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from module_calendar.dao.fire_dao import FireDao
from module_calendar.dao.module_dao import ModuleDao
from module_calendar.dao.tag_dao import TagDao
from module_calendar.entity.do.calendar_do import CalEvent, CalModule, CalTag, cal_event_tag
from module_calendar.entity.vo.calendar_vo import (
    CalEventModel,
    CalEventTagModel,
    CalModuleModel,
    CalReminderFireModel,
    CalTagModel,
    SyncPushRequest,
)


class SyncService:
    # ---------------- pull ----------------
    @classmethod
    async def pull(cls, db: AsyncSession, user_id: int, since: datetime | None) -> dict[str, Any]:
        from sqlalchemy import or_

        # events
        ev_cond = [CalEvent.user_id == user_id]
        if since:
            ev_cond.append(CalEvent.update_time > since)
        events = (await db.execute(select(CalEvent).where(*ev_cond).order_by(CalEvent.update_time))).scalars().all()
        # modules / tags (本人 + 预置)
        modules = await ModuleDao.list_changed_since(db, user_id, since)
        tags = await TagDao.list_changed_since(db, user_id, since)
        # event-tag 关联（无 update_time，返回该用户全量，体积小）
        event_tags = await TagDao.list_event_tags_by_user(db, user_id)
        # acks
        acks = await FireDao.list_changed_since(db, user_id, since)

        return {
            'server_now': datetime.now(),
            'events': [cls._ev_dict(e) for e in events],
            'modules': [ModuleDao.to_dict(m) for m in modules],
            'tags': [TagDao.to_dict(t) for t in tags],
            'event_tags': [{'event_id': et.event_id, 'tag_id': et.tag_id} for et in event_tags],
            'acks': [FireDao.to_dict(a) for a in acks],
        }

    # ---------------- push ----------------
    @classmethod
    async def push(
        cls, db: AsyncSession, user_id: int, user_name: str, req: SyncPushRequest
    ) -> dict[str, Any]:
        created: list[dict[str, Any]] = []  # {table, index, new_id, update_time}
        conflicts = 0

        # events
        for i, ev in enumerate(req.events):
            if ev.event_id:
                existing = (
                    await db.execute(select(CalEvent).where(CalEvent.event_id == ev.event_id))
                ).scalars().first()
                if not existing or existing.user_id != user_id:
                    conflicts += 1
                    continue
                if ev.update_time and existing.update_time and ev.update_time < existing.update_time:
                    conflicts += 1  # 服务端更新，跳过
                    continue
                cls._apply_event(existing, ev, user_name)
            else:
                obj = CalEvent(user_id=user_id, create_by=user_name, create_time=datetime.now())
                cls._apply_event(obj, ev, user_name)
                db.add(obj)
                await db.flush()
                created.append({'table': 'events', 'index': i, 'new_id': obj.event_id, 'update_time': obj.update_time})

        # modules（仅本人可写；预置只读）
        for i, m in enumerate(req.modules):
            if m.module_id:
                existing = (
                    await db.execute(select(CalModule).where(CalModule.module_id == m.module_id))
                ).scalars().first()
                if not existing or existing.user_id != user_id:
                    conflicts += 1
                    continue
                if m.update_time and existing.update_time and m.update_time < existing.update_time:
                    conflicts += 1
                    continue
                cls._apply_module(existing, m, user_name)
            else:
                obj = CalModule(user_id=user_id, is_preset='0', create_by=user_name, create_time=datetime.now())
                cls._apply_module(obj, m, user_name)
                db.add(obj)
                await db.flush()
                created.append({'table': 'modules', 'index': i, 'new_id': obj.module_id, 'update_time': obj.update_time})

        # tags（仅本人可写）
        for i, t in enumerate(req.tags):
            if t.tag_id:
                existing = (
                    await db.execute(select(CalTag).where(CalTag.tag_id == t.tag_id))
                ).scalars().first()
                if not existing or existing.user_id != user_id:
                    conflicts += 1
                    continue
                if t.update_time and existing.update_time and t.update_time < existing.update_time:
                    conflicts += 1
                    continue
                cls._apply_tag(existing, t, user_name)
            else:
                obj = CalTag(user_id=user_id, create_by=user_name, create_time=datetime.now())
                cls._apply_tag(obj, t, user_name)
                db.add(obj)
                await db.flush()
                created.append({'table': 'tags', 'index': i, 'new_id': obj.tag_id, 'update_time': obj.update_time})

        # event_tags：幂等插入（已存在则跳过）
        for et in req.event_tags:
            if et.event_id and et.tag_id:
                exists = (
                    await db.execute(
                        select(cal_event_tag).where(
                            cal_event_tag.c.event_id == et.event_id, cal_event_tag.c.tag_id == et.tag_id
                        )
                    )
                ).first()
                if not exists:
                    from sqlalchemy import insert

                    await db.execute(insert(cal_event_tag).values(event_id=et.event_id, tag_id=et.tag_id))

        # acks
        for a in req.acks:
            if a.rule_key and a.event_id:
                await FireDao.upsert_ack(
                    db, user_id, a.event_id, a.rule_key, a.ack_at or datetime.now(), a.ack_device, a.scheduled_at
                )

        await db.commit()
        return {
            'accepted': len(req.events) + len(req.modules) + len(req.tags) + len(req.event_tags) + len(req.acks),
            'conflicts': conflicts,
            'created': created,
        }

    # ---------------- ack（单条快速上报）----------------
    @classmethod
    async def ack(
        cls,
        db: AsyncSession,
        user_id: int,
        rule_key: str,
        event_id: int,
        ack_at: datetime | None,
        ack_device: str | None,
        scheduled_at: datetime | None,
    ) -> None:
        await FireDao.upsert_ack(db, user_id, event_id, rule_key, ack_at or datetime.now(), ack_device, scheduled_at)
        await db.commit()

    # ---------------- 内部工具 ----------------
    @staticmethod
    def _ev_dict(e: CalEvent) -> dict[str, Any]:
        return {c.name: getattr(e, c.name) for c in e.__table__.columns}

    @staticmethod
    def _apply_event(obj: CalEvent, ev: CalEventModel, user_name: str) -> None:
        for f in (
            'title', 'contact_name', 'event_type', 'description', 'location', 'start_at', 'end_at',
            'is_repeat', 'repeat_rule', 'repeat_start', 'repeat_end', 'remind_offset_min',
            'module_id', 'priority', 'status', 'deleted_at',
        ):
            v = getattr(ev, f, None)
            if v is not None:
                setattr(obj, f, v)
        obj.update_by = user_name
        obj.update_time = datetime.now()

    @staticmethod
    def _apply_module(obj: CalModule, m: CalModuleModel, user_name: str) -> None:
        for f in ('name', 'icon', 'color', 'sort', 'deleted_at'):
            v = getattr(m, f, None)
            if v is not None:
                setattr(obj, f, v)
        obj.update_by = user_name
        obj.update_time = datetime.now()

    @staticmethod
    def _apply_tag(obj: CalTag, t: CalTagModel, user_name: str) -> None:
        for f in ('module_id', 'name', 'color', 'remind_rule', 'sort', 'deleted_at'):
            v = getattr(t, f, None)
            if v is not None:
                setattr(obj, f, v)
        obj.update_by = user_name
        obj.update_time = datetime.now()
