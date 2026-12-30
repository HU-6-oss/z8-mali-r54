#!/system/bin/sh
D=/sys/class/devfreq/13000000.mali
echo "exists=$([ -d $D ] && echo yes || echo no)"
for a in governor polling_interval cur_freq min_freq max_freq available_frequencies trans_stat; do
  echo "--- $a"
  cat "$D/$a" 2>&1 | head -5
done
echo "--- entries"
ls "$D" | tr '\n' ' '
echo
echo "--- mali dmesg devfreq"
dmesg | grep -iE "devfreq|governor|mtk_devfreq|Fail to add|Continuing without" | tail -30
echo "--- params"
grep -iE "policy_enable|mtk_" /sys/module/mali_kbase_mt6895/parameters/* 2>/dev/null | head -5
cat /sys/module/mali_kbase_mt6895/parameters/mtk_policy_enable 2>/dev/null
