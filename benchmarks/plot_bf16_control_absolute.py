"""Refresh the paired absolute-success plot after the 4B BF16 evaluation."""

import argparse
import collections
import csv
import json
import math
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

import matplotlib
matplotlib.use('Agg')
from matplotlib import font_manager, pyplot as plt, ticker
from matplotlib.patches import Patch
from fontTools.ttLib import TTFont

RESULTS = ROOT / 'artifacts/androidcontrol-a11y-20261204'
BF16 = ROOT / 'artifacts/qwen-bf16-20261206/frames-1/qwen3.5-4b-bf16'
STEM = 'gemma-qwen-precision-absolute'
MODELS = {
    'gemma-4-e2b-vision': 'Gemma 4 E2B · LiteRT 혼합 INT2/INT4/INT8',
    'gemma-4-e4b-vision': 'Gemma 4 E4B · LiteRT 혼합 INT2/INT4/INT8',
    'qwen3.5-2b-bf16': 'Qwen3.5 2B · BF16',
    'qwen3.5-4b-bf16': 'Qwen3.5 4B · BF16',
}
LEVELS = ('high', 'low')
COLORS = ('#8C9EB2', '#087D73')


def collect():
    with (RESULTS / f'{STEM}.csv').open() as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames
        rows = [row for row in reader if row['model'] != 'qwen3.5-4b-bf16']
    progress = {}
    unbinned = 0
    for level in LEVELS:
        target = BF16 / 'screenshot_a11y' / level
        paths = list(target.glob('*/[0-9][0-9][0-9].json'))
        progress[level] = len(paths)
        buckets = collections.defaultdict(lambda: [0, 0, 0])
        for path in paths:
            aug = json.loads(path.read_bytes())
            base = json.loads((BF16 / 'screenshot' / level / path.relative_to(target)).read_bytes())
            old_image, new_image = (row['reply']['image_input']['sha256'] for row in (base, aug))
            if old_image != new_image or (base['episode_id'], base['step']) != (aug['episode_id'], aug['step']):
                raise RuntimeError(f'Mismatched AndroidControl pair {path}')
            tokens = (aug['reply'].get('usage') or {}).get('prompt_tokens')
            if not isinstance(tokens, int) or tokens < 1:
                unbinned += 1
                continue
            group = buckets[tokens // 250 * 250]
            group[0] += 1
            group[1] += base['score']['step_success']
            group[2] += aug['score']['step_success']
        for start, (n, base, aug) in sorted(buckets.items()):
            if n >= 100:
                rows.append(dict(zip(columns, ('qwen3.5-4b-bf16', 'BF16', level, 'input_tokens',
                                               f'{start}-{start+249}', n, base, round(100*base/n, 4),
                                               aug, round(100*aug/n, 4)), strict=True)))
    return columns, rows, progress, unbinned


def plot(rows, progress, unbinned, path):
    rates = ('screenshot_sr_percent', 'tree_sr_percent')
    buckets = collections.defaultdict(dict)
    for row in rows:
        if row['group_type'] == 'input_tokens':
            key = row['model'], row['instruction']
            buckets[key][int(row['token_or_node_range'].split('-')[0])] = row
    limit = 10 * math.ceil((max(float(row[rate]) for row in rows for rate in rates) + 5) / 10)
    with tempfile.TemporaryDirectory() as scratch:
        fonts = []
        for style in ('Regular', 'Bold'):
            font = pathlib.Path(scratch) / f'korean-{style}.otf'
            TTFont(f'/usr/share/fonts/opentype/noto/NotoSansCJK-{style}.ttc', fontNumber=1).save(font)
            font_manager.fontManager.addfont(font)
            fonts.append(font_manager.FontProperties(fname=font))
        regular, bold = fonts
        bg, ink, muted, grid = '#F6F8FA', '#172D40', '#536979', '#E1E9F0'
        fig, axes = plt.subplots(4, 2, figsize=(15.1, 11.14), facecolor=bg)
        fig.subplots_adjust(left=.08, right=.964, top=.844, bottom=.112, wspace=.14, hspace=.64)
        fig.text(.047, .954, 'Gemma 4와 Qwen3.5의 입력 길이별 절대 성공률',
                 fontsize=24, color=ink, fontproperties=bold)
        fig.text(.047, .919, 'AndroidControl  ·  동일 단계 100개 이상인 구간  ·  모델명 옆에 가중치 형식 표시',
                 fontsize=12, color=muted, fontproperties=regular)
        fig.legend(handles=[Patch(facecolor=color, label=label) for color, label in
                           zip(COLORS, ('스크린샷 단독', '스크린샷 + 접근성 트리'))],
                   loc='upper right', ncol=2, bbox_to_anchor=(.96, .914), frameon=False,
                   prop=regular, labelcolor=ink)
        fig.text(.028, .505, 'Full Step 성공률', rotation=90, ha='center', va='center',
                 fontsize=11.5, color=ink, fontproperties=bold)
        fig.text(.52, .048, '트리 추가 조건의 입력 토큰 수  ·  250토큰 구간 시작점  ·  n은 같은 단계 비교 수',
                 ha='center', fontsize=10.5, color=ink, fontproperties=bold)
        fig.text(.047, .018,
                 f"4B BF16 진행도  ·  High {progress['high']:,}/8,444단계  ·  Low {progress['low']:,}/8,444단계",
                 fontsize=9.2, color=muted, fontproperties=regular)
        fig.text(.953, .018, 'Gemma는 LiteRT prefill, Qwen은 llama.cpp prompt_tokens',
                 ha='right', fontsize=9.2, color=muted, fontproperties=regular)
        if unbinned:
            fig.text(.047, .034, f'토큰 수가 기록되지 않은 4B 단계 {unbinned:,}건은 구간 집계에서 제외.',
                     fontsize=9.2, color=muted, fontproperties=regular)
        for axes_row, (model, label) in zip(axes, MODELS.items(), strict=True):
            keys = sorted(buckets[model, 'high'].keys() | buckets[model, 'low'].keys())
            for ax, level in zip(axes_row, LEVELS, strict=True):
                data = buckets[model, level]
                ax.set_title(f'{label} · {level.title()}', loc='left', pad=10,
                             fontsize=12.2, color=ink, fontproperties=bold)
                ax.set_facecolor('white')
                ax.set_ylim(0, limit)
                ax.set_axisbelow(True)
                ax.grid(axis='y', color=grid, lw=.8)
                ax.yaxis.set_major_locator(ticker.MultipleLocator(20))
                ax.yaxis.set_major_formatter(ticker.StrMethodFormatter('{x:.0f}%'))
                ax.tick_params(axis='both', length=0, pad=6, labelsize=9.5, colors=muted)
                for spine in ax.spines.values():
                    spine.set_color(grid)
                if not data:
                    ax.set_xticks(())
                    ax.set_yticks(())
                    ax.text(.5, .5, '채점 대기 중', transform=ax.transAxes, ha='center',
                            va='center', fontsize=12.5, color=muted, fontproperties=regular)
                    continue
                ax.set_xticks(range(len(keys)), [
                    f'{k:,}\nn={int(data[k]["step_count"]):,}' if k in data else f'{k:,}\n–'
                    for k in keys], fontproperties=regular, fontsize=8.1, color=muted)
                for i, (rate, color) in enumerate(zip(rates, COLORS, strict=True)):
                    coordinates = [(j + (i-.5)*.375, float(data[k][rate]))
                                   for j, k in enumerate(keys) if k in data]
                    x, y = zip(*coordinates)
                    ax.bar(x, y, width=.34, color=color, zorder=3)
                    for px, py in coordinates:
                        ax.text(px, py+1.25, f'{py:.1f}', ha='center', va='bottom',
                                fontsize=8.05, color=color, fontproperties=bold)
        pending = path.with_suffix('.tmp')
        fig.savefig(pending, dpi=166, format='png', facecolor=bg)
        pending.replace(path)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=pathlib.Path, default=RESULTS)
    args = parser.parse_args()
    columns, rows, progress, unbinned = collect()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    plot(rows, progress, unbinned, args.output_dir / f'{STEM}.png')
    csv_target = args.output_dir / f'{STEM}.csv'
    pending = csv_target.with_suffix('.tmp')
    with pending.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    pending.replace(csv_target)
    print('Rendered priority graph:', progress, 'missing token counts:', unbinned, flush=True)


if __name__ == '__main__':
    main()
