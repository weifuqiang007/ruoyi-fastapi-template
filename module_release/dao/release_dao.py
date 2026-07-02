from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from common.vo import PageModel
from module_release.entity.do.release_do import AppRelease
from module_release.entity.vo.release_vo import AppReleaseModel, AppReleasePageQueryModel
from utils.page_util import PageUtil


class ReleaseDao:
    """App 版本发布数据库操作层"""

    @classmethod
    async def get_latest_published(
        cls, db: AsyncSession, platform: str, current_code: int
    ) -> AppRelease | None:
        """
        取该平台「已发布、且 version_code > 客户端当前版本」的最新一条

        :param db: orm
        :param platform: android / ios(all 视为全平台命中)
        :param current_code: 客户端当前 version_code
        """
        query = (
            select(AppRelease)
            .where(
                AppRelease.status == 'published',
                or_(AppRelease.platform == platform, AppRelease.platform == 'all'),
                AppRelease.version_code > current_code,
            )
            .order_by(AppRelease.version_code.desc())
            .limit(1)
        )
        return (await db.execute(query)).scalars().first()

    @classmethod
    async def get_release_by_id(cls, db: AsyncSession, release_id: int) -> AppRelease | None:
        return (
            (await db.execute(select(AppRelease).where(AppRelease.release_id == release_id)))
            .scalars()
            .first()
        )

    @classmethod
    async def list_releases(
        cls, db: AsyncSession, query_object: AppReleasePageQueryModel, is_page: bool = True
    ) -> PageModel | list[dict[str, Any]]:
        query = (
            select(AppRelease)
            .where(
                AppRelease.platform == query_object.platform if query_object.platform else True,
                AppRelease.status == query_object.status if query_object.status else True,
                AppRelease.version_name.like(f'%{query_object.version_name}%')
                if query_object.version_name
                else True,
            )
            .order_by(AppRelease.version_code.desc())
            .distinct()
        )
        return await PageUtil.paginate(db, query, query_object.page_num, query_object.page_size, is_page)

    @classmethod
    async def get_by_platform_code(
        cls, db: AsyncSession, platform: str, version_code: int
    ) -> AppRelease | None:
        """按 (platform, version_code) 查重(唯一索引)"""
        return (
            (
                await db.execute(
                    select(AppRelease).where(
                        AppRelease.platform == platform,
                        AppRelease.version_code == version_code,
                    )
                )
            )
            .scalars()
            .first()
        )

    @classmethod
    async def add_release(cls, db: AsyncSession, release: AppReleaseModel) -> AppRelease:
        obj = AppRelease(**release.model_dump())
        db.add(obj)
        await db.flush()
        return obj

    @classmethod
    async def delete_releases(cls, db: AsyncSession, release_ids: list[int]) -> None:
        await db.execute(delete(AppRelease).where(AppRelease.release_id.in_(release_ids)))
