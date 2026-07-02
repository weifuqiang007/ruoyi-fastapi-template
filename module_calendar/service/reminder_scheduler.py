"""
[已弃用 · DEPRECATED] 提醒调度层（module_calendar V1）

本地优先架构 V2.0 起，提醒改由【客户端本地调度】（local_reminder.js），
服务端不再注册/触发 APScheduler job。本模块保留以备未来"全端离线兜底推送"复用，
当前**不被任何代码导入**。请勿在新流程中调用 schedule_reminder / fire_reminder。
——————————————————————————————————————————————————————————————
原 V1 说明：
提醒调度层（module_calendar 核心）

设计要点（与落地确认书 §三修正1 一致）：
- 提醒走 APScheduler 自带 ``SQLAlchemyJobStore``（别名 'sqlalchemy'，见 config/get_scheduler.py），
  落 ``apscheduler_jobs`` 表，**不**走框架的 ``sys_job``（sys_job 是 cron-only 的管理员周期任务）。
- 一次性提醒用 ``DateTrigger``，重复用 ``IntervalTrigger`` / ``CronTrigger``，全部传 ``timezone=APP_TZ``。
- **多 worker 安全**：``cal_reminder`` 表是事实源；请求落到非 leader worker 时只写库（job_id 留空），
  由 leader 的 reconcile 循环补注册。leader 锁保证全集群只触发一次。
- 重启恢复：``SQLAlchemyJobStore`` 自动从 ``apscheduler_jobs`` 加载，**无需 rehydrate 钩子**。
"""

import asyncio
from datetime import datetime

from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import AsyncSessionLocal
from config.env import AppConfig
from config.get_scheduler import SchedulerUtil, scheduler
from module_calendar.dao.event_dao import EventDao
from module_calendar.dao.reminder_dao import ReminderDao
from module_calendar.entity.do.calendar_do import CalReminder
from utils.log_util import logger

# 使用框架已配置好的 SQLAlchemyJobStore（持久化到 apscheduler_jobs 表）
JOBSTORE = 'sqlalchemy'
RECONCILE_INTERVAL_SECONDS = 10


def _tz() -> str:
    """统一时区（AppConfig.app_tz，落地确认书 §三修正4）"""
    return AppConfig.app_tz


def _job_id(reminder_id: int) -> str:
    return f'cal_reminder_{reminder_id}'


def _build_trigger(
    remind_at: datetime,
    is_repeat: str,
    repeat_rule: str | None,
    repeat_start: datetime | None,
    repeat_end: datetime | None,
):
    """
    根据事件重复配置构建 APScheduler 触发器
    repeat_rule: none / daily / weekly / interval:<分钟> / cron:<6段表达式>
    """
    if is_repeat == '1' and repeat_rule and repeat_rule != 'none':
        tz = _tz()
        base = repeat_start or remind_at
        try:
            if repeat_rule.startswith('interval:'):
                minutes = int(repeat_rule.split(':', 1)[1])
                return IntervalTrigger(minutes=minutes, start_date=base, end_date=repeat_end, timezone=tz)
            if repeat_rule == 'daily':
                return CronTrigger(hour=base.hour, minute=base.minute, start_date=base, end_date=repeat_end, timezone=tz)
            if repeat_rule == 'weekly':
                return CronTrigger(
                    day_of_week=base.weekday(), hour=base.hour, minute=base.minute,
                    start_date=base, end_date=repeat_end, timezone=tz,
                )
            if repeat_rule.startswith('cron:'):
                return CronTrigger.from_crontab(repeat_rule.split(':', 1)[1], timezone=tz)
        except Exception as e:
            logger.warning(f'⚠️ 重复规则 {repeat_rule} 解析失败，降级为一次性提醒: {e}')
    # 一次性
    return DateTrigger(run_date=remind_at, timezone=_tz())


def _scheduler_ready() -> bool:
    """当前 worker 是否为 leader 且 scheduler 已启动（只有 leader 能 add/remove job）"""
    return bool(SchedulerUtil._is_leader and getattr(scheduler, 'running', False))


