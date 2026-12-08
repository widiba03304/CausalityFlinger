#!/usr/bin/env python3
"""Check spatial stability of the stationary tap/swipe markers in the Bridge demo.

This measures decoded frame pixels; variable frame-rate gaps on static screens are
not, by themselves, evidence of dropped rendering frames. Requires ffmpeg/ffprobe.
"""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--assert-stable', action='store_true')
    args = parser.parse_args()
    metadata = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_streams', '-show_frames',
        '-show_entries', 'stream=width,height:frame=best_effort_timestamp_time', '-of', 'json', str(args.video)]))
    width, height = metadata['streams'][0]['width'], metadata['streams'][0]['height']
    if (width, height) != (672, 1496):
        raise SystemExit('This detector requires the 672x1496 Bridge demo fixture.')
    # Only the visualizer uses gold in this fixture. Crop out unrelated system UI.
    crop_y, crop_height = 500, 600
    decoder = subprocess.Popen([
        'ffmpeg', '-v', 'fatal', '-i', str(args.video), '-vf', f'crop={width}:{crop_height}:0:{crop_y}',
        '-vsync', '0', '-r', '1000000', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'],
        stdout=subprocess.PIPE)
    rows = []
    try:
        for index, frame in enumerate(metadata['frames']):
            data = decoder.stdout.read(width * crop_height * 3)
            if len(data) != width * crop_height * 3:
                raise RuntimeError(f'Incomplete decoded frame {index}')
            points = [i // 3 for i in range(0, len(data), 3)
                      if data[i] > 230 and 145 < data[i + 1] < 210 and data[i + 2] < 120]
            row = {'frame': index, 'pts_s': float(frame['best_effort_timestamp_time']),
                   'gold_pixels': len(points)}
            if points:
                xs = [p % width for p in points]
                ys = [p // width + crop_y for p in points]
                box = [min(xs), min(ys), max(xs), max(ys)]
                row['gold_bbox'] = box
                row['phase'] = 'swipe' if box[2] - box[0] > 150 else 'tap'
            rows.append(row)
        if decoder.stdout.read(1):
            raise RuntimeError('More decoded frames than reported timestamps')
    finally:
        decoder.stdout.close()
        decoder.wait()
    if decoder.returncode:
        raise RuntimeError(f'Decode failed: {decoder.returncode}')
    phases = {}
    for phase in ('tap', 'swipe'):
        selected = [row for row in rows if row.get('phase') == phase]
        if not selected:
            raise RuntimeError(f'Missing {phase} marker')
        boxes = [row['gold_bbox'] for row in selected]
        spans = [max(box[i] for box in boxes) - min(box[i] for box in boxes) for i in range(4)]
        phases[phase] = {'frames': len(selected), 'first_pts_s': selected[0]['pts_s'],
                         'bbox_edge_drift_px': spans, 'max_drift_px': max(spans),
                         'first_bbox': boxes[0], 'last_bbox': boxes[-1]}
    gaps = [(b['pts_s'] - a['pts_s']) * 1000 for a, b in zip(rows, rows[1:])]
    stable = all(phase['max_drift_px'] <= 2 for phase in phases.values())
    report = {'status': 'stable' if stable else 'spatial_jitter_detected',
              'video_sha256': hashlib.sha256(args.video.read_bytes()).hexdigest(),
              'video_size': [width, height], 'phases': phases,
              'frame_intervals_ms': {'median': statistics.median(gaps), 'min': min(gaps), 'max': max(gaps)},
              'limitation': 'Fixture-specific stationary-marker test, tolerance 2 encoded pixels; not a display frame-rate or gesture cadence measurement.',
              'frames': rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'frames'}, indent=2))
    if args.assert_stable and not stable:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
