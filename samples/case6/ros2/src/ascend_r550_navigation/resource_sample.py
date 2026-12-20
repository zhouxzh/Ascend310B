"""Measure case-process CPU/RSS and available board memory during navigation."""
import csv
import os
from pathlib import Path
import threading
import time


def cpu_ticks(cores):
    total = idle = 0
    wanted = {f'cpu{i}' for i in cores}
    for line in Path('/proc/stat').read_text().splitlines():
        fields = line.split()
        if fields and fields[0] in wanted:
            values = list(map(int,fields[1:9]))
            total += sum(values)
            idle += values[3]+values[4]
    return total,idle


def process_snapshot():
    records = {}
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry/'stat').read_text().rsplit(')',1)[1].split()
            records[int(entry.name)] = (int(stat[1]),int(stat[11])+int(stat[12]),int(stat[21]))
        except (OSError,ValueError,IndexError):
            continue
    return records


def descendants(records,seeds):
    group = set(seeds)
    while True:
        children = {pid for pid,(parent,_,_) in records.items() if parent in group}
        if children <= group:
            return group
        group |= children


class ResourceSampler:
    def __init__(self,folder,started,cores,children,state):
        self.file = (folder/'resource_trace.csv').open('w',newline='',buffering=1)
        self.writer = csv.writer(self.file)
        self.writer.writerow(['t_s','phase','cpu_allowed_percent','available_mib',
                              'case_cpu_percent','case_rss_mib','rtabmap_cpu_percent',
                              'rtabmap_rss_mib','camera_cpu_percent','camera_rss_mib'])
        self.process_file = (folder/'resource_children.csv').open('w',newline='',buffering=1)
        self.process_writer = csv.writer(self.process_file)
        self.process_writer.writerow(['t_s','phase','process','cpu_percent','rss_mib'])
        self.started,self.cores,self.children,self.state = started,cores,children,state
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        hz = os.sysconf('SC_CLK_TCK')
        page_mib = os.sysconf('SC_PAGE_SIZE')/1048576
        previous = {}
        previous_time = time.monotonic()
        previous_cpu = cpu_ticks(self.cores)
        while not self.stop_event.wait(2.):
            timestamp = time.monotonic()
            records = process_snapshot()
            current_cpu = cpu_ticks(self.cores)
            delta = current_cpu[0]-previous_cpu[0]
            busy = 100.*(delta-(current_cpu[1]-previous_cpu[1]))/max(1,delta)
            available = next(float(line.split()[1])/1024 for line in
                             Path('/proc/meminfo').read_text().splitlines()
                             if line.startswith('MemAvailable:'))
            children = dict(self.children)
            groups = [
                descendants(records,{os.getpid()}),
                descendants(records,{children['rtabmap'].pid}) if 'rtabmap' in children else set(),
                descendants(records,{children['depth_camera'].pid}) if 'depth_camera' in children else set(),
            ]
            values = []
            for group in groups:
                cpu = sum(max(0,records[pid][1]-previous[pid][1]) for pid in group
                          if pid in records and pid in previous)
                rss = sum(records[pid][2] for pid in group if pid in records)*page_mib
                values.extend([100.*cpu/(hz*(timestamp-previous_time)),rss])
            self.writer.writerow([f'{timestamp-self.started:.3f}',self.state.get('phase','startup'),
                                  f'{busy:.2f}',f'{available:.2f}',
                                  *(f'{value:.2f}' for value in values)])
            for name, process in children.items():
                group = descendants(records,{process.pid})
                cpu = sum(max(0,records[pid][1]-previous[pid][1]) for pid in group
                          if pid in records and pid in previous)
                rss = sum(records[pid][2] for pid in group if pid in records)*page_mib
                self.process_writer.writerow([f'{timestamp-self.started:.3f}',
                    self.state.get('phase','startup'),name,
                    f'{100.*cpu/(hz*(timestamp-previous_time)):.2f}',f'{rss:.2f}'])
            previous,previous_time,previous_cpu = records,timestamp,current_cpu

    def close(self):
        self.stop_event.set()
        self.thread.join(timeout=3.)
        self.file.close()
        self.process_file.close()
