#!/usr/bin/env python3
"""Build the Mali r54p1 GPU stack module for iQOO Z8 (PD2314, MT6896).

Inputs:
  - k60e-mt6896 repo (r54 kernel modules + r54 userspace blobs + K60E file set)
  - Z8 stock modules (CRC baseline of the running 5.10.246 kernel)

Outputs:
  - build/r54z8/            unpacked KernelSU module
  - r54_z8.zip              installable zip (module.prop at zip root)
"""
import glob
import json
import os
import shutil
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, 'repo')
Z8STOCK = os.path.join(HERE, 'z8stock')
BUILD = os.path.join(HERE, 'build')
MOD = os.path.join(BUILD, 'r54z8')
OUTZIP = os.path.join(HERE, 'r54_z8.zip')

VERMAGIC = ('5.10.246-android12-9-gcfd3430d0090-dirty '
            'SMP preempt mod_unload modversions vivo aarch64')


def elf_sections(d):
    assert d[:4] == b'\x7fELF' and d[4] == 2
    e_shoff, = struct.unpack_from('<Q', d, 0x28)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHH', d, 0x3a)
    shs = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        vals = struct.unpack_from('<IIQQQQIIQQ', d, off)
        shs.append(dict(hdr=off, name=vals[0], type=vals[1], flags=vals[2],
                        addr=vals[3], off=vals[4], size=vals[5],
                        link=vals[6], info=vals[7], align=vals[8], entsize=vals[9]))
    strsec = shs[e_shstrndx]
    names = d[strsec['off']:strsec['off'] + strsec['size']]
    for s in shs:
        s['sname'] = names[s['name']:].split(b'\0')[0].decode('utf-8', 'replace')
    return shs


