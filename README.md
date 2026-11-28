# 轨道保洁车地下站补水编组

补水编组以站点剩水为上限，消杀与客流冲突时调度员另行确认。 工作台面向地铁夜班保洁调度，处理保洁车补水计划单和分派站内补水。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18214`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

```sh
docker compose exec -T app python -m aquaroster.cli evidence
docker compose exec -T app python -m aquaroster.cli compare --capacity 0
docker compose down
```

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
