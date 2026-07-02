"""
推送通道抽象（module_push）

「两者都接」：极光 JPush（本期实现）+ uni-push（预留 stub）。
新通道只需继承 PushChannel 并在 get_channel 注册即可，module_calendar 等调用方只认 PushService.send。

凭证留空（PushConfig）→ 该通道不可用，PushService 自动降级为「仅站内通知」，不阻断提醒。
"""

import base64
import json
from typing import Any

from config.env import PushConfig
from utils.log_util import logger


class PushChannel:
    """推送通道抽象基类"""

    name = ''

    async def send(
        self, registration_id: str, title: str, body: str, payload: dict[str, Any] | None = None
    ) -> bool:
        raise NotImplementedError


class JPushChannel(PushChannel):
    """极光 JPush REST API v3 实现"""

    name = 'jpush'

    def __init__(self, app_key: str, master_secret: str, url: str) -> None:
        if not app_key or not master_secret:
            raise ValueError('极光 app_key/master_secret 未配置')
        self._app_key = app_key
        self._master_secret = master_secret
        self._url = url
        token = base64.b64encode(f'{app_key}:{master_secret}'.encode()).decode()
        self._headers = {'Authorization': f'Basic {token}', 'Content-Type': 'application/json'}

    async def send(
        self, registration_id: str, title: str, body: str, payload: dict[str, Any] | None = None
    ) -> bool:
        import httpx

        data = {
            'platform': 'all',
            'audience': {'registration_id': [registration_id]},
            'notification': {
                'alert': body or title,
                'android': {'title': title, 'extras': payload or {}},
                'ios': {'alert': body or title, 'sound': 'default', 'extras': payload or {}},
            },
            # apns_production: prod 环境走正式通道，其余走开发通道（后续可抽到 PushConfig）
            'options': {'apns_production': False},
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self._url, headers=self._headers, content=json.dumps(data))
            if resp.status_code == 200:
                logger.info(f'极光推送成功 rid={registration_id[:16]}...')
                return True
            logger.warning(f'极光推送失败 status={resp.status_code} body={resp.text[:200]}')
            return False
        except Exception as e:
            logger.warning(f'极光推送异常 rid={registration_id[:16]}...: {e}')
            return False


class UniPushChannel(PushChannel):
    """DCloud uni-push（第一期占位 stub）"""

    name = 'unipush'

    async def send(
        self, registration_id: str, title: str, body: str, payload: dict[str, Any] | None = None
    ) -> bool:
        logger.warning('uni-push 通道第一期未实现，已自动降级为站内通知（不丢提醒）')
        return False


# 通道实例缓存（按配置懒构建）
_channel_cache: dict[str, PushChannel] = {}


def get_channel(provider: str) -> PushChannel | None:
    """按 provider 取通道实例；未配置凭证则返回 None（调用方降级站内通知）"""
    if provider in _channel_cache:
        return _channel_cache[provider]
    channel: PushChannel | None = None
    try:
        if provider == 'jpush' and PushConfig.jpush_app_key and PushConfig.jpush_master_secret:
            channel = JPushChannel(
                PushConfig.jpush_app_key, PushConfig.jpush_master_secret, PushConfig.jpush_push_url
            )
        elif provider == 'unipush' and PushConfig.unipush_app_id:
            channel = UniPushChannel()
    except Exception as e:
        logger.warning(f'推送通道 {provider} 初始化失败: {e}')
        channel = None
    if channel is not None:
        _channel_cache[provider] = channel
    return channel
