"""Validate a weather.txt run and show the steady samples apart from transitions."""
import argparse
from collections import defaultdict
from pathlib import Path
import math
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from perf_report import load, stats

# Expected screen, precipitation, wetness, mirror. Snow has falling flakes but no wet film.
EXPECTED = {
    'clear': (438, 0, 0, 0),
    'rain': (438, 1, 1, 0),
    'rain_mirror': (438, 1, 1, 1),
    'rain_mirror_repeat': (438, 1, 1, 1),
    'rain_repeat': (438, 1, 1, 0),
    'yard': (439, 1, 1, 0),
    'snow': (13, 1, 0, 0),
    'inside': (1, 0, 0, 0),
}


def check_shutdown(log):
    if re.search(r'LogVulkanRHI:.*(?:has unfreed|\*\* LEAK |Found \d+ unfreed)', log):
        raise ValueError('Vulkan allocation survived shutdown in game.log')
    # The route writes its summary before RHI teardown. Require a completed log.
    if 'Log file closed,' not in log:
        raise ValueError('Missing shutdown in game.log')


def check(directory):
    summary, frames = load(directory)
    log = (directory / 'game.log').read_text(errors='replace')
    if re.search(r'Error: |Fatal error|Failed to compile Material|nonfinite [1-9]|ensure condition failed', log, re.I):
        raise ValueError('Inspect engine and particle errors in game.log')
    check_shutdown(log)
    observed = defaultdict(list)
    segment = None
    for line in log.splitlines():
        if 'DINK PERF: segment ' in line:
            segment = line.split('DINK PERF: segment ')[1].strip()
        elif 'DINK WEATHER: ' in line:
            fields = line.split('DINK WEATHER: ')[1].split()
            observed[segment].append(dict(zip(fields[::2], map(float, fields[1::2]))))

    print(summary['build'], summary['adapter'], summary['viewport'])
    print('segment               frames    fps  frame95  frame99  GPUmean  GPU95   worst  >50ms  sync')
    grouped = defaultdict(list)
    for frame in frames:
        grouped[frame['segment']].append(frame)
    if [label for label in grouped if label in EXPECTED] != list(EXPECTED):
        raise ValueError('Missing or reordered steady samples')
    if [(s['label'], s['frames']) for s in summary['segments']] != [
            (label, len(rows)) for label, rows in grouped.items()]:
        raise ValueError('Incomplete frame log or wrong summary')
    for label, (screen, rain, wet, mirror) in EXPECTED.items():
        rows = grouped[label]
        if not rows or any(f['screen'] != screen for f in rows):
            raise ValueError(f'{label} did not stay on screen {screen}')
        if any(not math.isfinite(f[k]) or f[k] <= 0 for f in rows for k in ('frame_ms', 'gpu_ms')):
            raise ValueError(f'{label} requires valid frame and GPU timings')
        if not observed[label]:
            raise ValueError(f'{label} missing weather telemetry')
        for state in observed[label]:
            if (state['precipitation'], state['wetness'], state['mirror']) != (rain, wet, mirror):
                raise ValueError(f'{label} unexpected weather {state}')
            if state['snow'] != (label == 'snow') or state['outside'] != (label != 'inside'):
                raise ValueError(f'{label} wrong environment {state}')
            if (rain and state['instances'] <= 20) or (label == 'inside' and state['instances']):
                raise ValueError(f'{label} wrong particle count {state}')
        s = stats(rows)
        print(f"{label:21} {s['frames']:6} {s['fps']:6.1f} {s['p95']:8.2f} {s['p99']:8.2f} "
              f"{s['gpu']:8.2f} {s['gpu95']:6.2f} {s['max']:7.2f} {s['h50']:6} {s['sync']:5}")
    for label, rows in grouped.items():
        if label not in EXPECTED:
            s = stats(rows)
            print(f"Transition {label} peaked at {s['max']:.2f} ms with {s['sync']} synchronous loads")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    check(parser.parse_args().directory)
