"""Summarize measured per-session model and resource logs as CSV."""
import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import sys


def read_rows(path):
    with path.open(encoding='utf-8') as file:
        return [json.loads(line) for line in file if line.strip()]


def mean(values):
    return round(statistics.mean(values), 3) if values else None


def percentile95(values):
    values = sorted(values)
    if not values:
        return None
    index = .95*(len(values)-1)
    low = int(index)
    return round(values[low]+(values[min(low+1,len(values)-1)]-values[low])*(index-low), 3)


def summarize(session):
    measured = session/'inference_measured.jsonl'
    rows = read_rows(measured if measured.is_file() else session/'inference.jsonl')
    resource_files = sorted(session.glob('resources_*.jsonl'))
    resources = [row for path in resource_files for row in read_rows(path)]
    resource_summary = {
        'cpu_mean_pct': mean([r['cpu_percent'] for r in resources if 'cpu_percent' in r]),
        'npu_mean_pct': mean([r['aicore_percent'] for r in resources if 'aicore_percent' in r]),
        'available_min_mib': min((r['available_mib'] for r in resources if 'available_mib' in r), default=None),
        'npu_memory_peak_mib': max((r['memory_used_mib'] for r in resources if 'memory_used_mib' in r), default=None),
    }
    groups = {}
    for row in rows:
        name = row.get('model') or row.get('mode') or 'unknown'
        groups.setdefault(name, []).append(row)
    if not groups:
        name = resource_files[0].stem.removeprefix('resources_') if len(resource_files) == 1 else session.name
        groups[name] = []
    for model, records in groups.items():
        inferred = [r for r in records if r.get('timing_ms') is not None]
        successful = [r for r in inferred if r.get('published',True)]
        inference_summary = {'attempts': len(inferred), 'dropped': len(inferred)-len(successful),
                             'attempt_infer_mean_ms': mean([r['timing_ms'][1] for r in inferred])}
        if not successful:
            yield {'session': session.name, 'model': model, 'frames': 0, 'errors': len(records), **inference_summary, **resource_summary}
            continue
        stamps = [r.get('published_at', r['stamp']) for r in successful]
        elapsed = max(stamps)-min(stamps)
        yield {'session': session.name, 'model': model, 'frames': len(successful),
               'errors': len(records)-len(successful), 'hz': round((len(stamps)-1)/elapsed,3) if elapsed > 0 else None,
               'pre_mean_ms': mean([r['timing_ms'][0] for r in successful]),
               'infer_mean_ms': mean([r['timing_ms'][1] for r in successful]),
               'post_mean_ms': mean([r['timing_ms'][2] for r in successful]),
               'infer_p95_ms': percentile95([r['timing_ms'][1] for r in successful]),
               'age_p95_ms': percentile95([r['age_ms'] for r in successful if 'age_ms' in r]),
               **inference_summary, **resource_summary}


def navigation_summary(session):
    """Geometry and navigation phase resources from the same native session."""
    summary = {}
    map_file = session/'final.pgm'
    if map_file.is_file():
        magic, dimensions, maximum, pixels = map_file.read_bytes().split(b'\n', 3)
        width, height = map(int, dimensions.split())
        if magic != b'P5' or maximum != b'255' or len(pixels) != width*height:
            raise ValueError(f'invalid map export: {map_file}')
        resolution = next(float(line.split(':',1)[1]) for line in (session/'final.yaml').read_text().splitlines()
                          if line.startswith('resolution:'))
        known = len(pixels)-pixels.count(205)
        summary.update(map_width=width, map_height=height, known_cells=known,
                       free_cells=pixels.count(254), occupied_cells=pixels.count(0),
                       known_area_m2=round(known*resolution**2,3))
    if (session/'final.bt').is_file():
        octomap = session/'final.bt'
        summary['octomap_bytes'] = octomap.stat().st_size
        with octomap.open('rb') as stream:
            for line in stream:
                if line == b'data\n':
                    break
                if line.startswith(b'size '):
                    summary['octomap_nodes'] = int(line.split()[1])
                elif line.startswith(b'res '):
                    summary['octomap_resolution_m'] = float(line.split()[1])
    if (session/'semantic_map.json').is_file():
        semantic = json.loads((session/'semantic_map.json').read_text(encoding='utf-8'))
        summary['semantic_voxels'] = semantic['voxels']
        summary['semantic_map_resets'] = semantic['map_resets']
    if (session/'pose_trace.csv').is_file():
        with (session/'pose_trace.csv').open() as file:
            rows = list(csv.DictReader(file))
        xy = [(float(r['x_m']),float(r['y_m'])) for r in rows]
        if xy:
            summary.update(path_m=round(sum(math.dist(a,b) for a,b in zip(xy,xy[1:])),3),
                           map_return_residual_m=round(math.dist(xy[0],xy[-1]),3),
                           pose_duration_s=round(float(rows[-1]['t_s'])-float(rows[0]['t_s']),3))
    if (session/'resource_trace.csv').is_file():
        with (session/'resource_trace.csv').open() as file:
            active = [r for r in csv.DictReader(file) if r['phase'] in ('observation','exploration','return')]
        summary['nav_cpu_mean_pct'] = mean([float(r['cpu_allowed_percent']) for r in active])
        summary['nav_cpu_peak_pct'] = max((float(r['cpu_allowed_percent']) for r in active),default=None)
        summary['nav_min_available_mib'] = min((float(r['available_mib']) for r in active),default=None)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sessions', nargs='+', type=Path)
    parser.add_argument('--navigation', action='store_true', help='include native geometry, path and active-phase CPU metrics')
    args = parser.parse_args()
    rows = [r for session in args.sessions for r in summarize(session)]
    fields = ['session','model','frames','errors','attempts','dropped','attempt_infer_mean_ms','hz','pre_mean_ms','infer_mean_ms','post_mean_ms',
              'infer_p95_ms','age_p95_ms','cpu_mean_pct','npu_mean_pct','available_min_mib','npu_memory_peak_mib']
    if args.navigation:
        metrics = {session.name:navigation_summary(session) for session in args.sessions}
        for row in rows:
            row.update(metrics[row['session']])
        fields.extend(['map_width','map_height','known_cells','free_cells','occupied_cells','known_area_m2',
                       'octomap_bytes','octomap_nodes','octomap_resolution_m','semantic_voxels','semantic_map_resets','path_m','map_return_residual_m','pose_duration_s',
                       'nav_cpu_mean_pct','nav_cpu_peak_pct','nav_min_available_mib'])
    writer = csv.DictWriter(sys.stdout, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
