"""
事件编排服务（module_calendar · 本地优先架构 V2.0）

变化（相对 V1）：服务端不再调度提醒、不再写 cal_reminder/cal_notification。
- 事件 CRUD + 事件-标签关联是服务端职责（同步源）。
- 提醒的展开与触发全在客户端（local_reminder.js 按 remind_rule 派生）。
故本服务只做：校验 → 落 cal_event → 维护 cal_event_tag。
"""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from common.vo import CrudResponseModel, PageModel
from exceptions.exception import ServiceException
from module_calendar.dao.event_dao import EventDao
from module_calendar.dao.tag_dao import TagDao
from module_calendar.entity.vo.calendar_vo import (
    CalEventDraftModel,
    CalEventModel,
    CalEventPageQueryModel,
    CalEventParseRequestModel,
    DeleteCalEventModel,
)
from module_calendar.service.event_parser import EventParserService
from utils.common_util import CamelCaseUtil


class EventService:
    """
    日历事件服务（同步源 CRUD）
    """

    # ---------------- 解析 ----------------
    @classmethod
    async def parse_event_services(
        cls, query_db: AsyncSession, req: CalEventParseRequestModel, user_id: int, model_id: int | None = None
    ) -> CalEventDraftModel:
        """语音/文本 → 事件草稿（解析在服务端做，便于复用 AI；事件落库仍由客户端发起）"""
        return await EventParserService.parse_to_event(query_db, req.text, user_id, model_id)

    # ---------------- 新增 ----------------
    @classmethod
    async def add_event_services(
        cls, query_db: AsyncSession, event: CalEventModel, user_id: int, user_name: str
    ) -> CalEventModel:
        """创建事件 + 关联标签（提醒由客户端按标签规则本地展开，服务端不调度）"""
        cls._validate(event)
        event.user_id = user_id
        event.create_by = user_name
        event.create_time = datetime.now()
        event.update_by = user_name
        event.update_time = datetime.now()
        if not event.status:
            event.status = 'active'

        tag_ids = event.tag_ids or []
        try:
            db_event = await EventDao.add_event_dao(query_db, event)
            if tag_ids:
                await TagDao.set_event_tags(query_db, db_event.event_id, tag_ids)
            await query_db.commit()
        except Exception as e:
            await query_db.rollback()
            raise e

        result = CalEventModel(**CamelCaseUtil.transform_result(db_event))
        result.event_id = db_event.event_id
        result.tag_ids = tag_ids
        return result

    # ---------------- 编辑 ----------------
    @classmethod
    async def edit_event_services(
        cls, query_db: AsyncSession, event: CalEventModel, user_id: int, user_name: str
    ) -> CrudResponseModel:
        cls._validate(event)
        existing = await EventDao.get_event_by_id(query_db, event.event_id)  # type: ignore[arg-type]
        if not existing:
            raise ServiceException(message='事件不存在')
        if existing.user_id != user_id:
            raise ServiceException(message='无权修改他人的事件')

        event.update_by = user_name
        event.update_time = datetime.now()
        edit_dict = event.model_dump(exclude_unset=True)
        tag_ids = edit_dict.pop('tag_ids', None)
        try:
            await EventDao.update_event_dao(query_db, edit_dict)
            if tag_ids is not None:
                await TagDao.set_event_tags(query_db, event.event_id, tag_ids)  # type: ignore[arg-type]
            await query_db.commit()
        except Exception as e:
            await query_db.rollback()
            raise e
        return CrudResponseModel(is_success=True, message='更新成功')

    # ---------------- 删除（软删，同步用）----------------
    @classmethod
    async def delete_event_services(
        cls, query_db: AsyncSession, delete_model: DeleteCalEventModel, user_id: int
    ) -> CrudResponseModel:
        ids = [int(i) for i in delete_model.event_ids.split(',') if i.strip()]
        if not ids:
            raise ServiceException(message='传入事件ID为空')
        try:
            for eid in ids:
                existing = await EventDao.get_event_by_id(query_db, eid)
                if not existing:
                    continue
                if existing.user_id != user_id:
                    raise ServiceException(message=f'无权删除事件 {eid}')
                # 软删（同步可传导给其他端）
                await EventDao.update_event_dao(
                    query_db, {'event_id': eid, 'deleted_at': datetime.now(), 'update_time': datetime.now()}
                )
            await query_db.commit()
        except Exception as e:
            await query_db.rollback()
            raise e
        return CrudResponseModel(is_success=True, message='删除成功')

    # ---------------- 查询 ----------------
    @classmethod
    async def get_event_list_services(
        cls, query_db: AsyncSession, user_id: int, query_object: CalEventPageQueryModel, is_page: bool = True
    ) -> PageModel | list[dict[str, Any]]:
        return await EventDao.get_event_list(query_db, user_id, query_object, is_page)

    @classmethod
    async def get_event_detail_services(cls, query_db: AsyncSession, event_id: int, user_id: int) -> CalEventModel:
        existing = await EventDao.get_event_by_id(query_db, event_id)
        if not existing:
            raise ServiceException(message='事件不存在')
        if existing.user_id != user_id:
            raise ServiceException(message='无权查看')
        result = CalEventModel(**CamelCaseUtil.transform_result(existing))
        result.tag_ids = await TagDao.get_event_tag_ids(query_db, event_id)
        return result

    @classmethod
    async def mark_done_services(cls, query_db: AsyncSession, event_id: int, user_id: int) -> CrudResponseModel:
        existing = await EventDao.get_event_by_id(query_db, event_id)
        if not existing or existing.user_id != user_id:
            raise ServiceException(message='事件不存在或无权操作')
        await EventDao.update_event_dao(
            query_db, {'event_id': event_id, 'status': 'done', 'update_time': datetime.now()}
        )
        await query_db.commit()
        return CrudResponseModel(is_success=True, message='已标记完成')

    # ---------------- 内部工具 ----------------
    @staticmethod
    def _validate(event: CalEventModel) -> None:
        if not event.title:
            raise ServiceException(message='任务名称不能为空')
        if not event.start_at:
            raise ServiceException(message='提醒时间不能为空')
