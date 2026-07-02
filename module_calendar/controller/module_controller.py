"""
模块控制器（module_calendar · Phase A）
"""

from datetime import datetime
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
from module_calendar.dao.module_dao import ModuleDao
from module_calendar.dao.tag_dao import TagDao
from module_calendar.entity.do.calendar_do import CalTag
from module_calendar.entity.vo.calendar_vo import CalModuleModel
from utils.common_util import CamelCaseUtil
from utils.log_util import logger
from utils.response_util import ResponseUtil

module_controller = APIRouterPro(
    prefix='/calendar/module', order_num=21, tags=['日历模块'], dependencies=[PreAuthDependency()]
)


@module_controller.post(
    '',
    summary='新增模块',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:module:add')],
)
@Log(title='日历模块', business_type=BusinessType.INSERT)
async def add_module(
    request: Request,
    model: CalModuleModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    obj = await ModuleDao.add(query_db, model, current_user.user.user_id, current_user.user.user_name)
    await query_db.commit()
    logger.info('新增模块成功')
    return ResponseUtil.success(data=CalModuleModel(**CamelCaseUtil.transform_result(obj)), msg='新增成功')


@module_controller.get(
    '/list',
    summary='我的可见模块（本人 + 预置）',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:module:list')],
)
async def list_module(
    request: Request,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    rows = await ModuleDao.list_by_user(query_db, current_user.user.user_id)
    return ResponseUtil.success(data=[CamelCaseUtil.transform_result(r) for r in rows])


@module_controller.put(
    '',
    summary='编辑模块（预置不可改）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:module:edit')],
)
@Log(title='日历模块', business_type=BusinessType.UPDATE)
async def edit_module(
    request: Request,
    model: CalModuleModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    await ModuleDao.update(query_db, model, current_user.user.user_id, current_user.user.user_name)
    await query_db.commit()
    return ResponseUtil.success(msg='更新成功')


@module_controller.delete(
    '/{module_id}',
    summary='删除模块（软删除，预置不可删）',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:module:remove')],
)
@Log(title='日历模块', business_type=BusinessType.DELETE)
async def delete_module(
    request: Request,
    module_id: Annotated[int, Path(description='模块ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    existing = await ModuleDao.get_by_id(query_db, module_id)
    if not existing or existing.deleted_at:
        return ResponseUtil.success(msg='模块不存在')
    if existing.is_preset == '1' or existing.user_id == 0:
        return ResponseUtil.success(msg='预置模块不可删除，可复制后修改')
    await ModuleDao.soft_delete(query_db, module_id, current_user.user.user_id)
    await query_db.commit()
    return ResponseUtil.success(msg='删除成功')


@module_controller.post(
    '/{module_id}/copy',
    summary='复制预置模块（含其标签）为我方',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('calendar:module:add')],
)
async def copy_module(
    request: Request,
    module_id: Annotated[int, Path(description='预置模块ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
    new_name: Annotated[str | None, Query(description='新模块名，空则用原名+（副本）')] = None,
) -> Response:
    src = await ModuleDao.get_by_id(query_db, module_id)
    if not src:
        return ResponseUtil.error(msg='源模块不存在')
    uid = current_user.user.user_id
    uname = current_user.user.user_name
    new_module = await ModuleDao.add(
        query_db,
        CalModuleModel(
            name=new_name or f'{src.name}（副本）',
            icon=src.icon,
            color=src.color,
            sort=src.sort,
        ),
        uid,
        uname,
    )
    # 复制标签
    src_tags = await TagDao.list_by_module(query_db, module_id, uid)
    for t in src_tags:
        nt = CalTag(
            module_id=new_module.module_id,
            user_id=uid,
            name=t.name,
            color=t.color,
            remind_rule=t.remind_rule,
            sort=t.sort,
            create_by=uname,
            create_time=datetime.now(),
            update_by=uname,
            update_time=datetime.now(),
        )
        query_db.add(nt)
    await query_db.commit()
    logger.info(f'复制模块 {module_id} → {new_module.module_id}')
    return ResponseUtil.success(data=CalModuleModel(**CamelCaseUtil.transform_result(new_module)), msg='复制成功')
