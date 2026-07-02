"""
module_calendar 启动钩子（本地优先架构 V2.0）

V1 在此启动 APScheduler 对账循环（_reconcile_loop）做服务端调度。
V2 提醒改由客户端本地调度，服务端不再调度，故本钩子改为空操作。

预置模块/标签的初始化由 sql/calendar_local_sync.sql 提供（部署时执行）。
"""

from common.lifecycle import LifecycleHooks
from utils.log_util import logger


@LifecycleHooks.register_startup('calendar_local_first')
async def on_startup(app) -> None:  # noqa: ARG001
    logger.info('module_calendar 本地优先架构：提醒由客户端本地调度，服务端仅同步')
