/**
 * Board environment probing for Ascend 310B.
 *
 * The probe is split in two so both halves are testable without a board:
 *
 * 1. `buildProbeScript()` emits a read-only shell script. Every command is a
 *    query (`npu-smi`, version files, `uname`, `python -c`) — it writes nothing,
 *    installs nothing, and needs no elevated privilege beyond reading the
 *    driver version file. This is the same command set the repository already
 *    uses in `collect_system_status.sh` and appendix 7.
 * 2. `parseProbeOutput()` turns that script's section-marked stdout into
 *    facts. The same parser consumes a saved file, so a user who has already
 *    collected a board snapshot never needs to run anything again.
 *
 * Every fact carries the section it came from, so a report can always be
 * traced back to raw board output.
 *
 * @module dsh-plugin-ascend310b-debug/probe
 */

import { environmentScript } from './env-probe.js';
export * from './parse-probe.js';

/**
 * The read-only probe script.
 *
 * Section markers are chosen so that a shell script, a saved text file, and a
 * pasted terminal transcript all parse identically. `npu-smi` location is
 * discovered through several candidate paths because a 310B image does not
 * always put it on the non-interactive `PATH`.
 */
export const PROBE_SCRIPT = `#!/bin/bash
# Ascend 310B read-only environment probe (no writes, no installs).
abs_section() { printf '===ABS_BEGIN:%s===\\n' "$1"; }
abs_end() { printf '===ABS_END:%s===\\n' "$1"; }
abs_run() { name="$1"; shift; abs_section "$name"; "$@" 2>&1 || true; abs_end "$name"; }

# CANN cannot be sourced inside a subshell with "set -e": the vendor script is
# not written for that and would abort the probe before the sourced checks run.
CANN_SET_ENV=""
for candidate in /usr/local/Ascend/ascend-toolkit/set_env.sh /usr/local/Ascend/ascend-toolkit/latest/set_env.sh /usr/local/Ascend/ascend-toolkit/8.0.0/set_env.sh "$HOME/Ascend/ascend-toolkit/set_env.sh"; do
  if [ -r "$candidate" ]; then CANN_SET_ENV="$candidate"; break; fi
done
CONDA_SH=""
for candidate in /usr/local/miniconda3/etc/profile.d/conda.sh /opt/miniconda3/etc/profile.d/conda.sh "$HOME/miniconda3/etc/profile.d/conda.sh" "$HOME/anaconda3/etc/profile.d/conda.sh"; do
  if [ -r "$candidate" ]; then CONDA_SH="$candidate"; break; fi
done
abs_source_cann() {
  if [ -z "$CANN_SET_ENV" ]; then echo "set_env.sh 未找到"; return 1; fi
  if [ -n "$CONDA_SH" ]; then . "$CONDA_SH" >/dev/null 2>&1 || true; conda activate base >/dev/null 2>&1 || true; fi
  # shellcheck disable=SC1090
  . "$CANN_SET_ENV" >/dev/null 2>&1 || return 1
  return 0
}
abs_find_atc() {
  command -v atc 2>/dev/null || true
  for candidate in /usr/local/Ascend/ascend-toolkit/latest/bin/atc /usr/local/Ascend/ascend-toolkit/8.0.0/aarch64-linux/bin/atc; do
    if [ -x "$candidate" ]; then printf '%s\\n' "$candidate"; return 0; fi
  done
  return 0
}
abs_atc_version() {
  ATC_BIN="$(abs_find_atc | head -n 1)"
  if [ -z "$ATC_BIN" ]; then echo "atc not on PATH (CANN set_env.sh 尚未 source)"; return 0; fi
  # "atc --version" refuses the flag on some CANN builds and prints a usage error;
  # in that case the executable is still evidence that ATC is installed.
  echo "path=$ATC_BIN"
  "$ATC_BIN" --version 2>&1 | head -n 5 || true
}

abs_section uname; uname -a 2>&1 || true; abs_end uname
abs_section arch; uname -m 2>&1 || true; abs_end arch
abs_section kernel; uname -r 2>&1 || true; abs_end kernel
abs_section os_release; test -r /etc/os-release && cat /etc/os-release || echo "MISSING /etc/os-release"; abs_end os_release
abs_section hostname; hostname 2>&1 || true; abs_end hostname
abs_section ip_address; hostname -I 2>/dev/null || true; abs_end ip_address
abs_section primary_ip; ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i <= NF; i++) if ($i == "src") { print $(i + 1); exit }}'; abs_end primary_ip
abs_section date; date --iso-8601=seconds 2>&1 || true; abs_end date
abs_section id; id 2>&1 || true; abs_end id

NPU_SMI="$(command -v npu-smi 2>/dev/null || true)"
if [ -z "$NPU_SMI" ]; then
  for candidate in /usr/local/sbin/npu-smi /usr/local/bin/npu-smi /usr/sbin/npu-smi /usr/bin/npu-smi /usr/local/Ascend/driver/tools/npu-smi; do
    if [ -x "$candidate" ]; then NPU_SMI="$candidate"; break; fi
  done
fi
abs_section npu_smi_path; if [ -n "$NPU_SMI" ]; then printf '%s\\n' "$NPU_SMI"; else echo "NOT_FOUND"; fi; abs_end npu_smi_path
abs_section npu_smi_version; if [ -n "$NPU_SMI" ]; then "$NPU_SMI" -v 2>&1 || true; else echo "NOT_FOUND"; fi; abs_end npu_smi_version
abs_section npu_smi_info; if [ -n "$NPU_SMI" ]; then "$NPU_SMI" info 2>&1 || true; else echo "NOT_FOUND"; fi; abs_end npu_smi_info
abs_section npu_smi_board; if [ -n "$NPU_SMI" ]; then "$NPU_SMI" info -t board -i 0 2>&1 || true; else echo "NOT_FOUND"; fi; abs_end npu_smi_board

abs_section os_sp; sed -n 's/^[[:space:]]*Version:[[:space:]]*//p' /proc/version 2>/dev/null || true; abs_end os_sp
abs_section dt_model; sed -n 's/^[[:space:]]*Model[[:space:]]*:[[:space:]]*//p; s/^[[:space:]]*Hardware[[:space:]]*:[[:space:]]*//p' /proc/device-tree/model 2>/dev/null || true; cat /proc/device-tree/model 2>/dev/null || true; abs_end dt_model

abs_section ascend_toolkit; readlink -f /usr/local/Ascend/ascend-toolkit/latest 2>/dev/null || echo "UNRESOLVED /usr/local/Ascend/ascend-toolkit/latest"; abs_end ascend_toolkit
abs_section ascend_driver; readlink -f /usr/local/Ascend/driver 2>/dev/null || echo "UNRESOLVED /usr/local/Ascend/driver"; abs_end ascend_driver

abs_section cann_version_cfg; cat /usr/local/Ascend/ascend-toolkit/latest/version.cfg 2>/dev/null || cat /usr/local/Ascend/ascend-toolkit/version.cfg 2>/dev/null || echo "NOT_FOUND"; abs_end cann_version_cfg
abs_section cann_version_info; for f in /usr/local/Ascend/ascend-toolkit/latest/compiler/version.info /usr/local/Ascend/ascend-toolkit/latest/version.info; do if [ -r "$f" ]; then echo "--- $f"; sed -n '1,40p' "$f"; fi; done 2>/dev/null; abs_end cann_version_info
abs_section driver_version_info; for f in /var/davinci/driver/version.info /usr/local/Ascend/driver/version.info /usr/local/Ascend/driver/version.cfg /etc/ascend_install.info; do if [ -r "$f" ]; then echo "--- $f"; sed -n '1,40p' "$f"; fi; done 2>/dev/null; abs_end driver_version_info

abs_section env; for v in ASCEND_HOME_PATH ASCEND_TOOLKIT_HOME ASCEND_AICPU_PATH ASCEND_OPP_PATH LD_LIBRARY_PATH PYTHONNOUSERSITE; do printf '%s=' "$v"; printenv "$v" 2>/dev/null || true; done; abs_end env
abs_section set_env; for f in /usr/local/Ascend/ascend-toolkit/set_env.sh /usr/local/Ascend/ascend-toolkit/latest/set_env.sh; do if [ -r "$f" ]; then echo "PRESENT $f"; fi; done; abs_end set_env
abs_section atc_version; abs_atc_version; abs_end atc_version

# A non-interactive SSH shell has not sourced CANN, so "import acl" and "atc"
# fail there for reasons that have nothing to do with the board. The same two
# checks therefore run again after sourcing set_env.sh + conda, and the report
# keeps both results so the difference stays visible.
abs_section atc_version_sourced
(abs_source_cann && abs_atc_version)
abs_end atc_version_sourced
abs_section acl_import_sourced
(
if abs_source_cann; then
  for p in python3 python; do
    if command -v "$p" >/dev/null 2>&1; then
      echo "executable=$("$p" -c 'import sys; print(sys.executable)' 2>&1)"
      "$p" -c "import acl; print('PyACL import: ok')" 2>&1 || true
      break
    fi
  done
fi
)
abs_end acl_import_sourced

abs_section python; for p in python3 python; do if command -v "$p" >/dev/null 2>&1; then "$p" -c "import sys; print('executable=' + sys.executable); print('version=' + sys.version.split()[0]); print('prefix=' + sys.prefix)" 2>&1; break; fi; done; abs_end python
abs_section acl_import; for p in python3 python; do if command -v "$p" >/dev/null 2>&1; then "$p" -c "import acl; print('PyACL import: ok')" 2>&1; break; fi; done 2>&1 || true; abs_end acl_import
abs_section conda; echo "CONDA_PREFIX=\${CONDA_PREFIX-}"; echo "CONDA_DEFAULT_ENV=\${CONDA_DEFAULT_ENV-}"; abs_end conda
abs_section ascend_env
${environmentScript('all', { context: true })}
abs_end ascend_env

abs_section storage_devices
if command -v lsblk >/dev/null 2>&1; then
  lsblk -b -P -o NAME,TYPE,SIZE,RO,RM,ROTA,MODEL,TRAN,FSTYPE,MOUNTPOINTS 2>&1 || \
    lsblk -b -P -o NAME,TYPE,SIZE,RO,RM,ROTA,MODEL,TRAN,FSTYPE,MOUNTPOINT 2>&1 || true
else
  echo "NOT_FOUND lsblk"
fi
abs_end storage_devices
abs_section storage_usage
if command -v df >/dev/null 2>&1; then df -PT -B1 2>&1 || true; else echo "NOT_FOUND df"; fi
abs_end storage_usage
abs_section storage_mmc
for disk in /sys/block/mmcblk*; do
  [ -e "$disk" ] || continue
  name=$(basename "$disk")
  type=$(cat "$disk/device/type" 2>/dev/null || true)
  name_text=$(cat "$disk/device/name" 2>/dev/null || true)
  echo "NAME=$name TYPE=$type DEVICE_NAME=$name_text"
done
abs_end storage_mmc
abs_section devices; ls -l /dev/davinci* /dev/devmm* /dev/hisi_hdc 2>/dev/null || echo "NOT_FOUND /dev/davinci*"; abs_end devices
abs_section sound_cards; cat /proc/asound/cards 2>/dev/null || echo "NOT_FOUND /proc/asound/cards"; abs_end sound_cards
abs_section audio_playback; if command -v aplay >/dev/null 2>&1; then aplay -l 2>&1; else echo "NOT_FOUND aplay"; fi; abs_end audio_playback
abs_section audio_capture; if command -v arecord >/dev/null 2>&1; then arecord -l 2>&1; else echo "NOT_FOUND arecord"; fi; abs_end audio_capture
abs_section audio_sinks; if command -v pactl >/dev/null 2>&1; then pactl list short sinks 2>&1 || true; else echo "NOT_FOUND pactl"; fi; abs_end audio_sinks
abs_section audio_sources; if command -v pactl >/dev/null 2>&1; then pactl list short sources 2>&1 || true; else echo "NOT_FOUND pactl"; fi; abs_end audio_sources
abs_section pulse_cards; if command -v pactl >/dev/null 2>&1; then pactl list short cards 2>&1 || true; else echo "NOT_FOUND pactl"; fi; abs_end pulse_cards
abs_section pulse_card_details; if command -v pactl >/dev/null 2>&1; then pactl list cards 2>&1 || true; else echo "NOT_FOUND pactl"; fi; abs_end pulse_card_details
abs_section bluetooth_controller; if command -v bluetoothctl >/dev/null 2>&1; then timeout 3 bluetoothctl show 2>&1 || true; else echo "NOT_FOUND bluetoothctl"; fi; abs_end bluetooth_controller
abs_section bluetooth_devices; if command -v bluetoothctl >/dev/null 2>&1; then bluetooth_devices="$(timeout 3 bluetoothctl devices 2>&1 || true)"; if printf '%s\n' "$bluetooth_devices" | grep -q '^Device '; then printf '%s\n' "$bluetooth_devices"; else echo "NO_PAIRED_DEVICES"; fi; else echo "NOT_FOUND bluetoothctl"; fi; abs_end bluetooth_devices
abs_section bluetooth_info; if command -v bluetoothctl >/dev/null 2>&1; then bluetooth_devices="$(timeout 3 bluetoothctl devices 2>/dev/null || true)"; if printf '%s\n' "$bluetooth_devices" | grep -q '^Device '; then printf '%s\n' "$bluetooth_devices" | while read -r _ mac _; do [ -n "$mac" ] && timeout 3 bluetoothctl info "$mac" 2>&1; done; else echo "NO_PAIRED_DEVICES"; fi; fi; abs_end bluetooth_info
abs_section usb_devices; if command -v lsusb >/dev/null 2>&1; then lsusb 2>&1; else echo "NOT_FOUND lsusb"; fi; abs_end usb_devices
abs_section video_devices; if command -v v4l2-ctl >/dev/null 2>&1; then v4l2-ctl --list-devices 2>&1; else echo "NOT_FOUND v4l2-ctl"; fi; for p in /dev/video*; do [ -e "$p" ] && ls -l "$p"; done 2>/dev/null || true; abs_end video_devices
abs_section video_details; if command -v v4l2-ctl >/dev/null 2>&1; then for p in /dev/video*; do [ -e "$p" ] || continue; echo "DEVICE=$p"; v4l2-ctl -d "$p" --info 2>&1 || true; done; else echo "NOT_FOUND v4l2-ctl"; fi; abs_end video_details
abs_section video_formats; if command -v v4l2-ctl >/dev/null 2>&1; then for p in /dev/video*; do [ -e "$p" ] || continue; echo "DEVICE=$p"; v4l2-ctl -d "$p" --list-formats-ext 2>&1 || true; done; else echo "NOT_FOUND v4l2-ctl"; fi; abs_end video_formats
abs_section mac; for p in /sys/class/net/*; do iface=$(basename "$p"); [ "$iface" = lo ] && continue; if [ -r "$p/address" ]; then printf '%s=' "$iface"; cat "$p/address" 2>/dev/null || true; fi; done; abs_end mac
abs_section machine_id; cat /etc/machine-id 2>/dev/null || echo "NOT_FOUND"; abs_end machine_id
abs_section modules; lsmod 2>/dev/null | grep -E 'drv|ascend|hisi' || echo "NO_MATCH_OR_PERMISSION"; abs_end modules
abs_section health; if [ -n "$NPU_SMI" ]; then "$NPU_SMI" info 2>/dev/null | sed -n '1,12p'; else echo "NOT_FOUND"; fi; abs_end health
`;

