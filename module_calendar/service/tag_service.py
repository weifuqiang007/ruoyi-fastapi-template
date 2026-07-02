"""
标签服务（module_calendar）

核心：remind_rule → 提醒展开算法（纯函数）。
- 服务端提供 /tag/{id}/preview 供 H5/调试预览"会生成几条提醒"。
- 正式提醒展开在【客户端】 local_reminder.js 执行（本地优先）；本模块为权威算法参考，
  客户端需保持一致。
"""

from datetime import datetime, time, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from exceptions.exception import ServiceException
from module_calendar.dao.tag_dao import TagDao
from module_calendar.entity.vo.calendar_vo import CalTagModel, TagPreviewItemModel


class TagService:
    # ---------------- 规则展开（纯函数，权威算法）----------------
    @staticmethod
    def compute_rule(base_at: datetime, remind_rule: dict | None) -> list[TagPreviewItemModel]:
        """
        给定基准时间 base_at 与 remind_rule，计算各档提醒时间。
        remind_rule: {"schedule":[{"offset":-7,"unit":"day","at":"10:00","priority":1,"label":".."}],
                      "nag":{"interval_min":30,"max_times":3}}
        """
        if not remind_rule or not remind_rule.get('schedule'):
            return []
        base = base_at or datetime.now()
        out: list[TagPreviewItemModel] = []
        for idx, entry in enumerate(remind_rule['schedule']):
            remind_at = TagService._compute_one(base, entry)
            if remind_at is None:
                continue
            out.append(
                TagPreviewItemModel(
                    remind_at=remind_at,
                    priority=int(entry.get('priority', 1)),
                    label=entry.get('label'),
                    rule_key=None,  # 调用方按 tag_id 拼前缀
                )
            )
        return out

    @staticmethod
    def _compute_one(base: datetime, entry: dict) -> datetime | None:
        at = entry.get('at') or '09:00'
        unit = entry.get('unit') or 'day'
        offset = int(entry.get('offset', 0))
        if at == 'now':
            return datetime.now()  # 立即（如立案缴费）
        # 偏移到目标日
        if unit == 'hour':
            target = base + timedelta(hours=offset)
        elif unit == 'minute':
            target = base + timedelta(minutes=offset)
        else:  # day
            target = base + timedelta(days=offset)
        try:
            hh, mm = (int(x) for x in str(at).split(':')[:2])
        except Exception:
            hh, mm = 9, 0
        return datetime.combine(target.date(), time(hh, mm))

    # ---------------- 预览接口 ----------------
    @classmethod
    async def preview_tag(
        cls, db: AsyncSession, tag_id: int, base_at: datetime, user_id: int
    ) -> list[TagPreviewItemModel]:
        tag = await TagDao.get_by_id(db, tag_id)
        if not tag or (tag.user_id not in (0, user_id)):
            raise ServiceException(message='标签不存在或无权访问')
        items = cls.compute_rule(base_at, tag.remind_rule)
        for i, it in enumerate(items):
            it.rule_key = f'{tag_id}:{i}'
        return items

    @classmethod
    async def preview_for_event(
        cls, db: AsyncSession, event_id: int, base_at: datetime, user_id: int
    ) -> list[TagPreviewItemModel]:
        """多标签汇总预览"""
        tag_ids = await TagDao.get_event_tag_ids(db, event_id)
        out: list[TagPreviewItemModel] = []
        for tid in tag_ids:
            out.extend(await cls.preview_tag(db, tid, base_at, user_id))
        return out
