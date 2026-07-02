"""
推送服务（module_push 对外门面）

module_calendar.fire_reminder 调用 PushService.send(user_id, title, body, payload) 即可；
本服务负责查设备 → 按通道投递 → 汇总结果。无设备/全失败 → 返回 False（调用方已有站内通知兜底）。
"""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from config.database import AsyncSessionLocal
from config.env import PushConfig
from exceptions.exception import ServiceException
from module_push.dao.push_dao import PushDeviceDao
from module_push.entity.vo.push_vo import PushDeviceModel
from module_push.service.push_channel import get_channel
from utils.log_util import logger


class PushService:
    """
    推送服务
    """

    @classmethod
    async def send(
        cls, user_id: int, title: str, body: str, payload: dict[str, Any] | None = None
    ) -> bool:
        """
        向用户的所有有效设备推送。返回是否至少一台成功。
        任何异常都不抛出（best-effort），确保不阻断提醒链路。
        """
        if not PushConfig.push_enabled:
            return False
        try:
            async with AsyncSessionLocal() as db:
                devices = await PushDeviceDao.get_active_devices_by_user(db, user_id)
            if not devices:
                logger.info(f'用户 {user_id} 无推送设备，跳过推送（站内通知已兜底）')
                return False
            sent = 0
            for d in devices:
                channel = get_channel(d.provider)
                if not channel:
                    continue
                try:
                    if await channel.send(d.registration_id, title, body, payload):
                        sent += 1
                except Exception as e:
                    logger.warning(f'设备 {d.device_id}({d.provider}) 推送异常: {e}')
            logger.info(f'用户 {user_id} 推送完成：成功 {sent}/{len(devices)}')
            return sent > 0
        except Exception as e:
            logger.error(f'❌ 推送服务异常 user={user_id}: {e}')
            return False

    @classmethod
    async def register_device_services(
        cls, db: AsyncSession, device: PushDeviceModel, user_id: int, user_name: str
    ) -> PushDeviceModel:
        """
        注册/更新设备（按 user_id+provider+registration_id 去重，存在则更新）。
        App 登录后拿到极光/uni-push 的 registration_id 即调本接口绑定到当前账号。
        """
        if not device.registration_id:
            raise ServiceException(message='registration_id 不能为空')
        device.user_id = user_id
        existing = await PushDeviceDao.get_device_by_registration(
            db, user_id, device.provider or 'jpush', device.registration_id
        )
        try:
            if existing:
                await PushDeviceDao.update_device_dao(
                    db,
                    existing.device_id,
                    {
                        'platform': device.platform,
                        'device_model': device.device_model,
                        'status': '0',
                        'update_by': user_name,
                        'update_time': datetime.now(),
                    },
                )
                existing.platform = device.platform
                existing.device_model = device.device_model
                await db.commit()
                return PushDeviceModel(**_transform(existing))
            device.status = '0'
            db_device = await PushDeviceDao.add_device_dao(db, device)
            await db.commit()
            return PushDeviceModel(**_transform(db_device))
        except Exception as e:
            await db.rollback()
            raise e

    @classmethod
    async def list_my_devices(cls, db: AsyncSession, user_id: int) -> list[PushDeviceModel]:
        devices = await PushDeviceDao.get_active_devices_by_user(db, user_id)
        return [PushDeviceModel(**_transform(d)) for d in devices]

    @classmethod
    async def remove_device_services(cls, db: AsyncSession, device_id: int, user_id: int) -> None:
        from sqlalchemy import update

        from module_push.entity.do.push_do import PushDevice

        await db.execute(
            update(PushDevice)
            .where(PushDevice.device_id == device_id, PushDevice.user_id == user_id)
            .values(status='1', update_time=datetime.now())
        )
        await db.commit()


def _transform(obj: Any) -> dict:
    from utils.common_util import CamelCaseUtil

    return CamelCaseUtil.transform_result(obj)
