"""
语义结构化服务（module_calendar）

文本/语音 → 事件草稿。两段式（落地确认书 §三修正2）：
1. **启发式解析（默认，零依赖、必可用）**：用正则解析中文时间表达（明天下午3点 / 30分钟后 / 每天…）。
2. **AI 增强（可选，agno 结构化输出）**：传入 model_id 时尝试用大模型抽取，失败自动回退启发式。

失败兜底：任何异常都不阻断，原样落 title、start_at=now。
"""

import re
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from config.env import AppConfig
from module_calendar.entity.do.calendar_do import CalAiParseLog
from module_calendar.entity.vo.calendar_vo import CalEventDraftModel
from utils.log_util import logger

# 中文数字映射
_CN_NUM = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
_WEEKDAY_CN = {'一': 0, '二': 1, '三': 2, '四': 3, '五': 4, '六': 5, '日': 6, '天': 6}


def _cn_to_int(s: str) -> int:
    """中文数字转 int（支持 '三'、'十五'、'二十'、'二十三' 等）"""
    if s.isdigit():
        return int(s)
    if s in _CN_NUM:
        return _CN_NUM[s]
    if '十' in s:
        left, _, right = s.partition('十')
        left_v = _CN_NUM.get(left, 1) if left else 1
        right_v = _CN_NUM.get(right, 0) if right else 0
        return left_v * 10 + right_v
    return 0


def _now() -> datetime:
    """当前时间（按 APP_TZ 本地解释 naive datetime）"""
    return datetime.now()


def _detect_repeat(text: str) -> tuple[str, str]:
    """识别重复规则，返回 (is_repeat, repeat_rule)。同时返回被消费的片段以便剔除标题。"""
    if '每天' in text or '每日' in text or '天天' in text:
        return '1', 'daily'
    m = re.search(r'工作日', text)
    if m:
        return '1', 'cron:0 0 9 * * 1-5'  # 默认 9 点，按 start 时间会重算
    m = re.search(r'每周([一二三四五六日天])', text)
    if m:
        return '1', 'weekly'
    m = re.search(r'每隔?\s*(\d+|[一二三四五六七八九十]+)\s*(分钟|小时|天)', text)
    if m:
        n = _cn_to_int(m.group(1))
        unit = m.group(2)
        minutes = n if unit == '分钟' else n * 60 if unit == '小时' else n * 1440
        return '1', f'interval:{minutes}'
    return '0', 'none'


def _detect_offset(text: str) -> tuple[timedelta | None, str]:
    """识别 'N分钟后/小时后/天后'，返回 (偏移, 被消费片段)"""
    m = re.search(r'(\d+|[一二三四五六七八九十]+)\s*(分钟|小时|天)后', text)
    if not m:
        return None, ''
    n = _cn_to_int(m.group(1))
    unit = m.group(2)
    delta = timedelta(minutes=n) if unit == '分钟' else timedelta(hours=n) if unit == '小时' else timedelta(days=n)
    return delta, m.group(0)


def _detect_time(text: str, base: datetime) -> tuple[datetime, str]:
    """识别时刻 '下午3点(15分)' / '15:30' / '3点'，返回 (时刻, 片段)。找不到则用 base 当前时分。"""
    # 24小时制 15:30
    m = re.search(r'(\d{1,2})[:：](\d{1,2})', text)
    if m:
        return base.replace(hour=int(m.group(1)) % 24, minute=int(m.group(2)) % 60, second=0, microsecond=0), m.group(0)

    # 上午/下午/晚上 + N点[N分]
    m = re.search(r'(今早|今晚|早上|早晨|上午|中午|下午|傍晚|晚上|夜里)?\s*(\d+|[一二三四五六七八九十]+)\s*点(?:\s*(\d+|[一二三四五六七八九十]+)\s*分)?', text)
    if m:
        period = m.group(1)
        hour = _cn_to_int(m.group(2))
        minute = _cn_to_int(m.group(3)) if m.group(3) else 0
        if period in ('下午', '傍晚', '晚上', '夜里', '今晚') and hour < 12:
            hour += 12
        if period in ('中午',):
            hour = 12 if hour == 0 else hour
        return base.replace(hour=hour % 24, minute=minute % 60, second=0, microsecond=0), m.group(0)

    return base.replace(second=0, microsecond=0), ''


def _detect_date(text: str, base: datetime) -> tuple[datetime, str]:
    """识别相对日期，返回 (日期基准, 片段)"""
    if '后天' in text:
        return base + timedelta(days=2), '后天'
    if '大后天' in text:
        return base + timedelta(days=3), '大后天'
    if '明天' in text or '明日' in text:
        return base + timedelta(days=1), '明天' if '明天' in text else '明日'
    if '昨天' in text:
        return base - timedelta(days=1), '昨天'
    m = re.search(r'下周([一二三四五六日天])', text)
    if m:
        target = _WEEKDAY_CN.get(m.group(1), 0)
        # 下周X：到下一个该星期几的天数（今天同星期几则 +7）
        days_ahead = (target - base.weekday()) % 7 or 7
        return base + timedelta(days=days_ahead), m.group(0)
    m = re.search(r'这周|本周', text)
    if m:
        return base, m.group(0)
    return base, ''


