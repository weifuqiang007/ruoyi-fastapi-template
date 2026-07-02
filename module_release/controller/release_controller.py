"""
App 版本发布控制器(wgt 资源热更新)

接口:
  - POST /release/check   客户端检查更新(免鉴权)
  - GET  /release/list    管理端版本列表(分页)
  - POST /release         发布新版本(元数据)
  - POST /release/upload  上传 wgt 到 MinIO
  - DELETE /release/{ids} 删除/下线
"""

from typing import Annotated

from fastapi import File, Path, Query, Request, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from common.aspect.db_seesion import DBSessionDependency
from common.aspect.interface_auth import UserInterfaceAuthDependency
from common.aspect.pre_auth import CurrentUserDependency, PreAuthDependency
from common.router import APIRouterPro
from common.vo import DataResponseModel, PageResponseModel, ResponseBaseModel
from module_admin.entity.vo.user_vo import CurrentUserModel
from module_release.entity.vo.release_vo import (
    AppReleaseModel,
    AppReleasePageQueryModel,
    CheckUpdateRequest,
)
from module_release.service.release_service import ReleaseService
from utils.log_util import logger
from utils.response_util import ResponseUtil

# 注意:router 不全局挂 PreAuthDependency —— /check 需免鉴权;管理接口各自挂鉴权依赖
release_controller = APIRouterPro(prefix='/release', order_num=24, tags=['App版本发布'])


@release_controller.post(
    '/check',
    summary='检查更新(客户端调用)',
    description='客户端传平台与当前 versionCode,返回是否有新版及 wgt 下载地址',
    response_model=DataResponseModel,
)
async def check_update(
    request: Request,
    req: CheckUpdateRequest,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    data = await ReleaseService.check_update(query_db, req)
    return ResponseUtil.success(data=data)


@release_controller.get(
    '/list',
    summary='版本发布分页列表',
    response_model=PageResponseModel[AppReleaseModel],
    dependencies=[PreAuthDependency(), UserInterfaceAuthDependency('system:release:list')],
)
async def list_releases(
    request: Request,
    query: Annotated[AppReleasePageQueryModel, Query()],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    result = await ReleaseService.list_releases(query_db, query, is_page=True)
    return ResponseUtil.success(model_content=result)


@release_controller.post(
    '/upload',
    summary='上传 wgt 资源包到 MinIO',
    description='上传 wgt 二进制,返回 objectName/fileSize/md5;随后用 POST /release 落库',
    response_model=DataResponseModel,
    dependencies=[PreAuthDependency(), UserInterfaceAuthDependency('system:release:add')],
)
async def upload_wgt(
    request: Request,
    file: Annotated[UploadFile, File(description='wgt 资源包文件')],
    version_code: Annotated[int, Query(description='该 wgt 对应的 versionCode')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:  # noqa: ARG001
    data = await file.read()
    result = await ReleaseService.upload_wgt(version_code, data)
    logger.info(f"wgt 上传成功: {result['objectName']} ({result['fileSize']} bytes)")
    return ResponseUtil.success(data=result)


@release_controller.post(
    '',
    summary='发布新版本(元数据落库)',
    response_model=ResponseBaseModel,
    dependencies=[PreAuthDependency(), UserInterfaceAuthDependency('system:release:add')],
)
async def add_release(
    request: Request,
    req: AppReleaseModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    release_id = await ReleaseService.add_release(query_db, req, current_user.user.user_name)
    if release_id is None:
        return ResponseUtil.error(msg=f"版本已存在:platform={req.platform}, versionCode={req.version_code}")
    logger.info(f'发布版本成功 id={release_id}')
    return ResponseUtil.success(msg='发布成功')


@release_controller.delete(
    '/{release_ids}',
    summary='删除/下线版本',
    response_model=ResponseBaseModel,
    dependencies=[PreAuthDependency(), UserInterfaceAuthDependency('system:release:remove')],
)
async def delete_releases(
    request: Request,
    release_ids: Annotated[str, Path(description='逗号分隔的发布ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
) -> Response:
    ids = [int(x) for x in release_ids.split(',') if x.strip()]
    await ReleaseService.delete_releases(query_db, ids)
    logger.info(f'删除版本发布 ids={ids}')
    return ResponseUtil.success(msg='删除成功')
