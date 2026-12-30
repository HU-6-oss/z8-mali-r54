# z8-mali-r54 — iQOO Z8 (PD2314 / MT6896) Mali r54p1 GPU 栈移植

把 MediaTek Mali-G610 (MT6896) 的 GPU 驱动栈从原厂 r38p1 换成 **r54p1-11eac0**（内核 `mali_kbase`/`mali_mgm`/`mali_prot_alloc` + 用户态 GLES/Vulkan + 固件 UK 1.38），在 iQOO Z8（PD2314 / V2314A）的 OriginOS 5 / Android 15 上通过 KernelSU 模块部署。

模块 ID：`r54z8`，作者：**清茶萝卜**

## 支持版本（强绑定）

- 机型：**iQOO Z8 / PD2314（V2314A，MT6896 / 天玑 8200）**
- 系统：`PD2314C_A_15.2.19.1.W10`（OriginOS 5，Android 15，fingerprint `vivo/PD2314/PD2314:15/AP3A.240905.015.A2/compiler261026170753`）
- 内核：`5.10.246-android12-9-gcfd3430d0090-dirty`
- 环境：BL 解锁 + **KernelSU**（需要 `hybrid_mount` 元模块做 `/vendor` overlay）

r54 三个内核模块用该版本内核的 kheaders 编译、vermagic 与符号 CRC 重定向到该内核；系统升级导致内核构建号/符号变化时不能直接刷旧包，需重跑 CI（见下）。

## 安装

下载 Release 里的 `r54_z8.zip`，在已 root 的机器上：

```bash
adb push r54_z8.zip /data/local/tmp/r54_z8.zip
adb push scripts/install_z8.sh /data/local/tmp/install_z8.sh
adb shell su -c 'sh /data/local/tmp/install_z8.sh /data/local/tmp/r54_z8.zip && sync && reboot'
```

模块安装到 `/data/adb/modules/r54z8`。卸载/回原厂：删除该目录并重启（或 `touch /data/adb/modules/r54z8/disable` 后重启，用于 bootloop 恢复）。

## 模块内容

- r54p1 内核模块：`mali_kbase_mt6895` / `mali_mgm` / `mali_prot_alloc`（CFI 兼容、CRC/vermagic 对齐 Z8 内核）
- r54p1 用户态：`libGLES_mali.so`、MEOW（`libGLES_meow.so` 及插件）、`libgpud.so`、`libmtk_mali_user.so`、Vulkan 驱动、配套 NDK 库与 `libc++.so`
- 固件：Mali CSF `UK 1.38`（`mali_csffw.bin` + `mali_csffw_reload.bin`）
- `libged.so` shim（提供 r54 需要的 `ged_fr_swd_*` 符号）+ 改名为 `libgdo.so` 的 Z8 原厂 `libged`
- 保留 Z8 原厂 `ged.ko` / `gpueb.ko` / `mtk_gpufreq*`，GED 调频由此原生工作
- `sepolicy.rule`（放行应用/SurfaceFlinger 读 `ro.vendor.arm.*`）、`system.prop`（r54 EGL/gralloc 属性）、`mali_platform.config`

## 已验证

- GLES：`OpenGL ES 3.2 v1.r54p1-11eac0`
- Vulkan：`v1.r54p1-11eac0`（`cmd gpu vkjson` 正常）
- 原厂 GED 调频闭环：轻载 350MHz / STACK 219MHz，重载 950MHz（含 800/880/610/430 过渡），空闲 219MHz / 下电；GED `sw-vsync` 路径 `ged_dvfs_run` 60Hz 运行
- GPU 域全部 6 个可用频率（350 / 430 / 610 / 800 / 880 / 950 MHz）均通过原厂 GED 调频实际出现（分级负载扫描 FmeterFreq 实测，详见 `docs/FREQ-SWEEP.md`）；GED 提交的 STACK 档位覆盖多档中间值，PM resume 跟随 GED 最近提交档而非固定 950
- `devfreq`：`/sys/class/devfreq/13000000.mali`，`governor=dummy`、`polling_interval=0`、219–950MHz 42 档（与原厂 r38 形态一致）
- `/proc/mtk_mali/gpu_memory`、`/proc/mtk_mali/gpu_utilization` 可读
- `ro.vendor.arm.*` 非 root 可读；无 CFI/panic/oops；`/sys/gmc` 由 tmpfs 遮盖

## 已知 / 未完全验证

- **HDR 显示**：已确认该机本身不支持酷安 HDR 测试。原厂 r38（禁用模块）实测同样提示「不支持」、全白框、`HDR/SDR比率 1.0`，`dumpsys display` 显示 `hdrSdrRatio not_available`；面板/HWC 只上报 HDR 解码类型（HDR10/HDR10+/HLG），`maxLuminance=500=maxAverageLuminance`，没有 HDR 显示亮度余量。属机器/ROM 限制，与模块无关。
- GED 提交的 STACK 索引覆盖多档中间值，6 个 GPU 工作 OPP 已全部实测到达；长时间稳定性、热节流触发、整局游戏、微信相机等未做专项老化验收

## 构建与 CI

内核模块由 `HU-6-oss/mt6896-kernel-ci` 的 `mali-r54-z8` workflow 构建（`xaga` r54p1 源码基线 + Z8 kheaders + K60E/a16w 适配源码覆盖层 + CRC 重定向），产物为 `out_ko/`。
打包成 KernelSU 模块使用 `tools/build_z8_module.py`（需要 K60E blobs/`z8stock`/`z8kheaders` 等外部输入，不在本仓库内）。

## 致谢

- [BkaNeko/mali-r54-port](https://github.com/BkaNeko/mali-r54-port)（r54p1 移植方法与 DVFS 修复）
- [LLWSS1/k60E-VK1.3](https://github.com/LLWSS1/k60E-VK1.3)（K60E r54 组件与 blobs）
- [oppo-source/android_kernel_modules_oppo_mt6896](https://github.com/oppo-source/android_kernel_modules_oppo_mt6896)
