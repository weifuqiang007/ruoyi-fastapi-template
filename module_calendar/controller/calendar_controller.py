from typing import Annotated

from fastapi import Path, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from common.annotation.log_annotation import Log
from common.aspect.db_seesion import DBSessionDependency
from common.aspect.interface_auth import UserInterfaceAuthDependency
from common.aspect.pre_auth import CurrentUserDependency, PreAuthDependency
from common.enums import BusinessType, RedisInitKeyConfig  # noqa: F401  (RedisInitKeyConfig 预留通知未读缓存)
from common.router import APIRouterPro
from common.vo import DataResponseModel, PageResponseModel, ResponseBaseModel
from module_admin.entity.vo.user_vo import CurrentUserModel
from module_calendar.entity.vo.calendar_vo import (
    CalEventModel,
    CalEventPageQueryModel,
    CalEventParseRequestModel,
    DeleteCalEventModel,
)
from module_calendar.service.event_service import EventService
from utils.log_util import logger
from utils.response_util import ResponseUtil

calendar_controller = APIRouterPro(
    prefix='/calendar', order_num=20, tags=['日历提醒'], dependencies=[PreAuthDependency()]
)


# ==================== 事件解析（语音/文本 → 草稿）====================
@calendar_controller.post(
    '/event/parse',
    summary='语音/文本解析为事件草稿',
    description='前端 ASR 后的文本（或直接输入）→ 结构化事件草稿，便于用户确认时间后落库',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:event:parse')],
)
async def parse_event(
    request: Request,
    req: CalEventParseRequestModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
    model_id: Annotated[int | None, Query(description='可选：AI 模型ID，传入则用大模型增强解析')] = None,
) -> Response:
    draft = await EventService.parse_event_services(query_db, req, current_user.user.user_id, model_id)
    logger.info('事件解析成功')
    return ResponseUtil.success(data=draft)


# ==================== 事件 CRUD ====================
@calendar_controller.post(
    '/event',
    summary='新增日历事件（含任务字段+提醒注册）',
    description='任务名称/联系人/事件/详细描述/提醒时间/是否重复(开始·结束·频率)',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:event:add')],
)
@Log(title='日历事件', business_type=BusinessType.INSERT)
async def add_event(
    request: Request,
    event: CalEventModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await EventService.add_event_services(query_db, event, current_user.user.user_id, current_user.user.user_name)
    logger.info('新增事件成功')
    return ResponseUtil.success(data=result, msg='新增成功')


@calendar_controller.get(
    '/event/list',
    summary='我的日历事件列表',
    description='按日期范围/类型/状态查询当前用户的事件（默认排除已取消）',
    response_model=PageResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:event:list')],
)
async def get_event_list(
    request: Request,
    query_object: Annotated[CalEventPageQueryModel, Query()],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await EventService.get_event_list_services(query_db, current_user.user.user_id, query_object, is_page=True)
    logger.info('获取事件列表成功')
    return ResponseUtil.success(model_content=result)


@calendar_controller.get(
    '/event/{event_id}',
    summary='事件详情',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:event:query')],
)
async def get_event_detail(
    request: Request,
    event_id: Annotated[int, Path(description='事件ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await EventService.get_event_detail_services(query_db, event_id, current_user.user.user_id)
    return ResponseUtil.success(data=result)


@calendar_controller.put(
    '/event',
    summary='编辑事件（改期自动 reschedule 提醒）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:event:edit')],
)
@Log(title='日历事件', business_type=BusinessType.UPDATE)
async def edit_event(
    request: Request,
    event: CalEventModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await EventService.edit_event_services(query_db, event, current_user.user.user_id, current_user.user.user_name)
    logger.info(result.message)
    return ResponseUtil.success(msg=result.message)


@calendar_controller.delete(
    '/event/{event_ids}',
    summary='删除事件（取消对应提醒）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:event:remove')],
)
@Log(title='日历事件', business_type=BusinessType.DELETE)
async def delete_event(
    request: Request,
    event_ids: Annotated[str, Path(description='事件ID（逗号分隔）')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await EventService.delete_event_services(
        query_db, DeleteCalEventModel(eventIds=event_ids), current_user.user.user_id
    )
    logger.info(result.message)
    return ResponseUtil.success(msg=result.message)


@calendar_controller.put(
    '/event/{event_id}/done',
    summary='标记事件完成（取消后续提醒）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:event:edit')],
)
async def mark_event_done(
    request: Request,
    event_id: Annotated[int, Path(description='事件ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await EventService.mark_done_services(query_db, event_id, current_user.user.user_id)
    return ResponseUtil.success(msg=result.message)


# 说明：本地优先架构下，"今日提醒/站内通知"由客户端本地管理（local_reminder.js），
# 服务端不再提供 /reminder/today 与 /notification/* 接口。
# 跨端"确认/静音"走 /calendar/sync/ack（见 sync_controller）。

