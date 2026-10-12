# v0.3.0 发布配置与回退审计

2026-10-12。范围为本地、隔离、自有资源；业务数据库未启动或迁移。

| 项目 | 实际审计结果 | 证据/限制 |
| --- | --- | --- |
| 正式版本 | pyproject、uv.lock、web package、OpenAPI及页面均0.2.0 | 下一候选目标0.3.0未发布；本轮不伪装已生成新的正式包 |
| 默认开关 | Agent无注入Runtime返回503；conversation需显式授权配置；V2仅候选profile | `api.py`、`settings.py`；检索pool20、补齐false、relevance-v1、exact-v1保留 |
| 环境与凭据 | 环境SecretStr、生成ignored测试admin、loopback、自有标记 | 不导出私有admin文件、完整DSN或Provider错误body；未知秘密不承诺全覆盖 |
| Docker/Compose | pinned PG18.1、Redis8.2.9、Qdrant1.16.3；隔离临时项目实际build/up/readiness/worker ping/down通过 | 无host端口/业务bind的安装烟测；不等于模型服务或真实付费任务部署证明 |
| Alembic | head0015；空库重复升级、populated0012/0013历史事实保留、0014→0015升级/readback | 无本轮新业务schema；旧业务库未迁移 |
| 回退 | 0015降级明确拒绝，数据保留；自有0014完整dump恢复到新库并再升级通过 | 合成单KB演练，不代替历史全DB/ACL/sequence恢复认证；历史仍PARTIALLY_VERIFIED |
| API/前端契约 | Pydantic/OpenAPI生成TS与检查通过 | 不手写另一套API类型，不放宽最终引用校验 |
| 锁与供应链 | uv.lock/pnpm-lock和模型/worker锁存在；CI actions与容器digest固定 | 本轮未执行在线漏洞库/SBOM完整许可证审核，不宣称零漏洞 |
| CI | 既有Windows/Linux离线与Linux服务烟测workflow；本地必要集成已补测 | 本轮未触发远程CI；集成CI常态化属于v0.4 P0 |
| 缺少依赖 | /health/ready仅声明durable_api；model_health要求另查网关；无Runtime安全拒绝；模型不可用/降级回归覆盖 | 网关缺失不会把durable ready冒充LLM ready；API缺DB返回503；安装smoke模型URL故意不可用 |
| README/Quickstart | 原0.2安装身份保留；增加受限候选审查入口与实验范围 | 运行前需项目模型资源与显式授权；不提供自动付费开关 |

`scripts/smoke_release.py` 原先固定0014，不能反映当前schema；已改为读取实际Alembic
head与包版本，增加fresh ignored输出参数。碰撞资源不启动/清理、部分启动失败只清理
自有namespace、清理残留不能PASS的单元回归全部通过。保留首次测试失败及修复收据。

安装/升级/回退路径：在新隔离环境锁定安装→检查源码/锁/镜像/schema/config身份→
备份PG、blob及manifest→停写→迁移→读回旧授权、原文/引用与接受结果→受控启用。
出现不可逆迁移时修复前进，或恢复**同一套经验证的完整备份**；不得绕过0015拒绝，
不得直接删除Agent审计数据。恢复旧二进制前必须另外证明schema兼容。

本轮安装烟测和合成迁移备份不能证明业务库可随意恢复，也不能外推零停机、生产SLO、
Linux模型链或任意PDF支持。正式版本号变更、镜像候选、发布授权及目标环境复验均为
真正发布前条件，本轮未push/tag/Release，也未开启实验默认。
