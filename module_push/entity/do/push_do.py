from datetime import datetime

from sqlalchemy import CHAR, BigInteger, Column, DateTime, String

from config.database import Base


class PushDevice(Base):
    """
    推送设备表（module_push）

    一个用户可绑定多台设备（手机+电脑+网页），每台设备登记一个推送通道 provider + registration_id。
    provider: jpush（极光，本期实现）/ unipush（DCloud uni-push，预留）
    """

    __tablename__ = 'push_device'
    __table_args__ = {'comment': '推送设备表'}

    device_id = Column(BigInteger, primary_key=True, nullable=False, autoincrement=True, comment='设备ID')
    user_id = Column(BigInteger, nullable=False, comment='用户ID')
    provider = Column(String(20), nullable=False, default='jpush', server_default='jpush', comment='推送通道（jpush/unipush）')
    platform = Column(String(20), nullable=True, comment='平台（android/ios/web）')
    registration_id = Column(String(255), nullable=False, comment='通道设备标识（极光 registration_id 等）')
    device_model = Column(String(128), nullable=True, comment='设备型号')
    status = Column(CHAR(1), nullable=False, default='0', server_default='0', comment='状态（0正常 1失效）')
    create_by = Column(String(64), nullable=True, default='', comment='创建者')
    create_time = Column(DateTime, nullable=True, default=datetime.now, comment='创建时间')
    update_by = Column(String(64), nullable=True, default='', comment='更新者')
    update_time = Column(DateTime, nullable=True, default=datetime.now, comment='更新时间')
