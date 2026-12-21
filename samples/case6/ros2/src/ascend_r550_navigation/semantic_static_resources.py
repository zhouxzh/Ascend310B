"""Measure system CPU, available RAM, process RSS and sampled NPU utilisation."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from resource_sample import cpu_ticks, process_snapshot, descendants


def npu():
    try:
        executable = shutil.which('npu-smi') or '/usr/local/sbin/npu-smi'
        result = subprocess.run([executable, "info"], capture_output=True, text=True, timeout=8, check=True)
        match = re.search(r"\|\s*0\s+0\s+\|\s*\S+\s*\|\s*(\d+)\s+(\d+)\s*/\s*(\d+)\s*\|", result.stdout)
        if match:
            return dict(zip(("aicore_percent","memory_used_mib","memory_total_mib"), map(int,match.groups())))
    except (OSError, subprocess.SubprocessError):
        pass
    return {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--interval", type=float, default=1.)
    parser.add_argument("--phase", required=True)
    parser.add_argument("--npu-profile", action="store_true",
                        help="sample NPU separately during controlled profiling")
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be positive")
    cores = range(os.cpu_count())
    hz, page = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE")/1024**2
    start = previous = time.monotonic()
    ticks = cpu_ticks(cores)
    procs = process_snapshot()
    names = ("lidar", "camera", "map_tf", "laser_tf", "camera_tf", "rgbd", "radar", "bridge", "rosboard", "rosboard_adapter", "semantic_worker", "semantic_bridge")
    with (args.session / f"resources_{args.phase}.jsonl").open("w", buffering=1) as file:
        while time.monotonic()-start < args.seconds:
            time.sleep(args.interval)
            now = time.monotonic()
            current, curr_procs = cpu_ticks(cores), process_snapshot()
            total, idle = current[0]-ticks[0], current[1]-ticks[1]
            mem = {line.split(":")[0]:int(line.split()[1])/1024 for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith(("MemTotal:","MemAvailable:"))}
            row = {"t_s":now-start,"cpu_percent":100*(total-idle)/max(1,total), "available_mib":mem["MemAvailable"], "total_mib":mem["MemTotal"],"processes":{}}
            for name in names:
                pidfile = args.session / f"{name}.pid"
                if not pidfile.exists():
                    continue
                group = descendants(curr_procs,{int(pidfile.read_text().strip())})
                row["processes"][name] = {"cpu_single_core_percent":100*sum(max(0,curr_procs[p][1]-procs[p][1]) for p in group if p in curr_procs and p in procs)/(hz*(now-previous)), "rss_mib":sum(curr_procs[p][2] for p in group if p in curr_procs)*page}
            if args.npu_profile:
                row.update(npu())
            file.write(json.dumps(row)+"\n")
            previous,ticks,procs = now,current,curr_procs


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
