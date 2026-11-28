# 深度登记 · AI/ML

## 功能模块

| 模块 ID | 职责 | 算法与约束 | 核心实现 | 独立测试 |
| --- | --- | --- | --- | --- |
| M1 | wash_shift · 单据规范校验、同版冲突隔离和来源对账 | 保洁车补水计划单 | `src/aquaroster/wash_shift/service.py` | `tests/test_wash_shift.py` |
| M2 | station_intervals · 按收件与标签成熟时点分别回放三套时间窗 | 保洁车补水计划单 | `src/aquaroster/station_intervals/service.py` | `tests/test_station_intervals.py` |
| M3 | track_signals · 按工艺派生指标、锁定训练窗口尺度和异常边界 | 保洁车补水计划单 | `src/aquaroster/track_signals/service.py` | `tests/test_track_signals.py` |
| M4 | water_forecast · 训练主模型、逐单推断并留存可追溯参数 | 保洁车补水计划单 | `src/aquaroster/water_forecast/service.py` | `tests/test_water_forecast.py` |
| M5 | cistern_backtest · 使用独立校准与留出窗，报告区间覆盖和历史基线 | 保洁车补水计划单 | `src/aquaroster/cistern_backtest/service.py` | `tests/test_cistern_backtest.py` |
| M6 | depot_shift · 按历史分桶和工位构成报告分布变化 | 保洁车补水计划单 | `src/aquaroster/depot_shift/service.py` | `tests/test_depot_shift.py` |
| M7 | fill_assignment · 按多条状态约束和可用容量形成处置单 | 保洁车补水计划单 | `src/aquaroster/fill_assignment/service.py` | `tests/test_fill_assignment.py` |
| M8 | tank_log · 原子签发、并发拦截和 CSV 守恒导出 | 保洁车补水计划单 | `src/aquaroster/tank_log/service.py` | `tests/test_tank_log.py` |
| M9 | cistern_backtest · 按分区选定校准来源（原校准/本区修正/借用别区） | 保洁车补水计划单 | `src/aquaroster/cistern_backtest/policy.py` | `tests/test_calibration_policy.py` |

## 陷阱登记

| TRAP | 输入情况 | 设计 | 实现 | 测试锚点 |
| --- | --- | --- | --- | --- |
| TRAP-14 | 同修订版本冲突 | 显式边界验证与可定位回执 | `src/aquaroster/wash_shift/service.py` | `tests/test_wash_shift.py::test_revision_collision_quarantines_both` |
| TRAP-19 | 异常证据优先于容量条件 | 显式边界验证与可定位回执 | `src/aquaroster/fill_assignment/service.py` | `tests/test_fill_assignment.py::test_rule_order_is_explicit_when_failures_overlap` |
| TRAP-23 | 迟到记录只有收件后才可见 | 显式边界验证与可定位回执 | `src/aquaroster/station_intervals/service.py` | `tests/test_station_intervals.py::test_event_and_receipt_must_both_be_visible` |
| TRAP-24 | 分配总量与剩余容量守恒 | 显式边界验证与可定位回执 | `src/aquaroster/fill_assignment/service.py` | `tests/test_fill_assignment.py::test_default_reservation_reconciles` |
| TRAP-32 | 恒定观测列稳健缩放 | 显式边界验证与可定位回执 | `src/aquaroster/track_signals/service.py` | `tests/test_track_signals.py::test_zero_spread_is_well_defined` |
| TRAP-42 | 未来修订隔离 | 显式边界验证与可定位回执 | `src/aquaroster/station_intervals/service.py` | `tests/test_station_intervals.py::test_future_correction_cannot_reach_training` |
| TRAP-43 | 空正例平均精确率 | 显式边界验证与可定位回执 | `src/aquaroster/cistern_backtest/service.py` | `tests/test_cistern_backtest.py::test_class_prior_never_explodes` |
| TRAP-44 | 分布外警戒转人工 | 显式边界验证与可定位回执 | `src/aquaroster/track_signals/service.py` | `tests/test_track_signals.py::test_ood_can_veto_a_high_point_forecast` |
| TRAP-53 | 逐笔与批量推断一致 | 显式边界验证与可定位回执 | `src/aquaroster/water_forecast/service.py` | `tests/test_water_forecast.py::test_batch_and_singleton_agree` |
| TRAP-54 | 上游变化更新预览指纹 | 显式边界验证与可定位回执 | `src/aquaroster/tank_log/service.py` | `tests/test_tank_log.py::test_changed_input_rejects_old_preview` |
| TRAP-55 | 少低估但平均绝对误差变大的候选 | 显式边界验证与可定位回执 | `src/aquaroster/cistern_backtest/policy.py` | `tests/test_calibration_policy.py::test_candidate_with_fewer_underestimates_but_worse_mae_keeps_original` |
| TRAP-56 | 只变分区占比、区内偏差未变 | 显式边界验证与可定位回执 | `src/aquaroster/cistern_backtest/policy.py` | `tests/test_calibration_policy.py::test_composition_only_shift_keeps_every_area_on_the_original` |

## 对账与不变量规则

- 站点余水升数 = 已预留量 + 剩余量。
- 预览绑定输入数据、建模结果和容量参数。签发凭当前版本比较并返回可回放快照。
- 原始交付数量等于接收笔数和隔离笔数之和。