def read_versions(d):
    sec = [s for s in elf_sections(d) if s['sname'] == '__versions'][0]
    out = []
    for i in range(sec['size'] // 64):
        o = sec['off'] + i * 64
        crc, = struct.unpack_from('<Q', d, o)
        name = d[o + 8:o + 64].split(b'\0')[0].decode('utf-8', 'replace')
        out.append((crc & 0xffffffff, name))
    return out


def read_vermagic(d):
    sec = [s for s in elf_sections(d) if s['sname'] == '.modinfo'][0]
    for kv in d[sec['off']:sec['off'] + sec['size']].split(b'\0'):
        if kv.startswith(b'vermagic='):
            return kv.split(b'=', 1)[1].decode()
    return ''


def patch_ko(src, dst, crc_table):
    """Retarget a .ko to the Z8 kernel: replace CRCs, drop unknown entries,
    append a .modinfo copy carrying Z8's vermagic."""
    d = bytearray(open(src, 'rb').read())
    secs = elf_sections(d)
    vsec = next(s for s in secs if s['sname'] == '__versions')
    entries = read_versions(d)
    kept = bytearray()
    changed, same, dropped = [], 0, []
    for old_crc, name in entries:
        if name not in crc_table:
            dropped.append(name)
            continue
        want = crc_table[name]
        if want == old_crc:
            same += 1
        else:
            changed.append((name, old_crc, want))
        kept += struct.pack('<Q56s', want, name.encode()[:55])

    off, old_size = vsec['off'], vsec['size']
    n_kept = len(kept) // 64
    assert len(kept) == n_kept * 64
    d[off:off + len(kept)] = kept
    struct.pack_into('<Q', d, vsec['hdr'] + 0x20, len(kept))

    # append a fresh .modinfo at EOF and point the section header at it
    misec = next(s for s in secs if s['sname'] == '.modinfo')
    strings = d[misec['off']:misec['off'] + misec['size']].split(b'\0')
    keep = [x for x in strings if x and not x.startswith(b'vermagic=')]
    fresh = b''.join(x + b'\0' for x in keep) + b'vermagic=' + VERMAGIC.encode() + b'\0'
    fresh += b'\0' * ((8 - len(fresh) % 8) % 8)
    at = (len(d) + 7) & ~7
    d.extend(b'\0' * (at - len(d)))
    d.extend(fresh)
    struct.pack_into('<Q', d, misec['hdr'] + 0x18, at)
    struct.pack_into('<Q', d, misec['hdr'] + 0x20, len(fresh))

    out = bytes(d)
    assert read_vermagic(out) == VERMAGIC, 'vermagic patch failed'
    got = {name: crc for crc, name in read_versions(out)}
    for name, crc in got.items():
        assert crc == crc_table[name], name
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(out)
    return dict(total=len(entries), kept=n_kept, same=same,
                changed=len(changed), dropped=dropped, size=len(out))


def build_crc_table():
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    from modinfo_crc import summarize
    table, conflicts = {}, []
    for p in sorted(glob.glob(os.path.join(Z8STOCK, 'allmodules', '*.ko'))):
        try:
            ver = summarize(p)['versions']
        except Exception:
            continue
        for sym, crc in ver.items():
            if sym in table and table[sym] != crc:
                conflicts.append((sym, table[sym], crc, os.path.basename(p)))
            else:
                table[sym] = crc
    if conflicts:
        print('CRC conflicts:', conflicts[:10])
        raise SystemExit('conflicting stock CRCs')
    return table


def write_text(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.chmod(path, mode)


POST_FS_DATA = r'''#!/system/bin/sh
# Mali r54p1 GPU stack for iQOO Z8 (PD2314 / MT6896 / kernel 5.10.246)
# r54 kbase/mgm/prot_alloc hot-swap; stock ged/gpueb/gpufreq stay loaded.
MODDIR=${0%/*}
case "$MODDIR" in
  /*) ;;
  *) MODDIR=$(cd "$MODDIR" && pwd) ;;
esac
LOG=/data/local/tmp/r54_z8.log
exec >>"$LOG" 2>&1
echo "===== $(date) r54_z8 start ====="
echo "[INFO] moddir=$MODDIR kernel=$(uname -r)"

V="$MODDIR/system/vendor"
HAL=u:object_r:same_process_hal_file:s0
VF=u:object_r:vendor_file:s0
VC=u:object_r:vendor_configs_file:s0

# ---- label payload before hybrid_mount overlays it ----
# directories matter as much as files: hybrid_mount carries the module dir's
# context onto the overlay, and a dir labelled adb_data_file blocks all search.
chcon $VF  "$V" "$V/lib64" "$V/firmware" "$V/lib64/mt6895" 2>/dev/null
chcon $HAL "$V/lib64/egl" "$V/lib64/egl/mt6895" 2>/dev/null
chcon $VC  "$V/etc" "$V/etc/permissions" 2>/dev/null
chcon $HAL "$V/lib64/egl"/*.so "$V/lib64/egl/mt6895"/*.so 2>/dev/null
chcon $HAL "$V/lib64/libged.so" "$V/lib64/libgpud.so" "$V/lib64/libmtk_mali_user.so" \
           "$V/lib64/libc++.so" 2>/dev/null
chcon $HAL "$V/lib64/android.hardware.graphics.common-V6-ndk.so" \
           "$V/lib64/android.hardware.graphics.allocator-V2-ndk.so" \
           "$V/lib64/android.hardware.common-V2-ndk.so" 2>/dev/null
chcon $HAL "$V/lib64/mt6895"/*.so "$V/firmware/mali_csffw.bin" 2>/dev/null
chcon $VF  "$V/firmware/mali_csffw_reload.bin" 2>/dev/null
chcon $VC  "$V/etc/mali_platform.config" "$V/etc/permissions"/*.xml 2>/dev/null

# ---- firmware must be r54 (UK 1.38) before kbase probes ----
bind_pair() {
  src=$1; dst=$2
  [ -f "$src" ] || { echo "[WARN] no payload $src"; return; }
  [ -e "$dst" ] || { echo "[WARN] no target $dst"; return; }
  mount --bind "$src" "$dst" 2>/dev/null && echo "[ OK ] bind $dst" || echo "[WARN] bind failed: $dst"
}
bind_pair "$V/firmware/mali_csffw.bin"        /vendor/firmware/mali_csffw.bin
bind_pair "$V/firmware/mali_csffw_reload.bin" /vendor/firmware/mali_csffw_reload.bin

# ---- kernel: stock r38 -> r54 (roll back the module on rmmod failure) ----
STOCK="mali_kbase_mt6895_r38 mali_mgm_mt6895_r38 mali_prot_alloc_mt6895_r38"
for n in $STOCK; do
  i=0
  while [ $i -lt 10 ]; do
    [ -d "/sys/module/$n" ] || break
    rmmod "$n" 2>/dev/null
    [ -d "/sys/module/$n" ] || break
    sleep 1; i=$((i+1))
  done
  [ -d "/sys/module/$n" ] && echo "[WARN] still loaded: $n"
done
echo "[INFO] after rmmod: $(cat /proc/modules | grep -E '^(mali|ged|gpueb)' | cut -d' ' -f1 | tr '\n' ' ')"
# stock r38 kbase creates /sys/gmc/gmc0 (vivo GMC) and leaves the kobjects behind
# on unload; stale -> NULL deref panic when system_server's vivo pivot threads
# write /sys/gmc/gmc0/compress. Hide the directory with an empty tmpfs.
if [ -d /sys/gmc ]; then
  mount -t tmpfs -o mode=755,size=4k tmpfs /sys/gmc && echo "[ OK ] shadow /sys/gmc" || echo "[WARN] shadow /sys/gmc failed"
fi

LOAD_OK=1
for f in mali_prot_alloc_mt6895 mali_mgm_mt6895 mali_kbase_mt6895; do
  if [ -f "$MODDIR/ko/$f.ko" ]; then
    if ! insmod "$MODDIR/ko/$f.ko"; then
      echo "[ERR] insmod $f failed"
      LOAD_OK=0
    else
      echo "[ OK ] insmod $f"
    fi
  else
    echo "[ERR] missing $MODDIR/ko/$f.ko"
    LOAD_OK=0
  fi
done

i=0
while [ $i -lt 8 ]; do [ -e /dev/mali0 ] && break; sleep 1; i=$((i+1)); done
ID=$(od -An -tx1 /sys/module/mali_kbase_mt6895/notes/.note.gnu.build-id 2>/dev/null | tr -d ' \n')
echo "[INFO] kbase build-id: $ID (waited ${i}s) load_ok=$LOAD_OK"
case "$ID" in
  *e5d2c0640b760100d26d6bd5d98d37c8ae442881*) echo "[ OK ] r54 kbase loaded" ;;
  *) echo "[WARN] kbase build-id mismatch" ;;
esac
echo "[INFO] modules: $(cat /proc/modules | grep -E '^(mali|ged|gpueb|mtk_gpufreq)' | cut -d' ' -f1 | tr '\n' ' ')"
echo "[INFO] mali0: $(ls -l /dev/mali* 2>/dev/null | tr '\n' ' ')"
if [ "$LOAD_OK" != 1 ]; then
  echo "[ERR] GPU kernel half is NOT r54; leaving a marker"
  touch "$MODDIR/load_failed"
fi

# ---- kbase in-driver DVFS policy (原厂 GED 模式活跃锁 950，默认关) ----
# kbase TEST API param; 关闭内置 MTK 策略，频率交回原厂 GED (FB_DVFS)
if [ -f /sys/module/mali_kbase_mt6895/parameters/mtk_policy_enable ]; then
  echo 0 > /sys/module/mali_kbase_mt6895/parameters/mtk_policy_enable && \
    echo "[ OK ] mtk_policy_enable=0 (stock GED DVFS + devfreq)"
fi

# ---- SELinux: let app/SF read ro.vendor.arm.* / vendor.mali.* ----
if [ -x /data/adb/ksud ]; then
  /data/adb/ksud sepolicy apply "$MODDIR/sepolicy.rule" 2>&1 | sed 's/^/[sepolicy] /'
fi

# ---- Vulkan HWUI + EGL/gralloc props ----
RP=/data/adb/ksu/bin/resetprop
[ -x "$RP" ] || RP=$(command -v resetprop 2>/dev/null)
if [ -n "$RP" ] && [ -f "$MODDIR/system.prop" ]; then
  n=0
  while IFS='=' read -r k v; do
    case "$k" in ""|"#"*) continue ;; esac
    "$RP" -n "$k" "$v" 2>/dev/null && n=$((n+1))
  done < "$MODDIR/system.prop"
  "$RP" -n ro.hwui.use_vulkan true 2>/dev/null
  "$RP" -n debug.hwui.renderer skiavk 2>/dev/null
  echo "[INFO] props applied: $n"
else
  echo "[WARN] resetprop/system.prop unavailable"
fi
echo "[INFO] egl props=$(getprop | grep -c arm.egl.configs) gralloc props=$(getprop | grep -c arm.gralloc)"
echo "[INFO] firmware: $(md5sum /vendor/firmware/mali_csffw.bin /vendor/firmware/mali_csffw_reload.bin 2>/dev/null | tr '\n' ' ')"
echo "===== r54_z8 done ====="
'''

BOOT_COMPLETED = r'''#!/system/bin/sh
MODDIR=${0%/*}
LOG=/data/local/tmp/r54_z8.log
{
  echo "===== $(date) r54_z8 boot-completed ====="
  echo "[INFO] boot_completed=$(getprop sys.boot_completed)"
  echo "[INFO] gl: $(dumpsys SurfaceFlinger 2>/dev/null | grep -m1 '^GLES:')"
  echo "[INFO] kbase build-id: $(od -An -tx1 /sys/module/mali_kbase_mt6895/notes/.note.gnu.build-id 2>/dev/null | tr -d ' \n')"
  echo "[INFO] modules: $(cat /proc/modules | grep -E '^(mali|ged|gpueb|mtk_gpufreq)' | cut -d' ' -f1 | tr '\n' ' ')"
  echo "[INFO] pipeline: $(dumpsys gfxinfo com.android.systemui 2>/dev/null | grep -m1 Pipeline)"
  echo "[INFO] egl props=$(getprop | grep -c arm.egl.configs) gralloc props=$(getprop | grep -c arm.gralloc)"
  echo "[INFO] ksu mounted: $(mount | grep 'KSU on /vendor' | tr '\n' ' ')"
  echo "[INFO] vendor libs: $(ls -lZ /vendor/lib64/libc++.so /vendor/lib64/egl/mt6895/libGLES_mali.so /vendor/firmware/mali_csffw.bin 2>&1 | tr '\n' ' ')"
  echo "===== boot-completed done ====="
} >>"$LOG" 2>&1
'''

MODULE_PROP = '''id=r54z8
name=Mali r54p1 for iQOO Z8 (PD2314 / MT6896)
version=v1.0-z8
versionCode=1
author=清茶萝卜
description=r54p1 GPU stack for iQOO Z8 (kernel 5.10.246): r54 kbase/mgm/prot_alloc (CRC+vermagic retargeted) + r54 userspace/firmware via KernelSU
'''

INSTALL_SH = r'''#!/system/bin/sh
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
'''

SEPOLICY = '''# r54p1 needs to read ro.vendor.arm.* (EGL configs / gralloc masks) and vendor.mali.*
# from app / SurfaceFlinger domains; they fall under vendor_default_prop.
allow appdomain vendor_default_prop file { read open getattr map }
allow appdomain vendor_mtk_gpu_prop file { read open getattr map }
allow surfaceflinger vendor_default_prop file { read open getattr map }
allow surfaceflinger vendor_mtk_gpu_prop file { read open getattr map }
allow bootanim vendor_default_prop file { read open getattr map }
allow gpu_device vendor_default_prop file { read open getattr map }
'''


def build_module(crc_table):
    if os.path.isdir(BUILD):
        shutil.rmtree(BUILD)
    os.makedirs(MOD)

    report = {}
    ko_dir = os.environ.get('KO_DIR')
    for src_name, dst_name in [
        ('mali_kbase_mt6895.ko', 'mali_kbase_mt6895.ko'),
        ('mali_mgm_mt6895.ko', 'mali_mgm_mt6895.ko'),
        ('mali_prot_alloc_mt6895.ko', 'mali_prot_alloc_mt6895.ko'),
    ]:
        dst = os.path.join(MOD, 'ko', dst_name)
        if ko_dir:
            src = os.path.join(ko_dir, src_name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(src, dst)
            report[src_name] = {'source': src, 'size': os.path.getsize(dst)}
            print(f'{src_name}: copied from {src} ({report[src_name]["size"]} bytes)')
            continue
        src = os.path.join(REPO, 'k60e', 'blobs', 'vendor_dlkm', src_name)
        report[src_name] = patch_ko(src, dst, crc_table)
        print(f'{src_name}: total={report[src_name]["total"]} kept={report[src_name]["kept"]} '
              f'same={report[src_name]["same"]} changed={report[src_name]["changed"]} '
              f'dropped={report[src_name]["dropped"]} size={report[src_name]["size"]}')

    write_text(os.path.join(MOD, 'module.prop'), MODULE_PROP)
    write_text(os.path.join(MOD, 'post-fs-data.sh'), POST_FS_DATA, 0o755)
    write_text(os.path.join(MOD, 'boot-completed.sh'), BOOT_COMPLETED, 0o755)
    write_text(os.path.join(MOD, 'sepolicy.rule'), SEPOLICY)
    shutil.copy(os.path.join(REPO, 'k60e', 'files', 'system.prop'),
                os.path.join(MOD, 'system.prop'))
    os.makedirs(os.path.join(MOD, 'system', 'vendor', 'etc', 'permissions'), exist_ok=True)
    shutil.copy(os.path.join(REPO, 'k60e', 'files', 'mali_platform.config'),
                os.path.join(MOD, 'system', 'vendor', 'etc', 'mali_platform.config'))
    for x in ('android.hardware.vulkan.version.xml', 'android.software.vulkan.deqp.level.xml'):
        shutil.copy(os.path.join(REPO, 'k60e', 'files', x),
                    os.path.join(MOD, 'system', 'vendor', 'etc', 'permissions', x))

    # firmware
    fw = os.path.join(REPO, 'k60e', 'firmware', 'mali_csffw.bin')
    os.makedirs(os.path.join(MOD, 'system', 'vendor', 'firmware'), exist_ok=True)
    for name in ('mali_csffw.bin', 'mali_csffw_reload.bin'):
        shutil.copy(fw, os.path.join(MOD, 'system', 'vendor', 'firmware', name))

    # r54 userspace from repo blobs/vendor (k60e file set)
    vendor_libs = [
        'lib64/egl/libGLES_meow.so', 'lib64/egl/libMEOW_gift.so', 'lib64/egl/libMEOW_trace.so',
        'lib64/egl/libMEOW_qt.so', 'lib64/egl/libMEOW_data.so', 'lib64/egl/libMEOW_mfrc_ext.so',
        'lib64/egl/mt6895/libGLES_mali.so', 'lib64/libgpud.so', 'lib64/libmtk_mali_user.so',
        'lib64/mt6895/arm.mali.platform-V2-ndk.so',
        'lib64/mt6895/libarm_mali_config_sysprops.so',
        'lib64/mt6895/libarm_gralloc_properties_sysprop.so',
        'lib64/mt6895/libarm_egl_properties_sysprop.so',
        'lib64/mt6895/arm.graphics-V5-ndk.so',
    ]
    for rel in vendor_libs:
        src = os.path.join(REPO, 'blobs', 'vendor', rel)
        dst = os.path.join(MOD, 'system', 'vendor', rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(src, dst)

    extra = ['libc++.so',
             'android.hardware.graphics.common-V6-ndk.so',
             'android.hardware.graphics.allocator-V2-ndk.so',
             'android.hardware.common-V2-ndk.so']
    for f in extra:
        src = os.path.join(REPO, 'k60e', 'blobs', 'vendor_extra', f)
        dst = os.path.join(MOD, 'system', 'vendor', 'lib64', f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(src, dst)

    # libged.so = shim exporting ged_fr_swd_* stubs, DT_NEEDED libgdo.so (stock Z8 libged
    # renamed) so GED KPI/DVFS talks to stock ged with matching ABI.
    for f in ('libged.so', 'libgdo.so'):
        src = os.path.join(HERE, 'shim', f)
        dst = os.path.join(MOD, 'system', 'vendor', 'lib64', f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy(src, dst)

    write_text(os.path.join(BUILD, 'install_z8.sh'), INSTALL_SH, 0o755)

    # zip with module.prop at zip root (KernelSU module format)
    if os.path.exists(OUTZIP):
        os.remove(OUTZIP)
    with zipfile.ZipFile(OUTZIP, 'w', zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, files in os.walk(MOD):
            for fn in sorted(files):
                p = os.path.join(root, fn)
                rel = os.path.relpath(p, MOD).replace(os.sep, '/')
                zi = zipfile.ZipInfo(rel, date_time=(2026, 12, 29, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                mode = 0o755 if rel.endswith('.sh') else 0o644
                zi.external_attr = (mode & 0xFFFF) << 16
                z.writestr(zi, open(p, 'rb').read())
    print('zip:', OUTZIP, os.path.getsize(OUTZIP))
    return report


if __name__ == '__main__':
    table = build_crc_table()
    print('Z8 CRC table symbols:', len(table))
    rep = build_module(table)
    json.dump(rep, open(os.path.join(BUILD, 'patch_report.json'), 'w'), indent=1)
