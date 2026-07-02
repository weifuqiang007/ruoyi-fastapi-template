from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class AppReleaseModel(BaseModel):
    """App 版本发布模型(CRUD + 同步条目)"""

    model_config = ConfigDict(alias_generator=to_camel, from_attributes=True, populate_by_name=True)

    release_id: int | None = Field(default=None, description='发布ID')
    platform: Literal['android', 'ios', 'all'] | None = Field(default=None, description='平台')
    version_name: str | None = Field(default=None, description='显示版本号')
    version_code: int | None = Field(default=None, description='版本号(整数)')
    package_type: Literal['wgt', 'apk', 'ipa'] | None = Field(default='wgt', description='包类型')
    object_name: str | None = Field(default=None, description='MinIO对象名')
    file_size: int | None = Field(default=None, description='包大小(字节)')
    md5: str | None = Field(default=None, description='MD5')
    update_log: str | None = Field(default=None, description='更新日志')
    force_update: Literal['0', '1'] | None = Field(default='0', description='是否强制')
    min_compatible_code: int | None = Field(default=0, description='最低兼容版本号')
    gray_enabled: Literal['0', '1'] | None = Field(default='0', description='灰度开关')
    gray_percent: int | None = Field(default=100, description='灰度比例')
    status: Literal['draft', 'published', 'offline'] | None = Field(default='draft', description='状态')
    create_by: str | None = Field(default=None, description='创建者')
    create_time: datetime | None = Field(default=None, description='创建时间')
    update_by: str | None = Field(default=None, description='更新者')
    update_time: datetime | None = Field(default=None, description='更新时间')


class AppReleasePageQueryModel(BaseModel):
    """版本发布分页查询模型"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    platform: str | None = Field(default=None, description='平台')
    status: str | None = Field(default=None, description='状态')
    version_name: str | None = Field(default=None, description='显示版本号(模糊)')
    page_num: int = Field(default=1, description='当前页码')
    page_size: int = Field(default=20, description='每页记录数')


class DeleteAppReleaseModel(BaseModel):
    """删除版本发布模型"""

    model_config = ConfigDict(alias_generator=to_camel)

    release_ids: str = Field(description='需要删除的发布ID(逗号分隔)')


class CheckUpdateRequest(BaseModel):
    """客户端检查更新请求"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    platform: str = Field(description='客户端平台 android/ios')
    version_code: int = Field(description='客户端当前版本号(整数)')
    version_name: str | None = Field(default=None, description='客户端当前显示版本号')
    device_id: str | None = Field(default=None, description='设备标识(灰度命中用)')


class UploadWgtResponseModel(BaseModel):
    """wgt 上传响应"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    object_name: str | None = Field(default=None, description='MinIO对象名')
    file_size: int | None = Field(default=None, description='包大小(字节)')
    md5: str | None = Field(default=None, description='MD5')
