"""
App 版本发布服务(wgt 资源热更新)

- check: 客户端传 {platform, versionCode} → 查最新 published 且 version_code > 客户端的记录,
  生成 wgt 的 MinIO presigned 下载 URL 一并返回;判断是否强制。
- upload: 把 wgt 二进制落到 MinIO(app-release/{code}/{code}.wgt),返回 objectName/fileSize/md5。
- add/list/delete: 管理端 CRUD。
"""

import hashlib
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from config.get_minio import MinioUtil
from module_release.dao.release_dao import ReleaseDao
from module_release.entity.do.release_do import AppRelease
from module_release.entity.vo.release_vo import AppReleaseModel, AppReleasePageQueryModel, CheckUpdateRequest


class ReleaseService:
    # ---------------- check(客户端检查更新,免鉴权)----------------
    @classmethod
    async def check_update(cls, db: AsyncSession, req: CheckUpdateRequest) -> dict[str, Any]:
        rel = await ReleaseDao.get_latest_published(db, req.platform, req.version_code)
        if not rel:
            return {'hasUpdate': False}

        # 灰度命中(v1 字段预留;gray_enabled='1' 且 percent<100 时按 device_id hash 取模)
        if rel.gray_enabled == '1' and rel.gray_percent < 100:
            seed = req.device_id or f'{req.platform}:{req.version_code}'
            bucket = int(hashlib.md5(seed.encode('utf-8')).hexdigest(), 16) % 100
            if bucket >= rel.gray_percent:
                return {'hasUpdate': False}

        force = rel.force_update == '1' or req.version_code < rel.min_compatible_code
        download_url = (
            MinioUtil.get_instance().get_presigned_url(rel.object_name) if rel.object_name else None
        )

        return {
            'hasUpdate': True,
            'version': rel.version_name,
            'versionCode': rel.version_code,
            'updateLog': rel.update_log,
            'downloadUrl': download_url,
            'forceUpdate': force,
            'fileSize': rel.file_size,
            'md5': rel.md5,
        }

    # ---------------- upload(wgt 上传到 MinIO)----------------
    @classmethod
    async def upload_wgt(cls, version_code: int, data: bytes) -> dict[str, Any]:
        # object_name 固定为 app-release/{code}/{code}.wgt:同版本重传覆盖,避免文件名特殊字符
        object_name = f'app-release/{version_code}/{version_code}.wgt'
        MinioUtil.get_instance().put(object_name, data)
        return {
            'objectName': object_name,
            'fileSize': len(data),
            'md5': hashlib.md5(data).hexdigest(),
        }

    # ---------------- 管理端 CRUD ----------------
    @classmethod
    async def add_release(
        cls, db: AsyncSession, req: AppReleaseModel, user_name: str
    ) -> int | None:
        """新增版本发布;重复(platform+version_code)返回 None"""
        if req.platform and req.version_code is not None:
            existed = await ReleaseDao.get_by_platform_code(db, req.platform, req.version_code)
            if existed:
                return None
        req.create_by = user_name
        req.create_time = datetime.now()
        req.update_by = user_name
        req.update_time = datetime.now()
        obj = await ReleaseDao.add_release(db, req)
        await db.commit()
        return obj.release_id

    @classmethod
    async def list_releases(
        cls, db: AsyncSession, query_object: AppReleasePageQueryModel, is_page: bool = True
    ) -> Any:
        return await ReleaseDao.list_releases(db, query_object, is_page)

    @classmethod
    async def delete_releases(cls, db: AsyncSession, release_ids: list[int]) -> None:
        await ReleaseDao.delete_releases(db, release_ids)
        await db.commit()