def schedule_reminder(
    reminder_id: int,
    remind_at: datetime,
    is_repeat: str = '0',
    repeat_rule: str | None = 'none',
    repeat_start: datetime | None = None,
    repeat_end: datetime | None = None,
) -> str | None:
    """
    注册提醒到 scheduler（持久化到 apscheduler_jobs）。
    非 leader worker 直接返回 None（事实源在 cal_reminder 表，由 reconcile 补注册）。
    :return: job_id 或 None
    """
    if not _scheduler_ready():
        return None
    trigger = _build_trigger(remind_at, is_repeat, repeat_rule, repeat_start, repeat_end)
    try:
        scheduler.add_job(
            func=fire_reminder,
            trigger=trigger,
            args=[reminder_id],
            id=_job_id(reminder_id),
            jobstore=JOBSTORE,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        return _job_id(reminder_id)
    except Exception as e:
        logger.error(f'❌ 注册提醒 {reminder_id} 失败: {e}')
        return None


def cancel_reminder(job_id: str | None) -> None:
    """取消提醒 job（非 leader 跳过，事实源由 reconcile 处理）"""
    if not job_id or not _scheduler_ready():
        return
    try:
        scheduler.remove_job(job_id)
    except Exception:
        # job 可能已触发后被自动移除，忽略
        pass


async def fire_reminder(reminder_id: int) -> None:
    """
    提醒触发回调（仅 leader 执行；APScheduler 从 jobstore 恢复后调用）。
    1. 查库校验提醒/事件仍有效
    2. 写站内通知 cal_notification
    3. 尽力推送（module_push，失败不阻断）
    4. 一次性→fired；重复→更新 remind_at 为下次，保持 pending
    """
    async with AsyncSessionLocal() as db:
        try:
            reminder = await ReminderDao.get_reminder_by_id(db, reminder_id)
            if not reminder:
                logger.warning(f'提醒 {reminder_id} 不存在，跳过')
                return
            if reminder.status in ('cancelled', 'fired'):
                logger.info(f'提醒 {reminder_id} 状态为 {reminder.status}，跳过触发')
                return
            event = await EventDao.get_event_by_id(db, reminder.event_id)
            if not event or event.status == 'cancelled':
                await ReminderDao.update_reminder_status_dao(db, reminder_id, 'cancelled')
                await db.commit()
                return

            # 1. 站内通知（必达）
            from module_calendar.service.notification_service import NotificationService

            await NotificationService.write_in_app(db, reminder, event)

            # 2. 推送（尽力，失败不阻断）
            push_ok = False
            try:
                from module_push.service.push_service import PushService

                push_ok = await PushService.send(
                    user_id=reminder.user_id,
                    title=event.title,
                    body=event.description or '',
                    payload={'event_id': event.event_id, 'reminder_id': reminder_id},
                )
            except Exception as e:
                logger.warning(f'⚠️ 提醒 {reminder_id} 推送失败（已落站内通知，不丢提醒）: {e}')

            now = datetime.now()

            # 3. 重复任务：更新 remind_at 为下次触发，保持 pending；否则标记 fired
            next_run = None
            if _scheduler_ready():
                job = scheduler.get_job(_job_id(reminder_id))
                if job:
                    next_run = job.next_run_time
            if event.is_repeat == '1' and next_run:
                await ReminderDao.update_reminder_status_dao(
                    db, reminder_id, 'pending', remind_at=next_run.replace(tzinfo=None), fired_at=now
                )
            else:
                await ReminderDao.update_reminder_status_dao(db, reminder_id, 'fired', fired_at=now)

            await db.commit()
            logger.info(f'✅ 提醒 {reminder_id} 已触发（推送: {"成功" if push_ok else "未投递/失败"}）')
        except Exception as e:
            await db.rollback()
            logger.error(f'❌ 触发提醒 {reminder_id} 异常: {e}')
            # 标记失败，便于后台重试（独立会话）
            try:
                async with AsyncSessionLocal() as err_db:
                    await ReminderDao.update_reminder_status_dao(
                        err_db, reminder_id, 'failed', fail_reason=str(e)[:500]
                    )
                    await err_db.commit()
            except Exception as ee:
                logger.error(f'❌ 标记提醒 {reminder_id} 失败状态也异常: {ee}')


async def reconcile_pending_reminders() -> None:
    """
    leader 周期性对账：把 cal_reminder 里未注册的 pending 补上 job，把 cancelled 的 job 取消。
    覆盖两种场景：
      a) 请求落在非 leader worker（job_id 为空）；
      b) 重启后内存态校准（SQLAlchemyJobStore 已自恢复，此处仅做幂等补全）。
    """
    if not _scheduler_ready():
        return
    try:
        async with AsyncSessionLocal() as db:
            # 待注册：pending 且 job_id 为空
            pending = (
                await db.execute(
                    select(CalReminder).where(CalReminder.status == 'pending', CalReminder.job_id.is_(None))
                )
            ).scalars().all()
            for r in pending:
                event = await EventDao.get_event_by_id(db, r.event_id)
                if not event:
                    continue
                job_id = schedule_reminder(
                    reminder_id=r.reminder_id,
                    remind_at=r.remind_at,
                    is_repeat=event.is_repeat,
                    repeat_rule=event.repeat_rule,
                    repeat_start=event.repeat_start,
                    repeat_end=event.repeat_end,
                )
                if job_id:
                    r.job_id = job_id
                    logger.info(f'➕ 对账补注册提醒 {r.reminder_id}')

            # 待取消：cancelled 且仍有 job_id
            cancelled = (
                await db.execute(
                    select(CalReminder).where(CalReminder.status == 'cancelled', CalReminder.job_id.is_not(None))
                )
            ).scalars().all()
            for r in cancelled:
                cancel_reminder(r.job_id)
                r.job_id = None

            await db.commit()
    except Exception as e:
        logger.error(f'❌ 提醒对账异常: {e}')


async def _reconcile_loop() -> None:
    """对账循环：等待 scheduler 就绪后周期执行（每个 worker 都起，但仅 leader 实际工作）"""
    # 先等 scheduler 启动
    waited = 0
    while not _scheduler_ready() and waited < 120:
        await asyncio.sleep(2)
        waited += 2
    # 立即对账一次（覆盖重启后非 leader 期间堆积的提醒）
    await reconcile_pending_reminders()
    while _scheduler_ready():
        await asyncio.sleep(RECONCILE_INTERVAL_SECONDS)
        await reconcile_pending_reminders()
