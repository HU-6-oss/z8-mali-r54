#!/system/bin/sh
# Device-side install for the r54z8 KernelSU module.
#   sh install_z8.sh /data/local/tmp/r54_z8.zip
set -e
ZIP="${1:-/data/local/tmp/r54_z8.zip}"
D=/data/adb/modules/r54z8

[ -f "$ZIP" ] || { echo "missing $ZIP"; exit 1; }

rm -rf "$D"
mkdir -p "$D"
unzip -q -o "$ZIP" -d "$D"
chown -R 0:0 "$D"
find "$D" -type d -exec chmod 0755 {} \;
find "$D" -type f -exec chmod 0644 {} \;
chmod 0755 "$D/post-fs-data.sh" "$D/boot-completed.sh"

M="$D/system/vendor"
HAL=u:object_r:same_process_hal_file:s0
VF=u:object_r:vendor_file:s0
VC=u:object_r:vendor_configs_file:s0

chcon $VF  "$M" "$M/lib64" "$M/firmware" "$M/lib64/mt6895"
chcon $HAL "$M/lib64/egl" "$M/lib64/egl/mt6895"
chcon $VC  "$M/etc" "$M/etc/permissions"
chcon $HAL "$M/lib64/egl"/*.so "$M/lib64/egl/mt6895"/*.so
chcon $HAL "$M/lib64/libged.so" "$M/lib64/libgdo.so" "$M/lib64/libgpud.so" "$M/lib64/libmtk_mali_user.so" "$M/lib64/libc++.so"
chcon $HAL "$M/lib64/android.hardware.graphics.common-V6-ndk.so" \
           "$M/lib64/android.hardware.graphics.allocator-V2-ndk.so" \
           "$M/lib64/android.hardware.common-V2-ndk.so"
chcon $HAL "$M/lib64/mt6895"/*.so "$M/firmware/mali_csffw.bin"
chcon $VF  "$M/firmware/mali_csffw_reload.bin"
chcon $VC  "$M/etc/mali_platform.config" "$M/etc/permissions"/*.xml
chcon u:object_r:vendor_file:s0 "$D/ko"/*.ko 2>/dev/null || true
rm -f "$D/disable" "$D/skip_mount" "$D/load_failed"
echo "installed: $D"
