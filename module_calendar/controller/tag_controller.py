"""
标签控制器（module_calendar · Phase A）
含 /tag/{id}/preview：给定基准时间预览标签会生成的提醒（建事件前确认）。
"""

from typing import Annotated

from fastapi import Path, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from common.annotation.log_annotation import Log
from common.aspect.db_seesion import DBSessionDependency
from common.aspect.interface_auth import UserInterfaceAuthDependency
from common.aspect.pre_auth import CurrentUserDependency, PreAuthDependency
from common.enums import BusinessType
from common.router import APIRouterPro
from common.vo import DataResponseModel, ResponseBaseModel
from module_admin.entity.vo.user_vo import CurrentUserModel
from module_calendar.dao.tag_dao import TagDao
from module_calendar.entity.vo.calendar_vo import CalTagModel, TagPreviewRequestModel
from module_calendar.service.tag_service import TagService
from utils.common_util import CamelCaseUtil
from utils.log_util import logger
from utils.response_util import ResponseUtil

tag_controller = APIRouterPro(
    prefix='/calendar/tag', order_num=22, tags=['日历标签'], dependencies=[PreAuthDependency()]
)


@tag_controller.post(
    '',
    summary='新增标签（含 remind_rule）',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:tag:add')],
)
@Log(title='日历标签', business_type=BusinessType.INSERT)
async def add_tag(
    request: Request,
    model: CalTagModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    obj = await TagDao.add(query_db, model, current_user.user.user_id, current_user.user.user_name)
    await query_db.commit()
    return ResponseUtil.success(data=CalTagModel(**CamelCaseUtil.transform_result(obj)), msg='新增成功')


@tag_controller.get(
    '/list',
    summary='标签列表（按模块或全部；本人 + 预置）',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:tag:list')],
)
async def list_tag(
    request: Request,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
    module_id: Annotated[int | None, Query(description='按模块过滤')] = None,
) -> Response:
    if module_id:
        rows = await TagDao.list_by_module(query_db, module_id, current_user.user.user_id)
    else:
        rows = await TagDao.list_by_user(query_db, current_user.user.user_id)
    return ResponseUtil.success(data=[CamelCaseUtil.transform_result(r) for r in rows])


@tag_controller.put(
    '',
    summary='编辑标签（预置不可改）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:tag:edit')],
)
@Log(title='日历标签', business_type=BusinessType.UPDATE)
async def edit_tag(
    request: Request,
    model: CalTagModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    existing = await TagDao.get_by_id(query_db, model.tag_id) if model.tag_id else None
    if existing and existing.user_id == 0:
        return ResponseUtil.success(msg='预置标签不可修改，可复制模块后改')
    await TagDao.update(query_db, model, current_user.user.user_id, current_user.user.user_name)
    await query_db.commit()
    return ResponseUtil.success(msg='更新成功')


@tag_controller.delete(
    '/{tag_id}',
    summary='删除标签（软删除，预置不可删）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:tag:remove')],
)
@Log(title='日历标签', business_type=BusinessType.DELETE)
async def delete_tag(
    request: Request,
    tag_id: Annotated[int, Path(description='标签ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    existing = await TagDao.get_by_id(query_db, tag_id)
    if not existing or existing.deleted_at:
        return ResponseUtil.success(msg='标签不存在')
    if existing.user_id == 0:
        return ResponseUtil.success(msg='预置标签不可删除')
    await TagDao.soft_delete(query_db, tag_id, current_user.user.user_id)
    await query_db.commit()
    return ResponseUtil.success(msg='删除成功')


@tag_controller.post(
    '/{tag_id}/preview',
    summary='预览标签规则会生成的提醒（建事件前确认）',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:tag:list')],
)
async def preview_tag(
    request: Request,
    tag_id: Annotated[int, Path(description='标签ID')],
    req: TagPreviewRequestModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    items = await TagService.preview_tag(query_db, tag_id, req.base_at, current_user.user.user_id)
    return ResponseUtil.success(data=[item.model_dump(by_alias=True) for item in items])
