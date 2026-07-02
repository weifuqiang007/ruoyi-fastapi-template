"""
module_release 实体:App 版本发布(wgt 资源热更新)

服务端存「版本发布事实源」:版本号、wgt 包 MinIO 对象名、更新日志、强制/灰度策略。
客户端调用 /release/check 比对版本,命中后下载 wgt 用 plus.runtime 热安装。
表由 Base.metadata.create_all 自动创建(主库),sql/app_release.sql 为 PG 幂等 DDL 备份。
"""

from datetime import datetime

from sqlalchemy import CHAR, BigInteger, Column, DateTime, Integer, SmallInteger, String, Text

from config.database import Base


class AppRelease(Base):
    """App 版本发布表(wgt 热更新)"""

    __tablename__ = 'sys_app_release'
    __table_args__ = {'comment': 'App版本发布表(wgt热更新)'}

    release_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='发布ID')
    platform = Column(String(16), nullable=False, comment='平台 android/ios/all(all=全平台)')
    version_name = Column(String(32), nullable=False, comment='显示版本号 如 1.10.0')
    version_code = Column(Integer, nullable=False, comment='版本号(整数,递增,客户端比对主键)')
    package_type = Column(String(8), nullable=False, default='wgt', server_default='wgt', comment='包类型 wgt/apk/ipa')
    object_name = Column(String(255), nullable=True, comment='MinIO对象名 app-release/{code}/{file}')
    file_size = Column(BigInteger, nullable=True, comment='包大小(字节)')
    md5 = Column(String(64), nullable=True, comment='MD5完整性校验')
    update_log = Column(Text, nullable=True, comment='更新日志')
    force_update = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='是否强制更新(0否 1是)')
    min_compatible_code = Column(
        Integer, nullable=False, default=0, server_default='0', comment='最低兼容版本号;客户端低于此值必须强制更新'
    )
    gray_enabled = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='灰度开关(0否 1是)v1预留')
    gray_percent = Column(SmallInteger, nullable=False, default=100, server_default='100', comment='灰度比例 0-100')
    status = Column(String(16), nullable=False, default='draft', server_default='draft', comment='状态 draft/published/offline')
    create_by = Column(String(64), nullable=True, default='', comment='创建者')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
    update_by = Column(String(64), nullable=True, default='', comment='更新者')
    update_time = Column(DateTime, nullable=True, default=datetime.now, comment='更新时间')
