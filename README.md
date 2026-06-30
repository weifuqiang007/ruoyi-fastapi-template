# RuoYi-FastAPI 框架模板（Template）

这是一个**已与业务解耦的 RuoYi-Vue3-FastAPI 框架核心**，作为各产品后端的统一起点。
在此之上加业务模块（`module_xxx/`）、配 `.env`、跑种子 SQL，即可拉起一个新产品后端。

> 来源：从反身性研修系统后端剥离业务（`module_learning` / `module_rag` / `utils/ragflowmodels`）而成。
> 框架层与业务层**双向解耦**：框架零业务 import，业务经两个扩展点自注册。

---

## 一、框架组成

| 目录/文件 | 说明 |
|---|---|
| `module_admin/` | RBAC 框架核心：user / role / menu / dept / dict / config / log / notice / post / job |
| `module_ai/` | AI/LLM 集成（litellm 多模型抽象：对话、模型管理） |
| `module_generator/` | 代码生成器（开发期按表生成 CRUD） |
| `cli/` | 命令行工具 |
| `common/` | 框架公共层：路由自动发现、`lifecycle`（启动钩子）、`login_policy`（登录校验）、aspect、vo、enums |
| `config/` | 配置与基础设施单例：`get_db` / `get_redis` / `get_scheduler` / `get_minio`（`MinioUtil`）、`env`、`database` |
| `utils/` | 无状态工具：log / response / page / pwd / crypto / common … |
| `middlewares/`、`exceptions/`、`sub_applications/` | 中间件、异常处理、子应用 |
| `server.py` / `app.py` | 应用入口（lifespan 初始化 Redis/DB/Scheduler/MinIO + 注册路由 + 发现钩子） |
| `alembic/` | 迁移（当前 `versions/` 空，建表用 `init_create_table` + 种子 SQL） |
| `sql/ruoyi-fastapi*.sql` | 框架种子数据（sys_* 表、admin 用户、默认菜单/角色/字典） |

## 二、两个业务自注册扩展点（核心机制）

框架**不 import 任何 `module_xxx`**。业务模块把"要框架替我执行的逻辑"写在各自的 `hooks.py` 里，
启动时由 `LifecycleHooks.discover_and_load()` 自动扫描 `module_*/hooks.py` 并触发注册。

| 扩展点 | 注册装饰器 | 语义 | 何时用 |
|---|---|---|---|
| `common/lifecycle.py` | `@LifecycleHooks.register_startup('name')` | **fail-soft**：失败不阻断启动 | 启动时预热资源（向量库、模型、外部连接） |
| `common/login_policy.py` | `@LoginPolicyHooks.register_login_validator('name')` | **fail-fast**：抛 `LoginException` 阻断登录 | 登录准入校验（会员到期、注册审核、token 额度） |

`module_*/hooks.py` 是**可选的**——没有就不写，`discover` 扫不到即跳过。只有 HTTP 接口的模块无需 `hooks.py`，
`auto_register_routers` 会自动发现 `module_xxx/controller/*.py`。

## 三、用一个新产品（以 `module_lawyer` 为例）

```bash
git clone <本模板仓> lawyer-backend
cd lawyer-backend
# 1. 建 .env（参考 .env.dev，改 DB/REDIS/JWT_SECRET_KEY/MINIO 等占位值）
# 2. 建库 + 跑框架种子
#    psql -f sql/ruoyi-fastapi-pg.sql   # 建 sys_* 表 + 默认 admin/菜单/字典
# 3. 加业务模块
mkdir -p module_lawyer/controller
#    写 module_lawyer/controller/lawyer_controller.py（用 APIRouterPro）→ 接口自动上线
#    需要启动初始化/登录校验？再写 module_lawyer/hooks.py
# 4. 启动
python app.py   # 或 uvicorn server:create_app --port 9099
```

### 业务模块最小结构

```
module_lawyer/
├── controller/        # 必须（否则接口不被发现）：xxx_controller.py 用 APIRouterPro(prefix='/lawyer')
├── service/           # 可选
├── dao/               # 可选
├── entity/{do,vo}/    # 可选（do 里的 SQLAlchemy 模型会被 find_models 自动发现建表）
└── hooks.py           # 可选（仅当需要 startup 钩子或 login 校验时）
```

### hooks.py 模板

```python
from common.lifecycle import LifecycleHooks
from common.login_policy import LoginPolicyHooks

@LifecycleHooks.register_startup('lawyer_warmup')
async def warmup(app) -> None:
    ...   # fail-soft：抛异常只 warning，不阻断启动

@LoginPolicyHooks.register_login_validator('lawyer_member_check')
async def check_member(query_db, user_id: int) -> None:
    from exceptions.exception import LoginException
    # fail-fast：抛 LoginException 会阻断登录
```

## 四、框架更新如何流转到各产品

- **新产品**：本模板就是它的起点，共享 git 历史。框架在本仓 `main` 改动后，产品 `git pull`（或 merge）
  即可干净合并——框架文件与业务文件分属不同目录，不冲突。
- **反身性研修（母仓）**：因历史结构不同（backend 在子目录），用 `git cherry-pick <框架提交>` 同步单个框架改动。

## 五、关键文件索引

- 路由自动发现（单层 glob，模块须在仓根同级）：`common/router.py:301-311`
- 钩子自动发现（同上）：`common/lifecycle.py:50-58`
- 模型自动发现（递归 walk，建表靠它）：`utils/import_util.py:54-123`
- MinIO 基础设施：`config/get_minio.py`（`MinioUtil`，与 `RedisUtil`/`SchedulerUtil` 同列）
- 登录流程接入点：`module_admin/service/login_service.py`（`LoginPolicyHooks.run_login_validators`）

## 六、首次启动注意事项

- `.env.*` 里的密钥/密码已替换为占位符，**部署前务必改成真实值**（尤其 `JWT_SECRET_KEY`）。
- MinIO 未配置时不阻断启动（fail-soft），仅 warning；用到对象存储时再配。
- 模型建表走 `init_create_table`（基于 `find_models` 扫到的 ORM 模型），首次启动会自动建 sys_* 表（也可手动跑种子 SQL）。
