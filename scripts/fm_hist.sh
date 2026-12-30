#!/system/bin/sh
# sample FmeterFreq at 40ms during UI load; print histogram
input keyevent KEYCODE_WAKEUP
sleep 0.3
am start -a android.media.action.STILL_IMAGE_CAMERA >/dev/null 2>&1
sleep 2
N=0
: > /data/local/tmp/fm_hist.txt
while [ $N -lt 80 ]; do
  F=$(grep -a 'GPU-REALOPP' /proc/gpufreqv2/gpufreq_status 2>/dev/null | head -1 | sed 's/.*FmeterFreq: \([0-9]*\).*/\1/')
  S=$(grep -a 'STACK-REALOPP' /proc/gpufreqv2/gpufreq_status 2>/dev/null | head -1 | sed 's/.*FmeterFreq: \([0-9]*\).*/\1/')
  echo "$F $S" >> /data/local/tmp/fm_hist.txt
  if [ $((N % 5)) -eq 0 ]; then input swipe 500 1500 500 600 60; fi
  if [ $((N % 5)) -eq 2 ]; then input swipe 500 600 500 1500 60; fi
  N=$((N+1))
  sleep 0.04
done
input keyevent 4
echo "== GPU fm histogram"
awk '{print $1}' /data/local/tmp/fm_hist.txt | sort | uniq -c | sort -rn | head -15
echo "== STACK fm histogram"
awk '{print $2}' /data/local/tmp/fm_hist.txt | sort | uniq -c | sort -rn | head -15
echo "== loading/idle"
cat /sys/module/ged/parameters/gpu_loading; cat /sys/module/ged/parameters/gpu_idle
