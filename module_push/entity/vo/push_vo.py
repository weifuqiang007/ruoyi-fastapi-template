from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class PushDeviceModel(BaseModel):
    """
    推送设备模型
    """

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True)

    device_id: int | None = Field(default=None, description='设备ID')
    user_id: int | None = Field(default=None, description='用户ID')
    provider: Literal['jpush', 'unipush'] | None = Field(default='jpush', description='推送通道')
    platform: str | None = Field(default=None, description='平台 android/ios/web')
    registration_id: str | None = Field(default=None, description='通道设备标识')
    device_model: str | None = Field(default=None, description='设备型号')
    status: Literal['0', '1'] | None = Field(default='0', description='状态')
    create_time: datetime | None = Field(default=None, description='创建时间')
    update_time: datetime | None = Field(default=None, description='更新时间')


class PushSendResultModel(BaseModel):
    """单次推送结果"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    user_id: int = Field(description='目标用户')
    success: bool = Field(description='是否至少一台设备投递成功')
    sent: int = Field(default=0, description='成功台数')
    failed: int = Field(default=0, description='失败台数')
    detail: list[str] = Field(default_factory=list, description='明细')