/**
 * Return the read-only board probe script.
 *
 * The script has no capture or output-file branch on purpose: every command it
 * runs only reads board state, and the caller captures stdout over SSH.
 *
 * @returns {string} shell script text.
 */
export function buildProbeScript() {
	return PROBE_SCRIPT;
}

/**
 * Build the lightweight camera-only probe. It avoids CANN, Python, audio and
 * Bluetooth discovery so refreshing camera capabilities is not delayed by a
 * full board environment probe.
 *
 * @returns {string} shell script text.
 */
function buildSelectedProbeScript(sectionNames, { includeNpuSmi = false } = {}) {
	const firstSection = PROBE_SCRIPT.indexOf('\nabs_section uname');
	if (firstSection < 0) throw new Error('probe script section boundary is missing');
	const sections = [];
	for (const name of sectionNames) {
		const startMarker = `\nabs_section ${name}`;
		const start = PROBE_SCRIPT.indexOf(startMarker);
		if (start < 0) throw new Error(`probe section is missing: ${name}`);
		const endMarker = `abs_end ${name}`;
		const end = PROBE_SCRIPT.indexOf(endMarker, start);
		if (end < 0) throw new Error(`probe section end is missing: ${name}`);
		sections.push(PROBE_SCRIPT.slice(start + 1, end + endMarker.length));
	}
	let npuInit = '';
	if (includeNpuSmi) {
		const npuStart = PROBE_SCRIPT.indexOf('NPU_SMI="$(command -v npu-smi');
		const npuEnd = PROBE_SCRIPT.indexOf('abs_section npu_smi_path', npuStart);
		if (npuStart >= 0 && npuEnd >= 0) npuInit = PROBE_SCRIPT.slice(npuStart, npuEnd);
	}
	return `${PROBE_SCRIPT.slice(0, firstSection)}\n${npuInit}${sections.join('\n')}\n`;
}

