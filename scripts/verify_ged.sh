#!/system/bin/sh
T=/sys/kernel/tracing
cd $T || exit 1
echo 0 > tracing_on; echo 0 > events/enable 2>/dev/null
for e in run swk chk cal gc gfc mp fbg clk pol; do echo "-:$e" >> kprobe_events 2>/dev/null; done
echo 'p:run ged_dvfs_run ts=%x0 a1=%x1 w2=%x2 w3=%x3' >> kprobe_events
echo 'p:swk ged_notify_sw_sync_work_handle' >> kprobe_events
echo 'p:chk ged_sw_vsync_check_cb' >> kprobe_events
echo 'p:cal mtk_common_cal_gpu_utilization_ex lp=+0(%x0):u32 bp=+0(%x1):u32 ip=+0(%x2):u32' >> kprobe_events
echo 'p:gc mtk_common_ged_dvfs_commit id=%x0 ctype=%x1' >> kprobe_events
echo 'p:gfc gpufreq_commit tgt=%x0 idx=%x1' >> kprobe_events
echo 'p:mp mtk_common_gpufreq_commit opp=%x0' >> kprobe_events
echo 'p:fbg ged_dvfs_fb_gpu_dvfs a0=%x0 a1=%x1 a2=%x2 a3=%x3' >> kprobe_events
echo 'p:clk ged_dvfs_gpu_clock_switch_notify arg=%x0' >> kprobe_events
echo 'p:pol ged_dvfs_policy loading=%x0' >> kprobe_events
echo "kprobe_rc=$?"
for e in run swk chk cal gc gfc mp fbg clk pol; do echo 1 > events/kprobes/$e/enable 2>/dev/null || echo "enable $e failed"; done
echo 1 > tracing_on
input keyevent KEYCODE_WAKEUP
sleep 0.5
am start -a android.media.action.STILL_IMAGE_CAMERA >/dev/null 2>&1
sleep 3
i=0
while [ $i -lt 40 ]; do
  L=$(cat /sys/module/ged/parameters/gpu_loading 2>/dev/null)
  I=$(cat /sys/module/ged/parameters/gpu_idle 2>/dev/null)
  F=$(grep -a 'GPU-REALOPP' /proc/gpufreqv2/gpufreq_status 2>/dev/null | head -1 | sed 's/.*FmeterFreq: \([0-9]*\).*/\1/')
  S=$(grep -a 'STACK-REALOPP' /proc/gpufreqv2/gpufreq_status 2>/dev/null | head -1 | sed 's/.*FmeterFreq: \([0-9]*\).*/\1/')
  echo "s$i load=$L idle=$I fm=$F stack=$S"
  if [ $((i % 6)) -eq 1 ]; then input swipe 500 1500 500 500 80; fi
  if [ $((i % 6)) -eq 4 ]; then input swipe 500 500 500 1500 80; fi
  i=$((i+1))
  sleep 0.1
done
input keyevent 4
sleep 1
echo 0 > tracing_on
for e in run swk chk cal gc gfc mp fbg clk pol; do echo "$e=$(grep -ac " $e:" trace)"; done
echo "--- run"
grep -a ' run:' trace | tail -3
echo "--- gc ids"
grep -a ' gc:' trace | awk '{for(i=1;i<=NF;i++) if($i ~ /^id=/) print $i}' | sort | uniq -c | sort -rn | head -15
echo "--- gc last"
grep -a ' gc:' trace | tail -8
echo "--- clk"
grep -a ' clk:' trace | awk '{print $NF}' | sort | uniq -c | head
echo "--- mp opp"
grep -a ' mp:' trace | awk '{print $NF}' | sort | uniq -c | head
echo "--- gfc idx"
grep -a ' gfc:' trace | awk '{print $NF}' | sort | uniq -c | sort -rn | head -15
echo "--- cal last"
grep -a ' cal:' trace | tail -5
echo "--- pol last"
grep -a ' pol:' trace | tail -5
echo "--- params"
cat /sys/module/ged/parameters/gpu_loading /sys/module/ged/parameters/gpu_idle
grep -a 'GPU-REALOPP\|STACK-REALOPP\|GPU-OPP\|STACK-OPP' /proc/gpufreqv2/gpufreq_status