def _clean_title(text: str, consumed: list[str]) -> str:
    """剔除已识别的时间片段 + 口语词，剩余作为标题"""
    t = text
    for c in consumed:
        t = t.replace(c, '')
    # 去口语 + 重复频次词
    t = re.sub(r'(提醒我|叫我|让我|帮我|通知我|记得|要|该|每天|每日|天天|每周|工作日|每隔)', '', t)
    t = re.sub(r'[，,。！!？?了啊呢吧]', '', t)
    t = t.strip()
    return t or text.strip()[:20]


def heuristic_parse(text: str) -> CalEventDraftModel:
    """启发式中文时间解析（零依赖，必可用）"""
    now = _now()
    is_repeat, repeat_rule = _detect_repeat(text)

    # 偏移优先（"30分钟后"覆盖日期/时刻）
    delta, off_frag = _detect_offset(text)
    if delta is not None:
        start_at = now + delta
        consumed = [off_frag]
        if is_repeat == '1':
            # "每隔30分钟" 已由 repeat 处理，这里 off 只作首触
            start_at = now
    else:
        date_base, date_frag = _detect_date(text, now)
        start_at, time_frag = _detect_time(text, date_base)
        consumed = [date_frag, time_frag]

    # 重复任务的起止默认值
    repeat_start = None
    repeat_end = None
    if is_repeat == '1':
        repeat_start = start_at
        repeat_end = start_at + timedelta(days=365)  # 默认重复一年，用户可在表单改

    title = _clean_title(text, consumed)
    return CalEventDraftModel(
        title=title or '提醒事项',
        start_at=start_at,
        is_repeat=is_repeat,
        repeat_rule=repeat_rule,
        repeat_start=repeat_start,
        repeat_end=repeat_end,
        confidence=0.7 if title else 0.4,
        source='heuristic',
    )


async def _try_ai_parse(text: str, model_id: int | None) -> CalEventDraftModel | None:
    """可选：用 agno 结构化输出增强解析。无 model_id 或任何异常 → 返回 None（回退启发式）。"""
    if not model_id:
        return None
    try:
        from agno.agent import Agent

        from config.database import AsyncSessionLocal
        from module_ai.dao.ai_model_dao import AiModelDao
        from module_ai.entity.vo.ai_model_vo import AiModelModel
        from utils.ai_util import AiUtil
        from utils.common_util import CamelCaseUtil
        from utils.crypto_util import CryptoUtil

        # 复用 module_ai 的模型工厂（不绑死单一厂商）
        async with AsyncSessionLocal() as db:
            row = await AiModelDao.get_ai_model_detail_by_id(db, model_id)
        if not row:
            return None
        cfg = AiModelModel(**CamelCaseUtil.transform_result(row))
        model = AiUtil.get_model_from_factory(
            provider=cfg.provider,
            model_code=cfg.model_code,
            model_name=cfg.model_name,
            api_key=CryptoUtil.decrypt(cfg.api_key),
            base_url=cfg.base_url,
            temperature=0,
        )
        agent = Agent(
            model=model,
            description='你是日历事件抽取器。从用户中文输入抽取任务与时间，严格按 JSON 输出：'
            '{"title":"","contact_name":"","description":"","location":"","start_at":"YYYY-MM-DD HH:MM",'
            '"is_repeat":"0|1","repeat_rule":"none|daily|weekly|interval:<分钟>|cron:<expr>"}',
            markdown=False,
        )
        run = await agent.arun(text)
        import json

        raw = run.content if hasattr(run, 'content') else str(run)
        data = json.loads(raw) if isinstance(raw, str) and raw.strip().startswith('{') else None
        if not data:
            return None
        return CalEventDraftModel(
            title=data.get('title'),
            contact_name=data.get('contact_name'),
            description=data.get('description'),
            location=data.get('location'),
            start_at=datetime.strptime(data['start_at'], '%Y-%m-%d %H:%M') if data.get('start_at') else None,
            is_repeat=data.get('is_repeat', '0'),
            repeat_rule=data.get('repeat_rule', 'none'),
            source='ai',
            confidence=0.9,
        )
    except Exception as e:
        logger.debug(f'AI 解析未启用或失败，回退启发式: {e}')
        return None


class EventParserService:
    """
    事件语义解析服务
    """

    @classmethod
    async def parse_to_event(
        cls, db: AsyncSession, text: str, user_id: int, model_id: int | None = None
    ) -> CalEventDraftModel:
        """
        文本/语音 → 事件草稿。先试 AI（可选），失败回退启发式；写解析日志便于调优。
        """
        draft = await _try_ai_parse(text, model_id) or heuristic_parse(text)
        if draft.start_at is None:
            draft.start_at = _now()
            draft.confidence = min(draft.confidence, 0.3)
        # 落解析日志（fail-soft，不阻断）
        try:
            import json

            db.add(
                CalAiParseLog(
                    user_id=user_id,
                    raw_input=text,
                    parsed_json=json.dumps(draft.model_dump(mode='json'), ensure_ascii=False),
                    model=f'{draft.source}:{model_id}' if model_id else draft.source,
                )
            )
            await db.flush()
        except Exception as e:
            logger.debug(f'解析日志写入失败（忽略）: {e}')

        return draft
