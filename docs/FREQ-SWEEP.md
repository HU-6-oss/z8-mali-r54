# GPU 频率与原厂 GED 调频实测

环境：Z8 / PD2314，r54 模块（`ci_out21` / `16e5848`），`mtk_policy_enable=0`（原厂 GED 模式）。
工具：`tools/glstress.c` 的可调版本（`glstress`：参数 `secs on_ms off_ms iters`，控制占空比与 fragment shader 循环数），30ms 间隔采样 `/proc/gpufreqv2/gpufreq_status` 的 `GPU-REALOPP` / `STACK-REALOPP` `FmeterFreq`，同时 kprobe 抓 `ged_dvfs_run`、`ged_dvfs_policy`、`mtk_common_ged_dvfs_commit`、`gpufreq_commit`、`mtk_common_gpufreq_commit`、`ged_dvfs_gpu_clock_switch_notify`、`mtk_common_cal_gpu_utilization_ex`。

## gpufreq 表

- GPU 域 working/signed OPP：**6 档** — 950 / 880 / 800 / 610 / 430 / 350 MHz
- STACK 域 working/signed OPP：**42 档** — 950 → 219 MHz
- GED 提交 STACK 索引，固件按 `Fgpu >= 1.1 × Fstack` 推导 GPU 档位。

## 观测到的 GPU 实际频率（FmeterFreq）

| 负载（shader iters） | GPU FmeterFreq 采样 |
|---|---|
| 16（极轻） | 350（349984 / 350085） |
| 32 | 350、430（429914 / 430015）、610（609984） |
| 64 | 430、610、350 |
| 96 | 610（609984 / 610085）、430（429914 / 430015）、350 |
| 128 | 800（800007）、880（880039）、950（950015）、610、350 |
| 192 | 950、880、800、610 |
| 256 | 950、880、350 |
| 384 | 950、350、880、800 |
| 1024（重载） | 950（950015 / 949914）、350、880 |

占空比扫描（20ms 开 / 100ms 关 等）同样出现 350 / 610 / 800 / 880 / 950，空闲 `FmeterFreq=0`（GPU 下电）、STACK 219MHz。

结论：GPU 域 **6 档全部可达**（350 / 430 / 610 / 800 / 880 / 950），均来自原厂 GED 调频提交。

## 原厂 GED 调用链

- `ged_dvfs_gpu_clock_switch_notify`：每次 GPU 上电/下电调用，参数 `1`（GED_POWER_ON）/ `0`（GED_POWER_OFF）。
- `ged_dvfs_run`：每轮 3–4s 约 158–250 次（约 60Hz），同步进入 `ged_dvfs_policy`。
- `ged_dvfs_policy` 输入 `loading`：随负载从 0x40–0x5a（64–90）连续变化，不再恒 0。
- `mtk_common_ged_dvfs_commit`：提交的 STACK 索引覆盖多档（如 0x14–0x25、0x16–0x1f、0x0–0x12 等）。
- `gpufreq_commit`：idx 与观察到的 GPU 频率对应（idx 0x1c/0x1d → 610/430，idx 0xb → 880，idx 0x0 → 950）。
- PM resume 的 `mtk_common_gpufreq_commit` 不再固定提交 0（950），而是跟随 GED 最近提交档（如 mid80 场景大量恢复为 idx=5 及 0x29）。

## 历史遗留项状态

- 修复前：`GED_POWER_ON` 值错（传 2，原厂 5.10 ged 期望 1）→ GED 走“下电”分支、sw-vsync hrtimer 不启动 → `ged_dvfs_run` 0 次 → `gpu_loading` 恒 0 → PM resume 提交 `g_curFreqID=0` → 锁 950MHz。
- 修复后（`z8_ged_abi.h` 强制 `GED_POWER_ON=1`，并在 `mali_kbase_config_mt6895.c` 引入）：上述整条链路均实测工作，全部 GPU 工作 OPP 可达。
