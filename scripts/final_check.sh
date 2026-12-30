#!/system/bin/sh
echo "== uptime / boot"
uptime
getprop sys.boot_completed
echo "== module.prop"
cat /data/adb/modules/r54z8/module.prop
echo "== disable flag?"
ls /data/adb/modules/r54z8/disable 2>&1
echo "== devfreq"
D=/sys/class/devfreq/13000000.mali
echo "governor=$(cat $D/governor) polling=$(cat $D/polling_interval) cur=$(cat $D/cur_freq) min=$(cat $D/min_freq) max=$(cat $D/max_freq)"
echo "== gmc mask"
ls /sys/gmc 2>&1 | head -2
echo "== policy param"
cat /sys/module/mali_kbase_mt6895/parameters/mtk_policy_enable
echo "== modules"
lsmod | grep -E "mali_kbase_mt6895|mali_mgm|mali_prot_alloc|ged "
echo "== dmesg error scan"
dmesg | grep -iE "CFI|panic|BUG|oops|Call trace|Firmware initialization failed|Failed to add|Continuing without devfreq" | tail -10
echo "== last dmesg mali"
dmesg | grep -iE "mali 13000000|mtk-gpufreq|GDBG" | tail -12
