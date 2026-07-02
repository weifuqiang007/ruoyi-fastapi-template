from typing import Annotated

from fastapi import Path, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from common.annotation.log_annotation import Log
from common.aspect.db_seesion import DBSessionDependency
from common.aspect.interface_auth import UserInterfaceAuthDependency
from common.aspect.pre_auth import CurrentUserDependency, PreAuthDependency
from common.enums import BusinessType
from common.router import APIRouterPro
from common.vo import DataResponseModel, ResponseBaseModel
from module_admin.entity.vo.user_vo import CurrentUserModel
from module_push.entity.vo.push_vo import PushDeviceModel
from module_push.service.push_service import PushService
from utils.log_util import logger
from utils.response_util import ResponseUtil

push_controller = APIRouterPro(
    prefix='/push', order_num=21, tags=['消息推送'], dependencies=[PreAuthDependency()]
)


class PushTestModel(BaseModel):
    """推送自测请求"""

    title: str = Field(default='测试提醒', description='标题')
    body: str = Field(default='这是一条测试推送', description='正文')


@push_controller.post(
    '/device',
    summary='注册/更新推送设备（App 登录后绑定）',
    description='App 拿到极光/uni-push 的 registration_id 后调本接口绑定到当前账号，'
    '同一设备重复调用会更新而非新增',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('push:device:add')],
)
@Log(title='推送设备', business_type=BusinessType.INSERT)
async def register_device(
    request: Request,
    device: PushDeviceModel,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await PushService.register_device_services(
        query_db, device, current_user.user.user_id, current_user.user.user_name
    )
    return ResponseUtil.success(data=result, msg='设备绑定成功')


@push_controller.get(
    '/device/list',
    summary='我的推送设备列表',
    response_model=DataResponseModel,
    dependencies=[UserInterfaceAuthDependency('push:device:list')],
)
async def list_my_devices(
    request: Request,
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    result = await PushService.list_my_devices(query_db, current_user.user.user_id)
    return ResponseUtil.success(data=result)


@push_controller.delete(
    '/device/{device_id}',
    summary='解绑推送设备',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('push:device:remove')],
)
async def remove_device(
    request: Request,
    device_id: Annotated[int, Path(description='设备ID')],
    query_db: Annotated[AsyncSession, DBSessionDependency()],
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    await PushService.remove_device_services(query_db, device_id, current_user.user.user_id)
    return ResponseUtil.success(msg='已解绑')


@push_controller.post(
    '/test',
    summary='推送自测（向自己所有设备发一条）',
    description='联调用：验证极光凭证与设备 registration_id 是否正确。返回是否至少一台成功。',
    response_model=ResponseBaseModel,
    dependencies=[UserInterfaceAuthDependency('push:test')],
)
async def test_push(
    request: Request,
    body: PushTestModel,
    current_user: Annotated[CurrentUserModel, CurrentUserDependency()],
) -> Response:
    ok = await PushService.send(
        user_id=current_user.user.user_id, title=body.title, body=body.body, payload={'type': 'test'}
    )
    logger.info(f'推送自测 user={current_user.user.user_id} result={ok}')
    return ResponseUtil.success(msg='推送已发送' if ok else '无可达设备或推送失败（检查凭证/设备绑定）')
