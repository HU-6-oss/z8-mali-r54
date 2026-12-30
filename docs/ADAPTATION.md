# Z8 适配改动记录

对应内核模块 CI 流水线：`HU-6-oss/mt6896-kernel-ci`（`.github/workflows/mali-r54-z8.yml`），最终 commit `16e5848`。

## 内核侧（r54p1 kbase 编译/适配）

- **legacy CFI**：为 `mtk_platform_common.c` 中的内核函数指针回调补本地 thunk；`INIT_DELAYED_WORK` 的 `delayed_work_timer_fn` 替换为模块内 thunk；`mali_kbase_pm_*`/mgm/prot_alloc 补页对齐 `__cfi_check` stub。
- **protected memory allocator DT 属性**：Z8 DT 使用下划线名 `protected_reserve_size` / `gpr_id` / `gpr_offset` / `gmpu_table_size`。
- **GMC 野节点**：rmmod 原厂 r38 后 `/sys/gmc` 仍残留，vivo pivot 线程访问会 panic；`post-fs-data.sh` 用 tmpfs 遮盖 `/sys/gmc`。
- **DVFS（策略模式修复）**：`mtk_stack_idx_for_gpu` 按 `Fgpu >= 1.1*Fstack` 约束选 STACK 档；利用率计数器冻结保护；同档位 IPI 节流；空闲回落；PM 上下电用策略实际提交的 STACK 档恢复（`mtk_dvfs_get_last_policy_idx`）。
- **devfreq**：补 `CONFIG_MALI_DEVFREQ` / `CONFIG_MALI_MTK_DEVFREQ_GOVERNOR` / `CONFIG_MALI_MTK_DEVFREQ_THERMAL` 与 Kbuild 的 `-DCONFIG_MALI_MTK_DEVFREQ_GOVERNOR`；去掉无时钟时的 `-ENODEV`；`kbase_devfreq_init` 调用 `mtk_devfreq_governor_update_profile()`（`polling_ms=0` + MTK 回调），`devfreq_add_device(..., "dummy")`，与原厂 r38 形态一致。
- **GED ABI**：Z8 原厂 `ged.ko`(5.10) 的 `GED_POWER_ON` 实际值为 1（`ged_dvfs_gpu_clock_switch_notify` 查参数 bit0），而树里的 GED 头枚举为 OFF/SLEEP/ON（ON=2）。通过 `z8_ged_abi.h` 强制 `GED_POWER_OFF=0 / GED_POWER_ON=1 / GED_SLEEP=2`，并在 `mali_kbase_config_mt6895.c` 引入；否则上电通知会被 GED 当作下电路径，sw-vsync hrtimer 不启动、`ged_dvfs_run` 永不运行、loading 恒 0、再叠加 PM resume 提交 `g_curFreqID=0` 导致锁 950MHz。
- 原厂 Z8 的 950MHz 是固件原生档位，无需固件补丁。

## 用户态

- `libged.so` shim：r54 `libGLES_mali.so` 依赖 K60E `libged` 独有的 `ged_fr_swd_bind_queue/unbind_queue/frame_destroy/mark_frame`；shim 导出空桩并 `DT_NEEDED libgdo.so`（Z8 原厂 `libged.so` 等长改 SONAME）。
- `sepolicy.rule`：放行 app/surfaceflinger/bootanim/gpu_device 等读取 `ro.vendor.arm.*`（`vendor_default_prop`）。

## 软件源与致谢

- 内核模块源码基线：`xaga` r54p1 + `data/a16w-src` + `data/k60e-mali` 覆盖层
- 用户态 blobs / firmware：`LLWSS1/k60E-VK1.3`（r54p1）
- 模块打包：`tools/build_z8_module.py`
