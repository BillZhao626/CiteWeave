# ADR 0341 · 降级前先确认阅读表没有读写者

## 曾经遗漏的提交

原来的保护先检查阅读表为空，再执行删表。这两个语句处于同一个 PostgreSQL 事务内。独立的保存请求仍可能在检查后提交。在隔离实例上用两个连接重现了这个时序。连接一检查空分组，连接二成功写入分组并提交，连接一仍能执行删表。实验强制回滚了连接一的 DDL。

## 决定

只调整 0024、0025 和 0026 的降级步骤。升级逻辑、表结构、历史数据和索引格式不变。迁移需停写并备份，以下保护是额外防线。

1. 检查实际事务隔离级别为 `READ COMMITTED`。更早取得的固定快照即使在锁到手后也可能看不见刚提交的行。
2. 在查询空表之前，对即将删除的阅读表请求 `ACCESS EXCLUSIVE NOWAIT`。读者或写者仍在使用时立刻失败。此时停止操作，安排独占维护时间，不轮询、不终止用户连接。
3. 在同一个事务内确认表为空，持锁至降级结束。即使用户已经清空了分组，仍需保留用于并发核对的修订号。发现任何记录就拒绝降级。跨版本回退应从独立备份恢复。

## 依据和取舍

[PostgreSQL 18 的锁语义](https://www.postgresql.org/docs/18/sql-lock.html)说明了取锁顺序和快照时点的影响。[LockTableCommand](https://github.com/postgres/postgres/blob/REL_18_1/src/backend/commands/lockcmds.c#L42-L63) 把立即失败的选项传给关系查找。[RemoveRelations](https://github.com/postgres/postgres/blob/REL_18_1/src/backend/commands/tablecmds.c#L1523-L1555) 在删表阶段才获取排他锁。提前获取同级锁可以避免读者持锁时的升级等待。调用者的停机约定和依赖合作方的咨询锁都不能单独覆盖不知情的并发客户端。

[隔离 PostgreSQL 测试](../../tests/test_reading_migration.py)在 DROP 前用另一个连接申请写入所需的锁，逐表确认空表降级和恢复，另测活跃读者、旧快照和已有历史。仅验证这三张阅读表，不覆盖其他历史迁移或完整备份恢复。
