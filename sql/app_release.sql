-- =====================================================================
-- module_release · App 版本发布(wgt 资源热更新)DDL(PostgreSQL)
-- 文件:sql/app_release.sql
-- 用途:App 版本管理表。客户端 /release/check 比对版本后下载 wgt 热安装。
--       与 ORM Base.metadata.create_all 对齐,可重复执行(幂等)。
-- 目标库:主库(与 sys_config 同库)。
--
-- 设计要点:
--   · version_code(整数)为客户端比对主键;version_name 仅用于显示。
--   · wgt 包存 MinIO(bucket=rag),object_name 形如 app-release/{code}/{file};
--     /release/check 返回 presigned URL,客户端用 uni.downloadFile 直下。
--   · force_update=1 或 客户端 code < min_compatible_code → 强制更新。
--   · 灰度字段(gray_*)v1 预留,check 接口默认 gray_enabled='0' 直通。
--   · 菜单/权限标识(system:release:list/add/remove)请在 ruoyi 后台手动配置。
-- =====================================================================

CREATE TABLE IF NOT EXISTS sys_app_release (
    release_id          BIGSERIAL    PRIMARY KEY,
    platform            VARCHAR(16)  NOT NULL,                       -- android/ios/all(all=全平台)
    version_name        VARCHAR(32)  NOT NULL,                       -- 显示版本号 如 1.10.0
    version_code        INTEGER      NOT NULL,                       -- 版本号(整数,递增,客户端比对主键)
    package_type        VARCHAR(8)   NOT NULL DEFAULT 'wgt',         -- wgt/apk/ipa
    object_name         VARCHAR(255),                                -- MinIO对象名 app-release/{code}/{file}
    file_size           BIGINT,                                      -- 包大小(字节)
    md5                 VARCHAR(64),                                 -- MD5完整性校验
    update_log          TEXT,                                        -- 更新日志
    force_update        CHAR(1)      NOT NULL DEFAULT '0',           -- 0否 1是
    min_compatible_code INTEGER      NOT NULL DEFAULT 0,             -- 客户端低于此值必须强制更新
    gray_enabled        CHAR(1)      NOT NULL DEFAULT '0',           -- 灰度开关(v1预留)
    gray_percent        SMALLINT     NOT NULL DEFAULT 100,           -- 灰度比例 0-100
    status              VARCHAR(16)  NOT NULL DEFAULT 'draft',       -- draft/published/offline
    create_by           VARCHAR(64)  DEFAULT '',
    create_time         TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    update_by           VARCHAR(64)  DEFAULT '',
    update_time         TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- 同平台同版本号唯一
CREATE UNIQUE INDEX IF NOT EXISTS uq_app_release_platform_code
    ON sys_app_release(platform, version_code);

-- check 查询主索引:按平台+状态取最新版本
CREATE INDEX IF NOT EXISTS idx_app_release_check
    ON sys_app_release(platform, status, version_code DESC);

-- =====================================================================
-- 校验:
--   SELECT release_id, platform, version_name, version_code, status
--   FROM sys_app_release ORDER BY version_code DESC;
-- =====================================================================