/** Build a system-only refresh script without audio, Bluetooth or V4L2. */
export function buildSystemProbeScript() {
	return buildSelectedProbeScript([
		'uname', 'arch', 'kernel', 'os_release', 'hostname', 'ip_address', 'primary_ip', 'date', 'id',
		'npu_smi_path', 'npu_smi_version', 'npu_smi_info', 'npu_smi_board',
		'os_sp', 'dt_model', 'ascend_toolkit', 'ascend_driver',
		'cann_version_cfg', 'cann_version_info', 'driver_version_info', 'env',
		'atc_version', 'acl_import', 'acl_import_sourced', 'storage_devices', 'storage_usage', 'storage_mmc',
		'devices', 'mac', 'machine_id', 'modules', 'health'
	], { includeNpuSmi: true });
}

/** Build an audio/Bluetooth-only refresh script without CANN or V4L2. */
export function buildAudioProbeScript() {
	return buildSelectedProbeScript([
		'sound_cards', 'audio_playback', 'audio_capture', 'audio_sinks', 'audio_sources',
		'pulse_cards', 'pulse_card_details', 'bluetooth_controller', 'bluetooth_devices',
		'bluetooth_info', 'usb_devices'
	]);
}

export function buildCameraProbeScript() {
	return `#!/bin/sh
# read-only camera device probe
abs_section() { echo "===ABS_BEGIN:$1==="; }
abs_end() { echo "===ABS_END:$1==="; }

abs_section video_devices
if command -v v4l2-ctl >/dev/null 2>&1; then v4l2-ctl --list-devices 2>&1; else echo "NOT_FOUND v4l2-ctl"; fi
for p in /dev/video*; do [ -e "$p" ] && ls -l "$p"; done 2>/dev/null || true
abs_end video_devices

abs_section video_details
if command -v v4l2-ctl >/dev/null 2>&1; then
  count=0
  for p in /dev/video*; do
    [ -e "$p" ] || continue
    [ "$count" -ge 8 ] && break
    count=$((count + 1))
    echo "DEVICE=$p"
    timeout 2 v4l2-ctl -d "$p" --info 2>&1 || true
  done
else
  echo "NOT_FOUND v4l2-ctl"
fi
abs_end video_details

abs_section video_formats
if command -v v4l2-ctl >/dev/null 2>&1; then
  count=0
  for p in /dev/video*; do
    [ -e "$p" ] || continue
    [ "$count" -ge 8 ] && break
    count=$((count + 1))
    echo "DEVICE=$p"
    timeout 5 v4l2-ctl -d "$p" --list-formats-ext 2>&1 || true
  done
else
  echo "NOT_FOUND v4l2-ctl"
fi
abs_end video_formats

abs_section usb_devices
if command -v lsusb >/dev/null 2>&1; then lsusb 2>&1; else echo "NOT_FOUND lsusb"; fi
abs_end usb_devices
`;
}

/**
 * Return a lightweight discovery script. It collects identity, routing,
 * model/SoC and NPU facts only; full CANN, Python, ACL, audio and video checks
 * remain on the explicit `ascend_probe` path. Scanning should not wait for
 * environment checks that are irrelevant to "which board is at this address".
 *
 * @returns {string} shell script text.
 */
export function buildIdentityProbeScript() {
	const marker = '\nabs_section ascend_toolkit';
	const end = PROBE_SCRIPT.indexOf(marker);
	if (end < 0) throw new Error('probe identity section boundary is missing');
	return `${PROBE_SCRIPT.slice(0, end)}
abs_section mac; for p in /sys/class/net/*; do iface=$(basename "$p"); [ "$iface" = lo ] && continue; if [ -r "$p/address" ]; then printf '%s=' "$iface"; cat "$p/address" 2>/dev/null || true; fi; done; abs_end mac
abs_section machine_id; cat /etc/machine-id 2>/dev/null || echo "NOT_FOUND"; abs_end machine_id
abs_section health; if [ -n "$NPU_SMI" ]; then "$NPU_SMI" info 2>/dev/null | sed -n '1,12p'; else echo "NOT_FOUND"; fi; abs_end health
`;
}
