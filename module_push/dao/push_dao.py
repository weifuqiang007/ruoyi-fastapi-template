from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from module_push.entity.do.push_do import PushDevice
from module_push.entity.vo.push_vo import PushDeviceModel


class PushDeviceDao:
    """
    推送设备数据库操作层
    """

    @classmethod
    async def get_active_devices_by_user(cls, db: AsyncSession, user_id: int) -> list[PushDevice]:
        """获取用户所有有效设备"""
        return list(
            (
                await db.execute(
                    select(PushDevice).where(PushDevice.user_id == user_id, PushDevice.status == '0')
                )
            ).scalars().all()
        )

    @classmethod
    async def get_device_by_registration(
        cls, db: AsyncSession, user_id: int, provider: str, registration_id: str
    ) -> PushDevice | None:
        """按用户+通道+设备标识查重"""
        return (
            await db.execute(
                select(PushDevice).where(
                    PushDevice.user_id == user_id,
                    PushDevice.provider == provider,
                    PushDevice.registration_id == registration_id,
                )
            )
        ).scalars().first()

    @classmethod
    async def add_device_dao(cls, db: AsyncSession, device: PushDeviceModel) -> PushDevice:
        db_device = PushDevice(**device.model_dump(exclude_unset=True))
        db.add(db_device)
        await db.flush()
        return db_device

    @classmethod
    async def update_device_dao(cls, db: AsyncSession, device_id: int, device_dict: dict) -> None:
        await db.execute(update(PushDevice).where(PushDevice.device_id == device_id).values(**device_dict))
