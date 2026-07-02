"""
同步控制器（module_calendar · 本地优先架构）

薄同步层：增量 pull / push / ack。客户端拥有数据与本地调度，服务端仅对齐多端 + 记 ack。
"""

from datetime import datetime
from typing import Annotated

from fastapi import Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from common.aspect.db_seesion import DBSessionDependency
from common.aspect.interface_auth import UserInterfaceAuthDependency
from common.aspect.pre_auth import CurrentUserDependency, PreAuthDependency
from common.router import APIRouterPro
from common.vo import DataResponseModel, ResponseBaseModel
from module_admin.entity.vo.user_vo import CurrentUserModel
from module_calendar.entity.vo.calendar_vo import SyncAckRequest, SyncPullRequest, SyncPushRequest
from module_calendar.service.sync_service import SyncService
from utils.log_util import logger
from utils.response_util import ResponseUtil

sync_controller = APIRouterPro(
    prefix='/calendar/sync', order_num=23, tags=['日历同步'], dependencies=[PreAuthDependency()]
)


@sync_controller.post(
    '/pull',
    summary='增量拉取（since 之后变更）',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:sync:pull')],
)
async def sync_pull(
    request: Request,
    req: SyncPullRequest,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    data = await SyncService.pull(query_db, current_user.user.user_id, req.since)
    return ResponseUtil.success(data=data)


@sync_controller.post(
    '/push',
    summary='增量推送（本地脏数据上推，LWW 合并）',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:sync:push')],
)
async def sync_push(
    request: Request,
    req: SyncPushRequest,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await SyncService.push(query_db, current_user.user.user_id, current_user.user.user_name, req)
    logger.info(f"同步推送: accepted={result['accepted']} conflicts={result['conflicts']} created={len(result['created'])}")
    return ResponseUtil.success(data=result)


@sync_controller.post(
    '/ack',
    summary='单条确认上报（跨端静音事实源）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:sync:ack')],
)
async def sync_ack(
    request: Request,
    req: SyncAckRequest,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    await SyncService.ack(
        query_db,
        current_user.user.user_id,
        req.rule_key,
        req.event_id,
        req.ack_at or datetime.now(),
        req.ack_device,
        req.scheduled_at,
    )
    return ResponseUtil.success(msg='已确认')
