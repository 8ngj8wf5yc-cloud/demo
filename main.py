"""Operating room scheduling teaching simulation."""
from __future__ import annotations
import argparse
import csv
import html
import json
import math
from pathlib import Path
import random
import statistics
import time

ROOT = Path(__file__).resolve().parent
TURNOVER = 15
WORK_END = 480


def make_data(seed, count=15):
    rng = random.Random(seed)
    return [{'surgery_id': f'S{i+1:02}', 'duration_min': rng.randrange(45, 151, 15),
             'earliest_start_min': rng.choice([0, 0, 0, 60, 120, 180, 240])}
            for i in range(count)]


def schedule(plan, jobs):
    rows = []
    for room, sequence in enumerate(plan, 1):
        available = 0
        for key in sequence:
            job = jobs[key]
            start = max(available, job['earliest_start_min'])
            end = start + job['duration_min']
            rows.append(dict(surgery_id=key, room=room, start=start, end=end))
            available = end + TURNOVER
    return rows


def validate(rows, jobs):
    ids = [r['surgery_id'] for r in rows]
    if len(ids) != len(set(ids)) or set(ids) != set(jobs):
        raise ValueError('Missing or duplicate surgeries')
    for room in (1, 2):
        previous = None
        for row in sorted((r for r in rows if r['room'] == room), key=lambda r: r['start']):
            job = jobs[row['surgery_id']]
            if row['end'] - row['start'] != job['duration_min']:
                raise ValueError('Wrong duration')
            if row['start'] < job['earliest_start_min']:
                raise ValueError('Release-time violation')
            if previous is not None and row['start'] < previous + TURNOVER:
                raise ValueError('Room overlap or insufficient turnover')
            previous = row['end']


def metrics(rows):
    finishes = [max((r['end'] for r in rows if r['room'] == room), default=0) for room in (1, 2)]
    makespan = max(finishes)
    overtime = sum(max(0, finish-WORK_END) for finish in finishes)
    return dict(makespan_min=makespan, overtime_min=overtime, objective=makespan+overtime)


def baseline(jobs):
    plan = [[], []]
    available = [0, 0]
    for key, job in jobs.items():
        room = min(range(2), key=lambda r: (available[r], r))
        plan[room].append(key)
        available[room] = max(available[room], job['earliest_start_min']) + job['duration_min'] + TURNOVER
    return plan


def neighbor(plan, rng):
    result = [list(seq) for seq in plan]
    occupied = [r for r in range(2) if result[r]]
    source = rng.choice(occupied)
    i = rng.randrange(len(result[source]))
    if rng.random() < .5:
        destination = rng.choice(occupied)
        j = rng.randrange(len(result[destination]))
        result[source][i], result[destination][j] = result[destination][j], result[source][i]
    else:
        item = result[source].pop(i)
        destination = rng.randrange(2)
        result[destination].insert(rng.randrange(len(result[destination])+1), item)
    return result


def anneal(jobs, seed, iterations=2000):
    rng = random.Random(seed)
    current = baseline(jobs)
    score = metrics(schedule(current, jobs))['objective']
    best = [list(seq) for seq in current]
    best_score = score
    history = [score]
    temperature = 100.0
    for _ in range(iterations):
        candidate = neighbor(current, rng)
        value = metrics(schedule(candidate, jobs))['objective']
        delta = value-score
        if delta <= 0 or rng.random() < math.exp(-delta/max(temperature, 1e-12)):
            current, score = candidate, value
        if score < best_score:
            best = [list(seq) for seq in current]
            best_score = score
        history.append(best_score)
        temperature *= .995
    rows = schedule(best, jobs)
    validate(rows, jobs)
    return rows, history


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def clock(minutes):
    return f'{8+minutes//60:02}:{minutes%60:02}'


def gantt(rows, title, limit):
    width, left, scale = 1050, 90, 900/limit
    colors = ['#2563eb','#7c3aed','#0891b2','#d97706','#059669','#dc2626','#4f46e5']
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 230" role="img" aria-label="{title}">',
             '<rect width="1050" height="230" fill="white"/>',
             f'<text x="20" y="27" font-family="sans-serif" font-size="19">{title}</text>']
    for minute in range(0, limit+1, 120):
        x = left+minute*scale
        parts.append(f'<path d="M{x} 48 V180" stroke="#e2e8f0"/><text x="{x}" y="205" text-anchor="middle" font-family="sans-serif" font-size="12">{clock(minute)}</text>')
    for room in (1, 2):
        y = 65+(room-1)*65
        parts.append(f'<text x="15" y="{y+25}" font-family="sans-serif">OR {room}</text>')
        for row in rows:
            if row['room'] != room:
                continue
            x = left+row['start']*scale
            w = (row['end']-row['start'])*scale
            color = colors[(int(row['surgery_id'][1:])-1)%len(colors)]
            parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="38" rx="4" fill="{color}"><title>{row["surgery_id"]}: {clock(row["start"])}–{clock(row["end"])}</title></rect><text x="{x+w/2}" y="{y+24}" text-anchor="middle" fill="white" font-family="sans-serif" font-size="12">{row["surgery_id"]}</text>')
    x = left+WORK_END*scale
    parts.append(f'<path d="M{x} 45 V180" stroke="#ef4444" stroke-width="2" stroke-dasharray="5 4"/><text x="{x+5}" y="48" fill="#dc2626" font-size="12">16:00</text></svg>')
    return ''.join(parts)


def convergence(history):
    lo, hi = min(history)-10, max(history)+10
    points = ' '.join(f'{65+i/(len(history)-1)*920:.1f},{220-(v-lo)/(hi-lo)*165:.1f}' for i,v in enumerate(history))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 280"><rect width="1050" height="280" fill="white"/><text x="20" y="27" font-family="sans-serif" font-size="19">Best objective over iterations — demonstration seed 0</text><path d="M65 48 V220 H985" fill="none" stroke="#64748b"/><polyline points="{points}" fill="none" stroke="#2563eb" stroke-width="2"/><text x="65" y="245">0</text><text x="940" y="245">{len(history)-1}</text><text x="460" y="265">Iteration</text><text x="10" y="65">{hi:.0f}</text><text x="10" y="220">{lo:.0f}</text></svg>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iterations', type=int, default=2000)
    parser.add_argument('--runs', type=int, default=10)
    args = parser.parse_args()
    if args.iterations < 1 or args.runs < 2:
        parser.error('Use iterations >= 1 and runs >= 2')
    out = ROOT/'results'
    out.mkdir(exist_ok=True)
    summaries, records = [], []
    for scenario, seed in [('A', 41), ('B', 42), ('C', 43)]:
        data = make_data(seed)
        jobs = {j['surgery_id']: j for j in data}
        write_csv(out/f'input_{scenario}.csv', data)
        start = time.perf_counter()
        base_rows = schedule(baseline(jobs), jobs)
        base_seconds = time.perf_counter()-start
        validate(base_rows, jobs)
        base = metrics(base_rows)
        write_csv(out/f'baseline_{scenario}.csv', base_rows)
        values = []
        for run in range(args.runs):
            start = time.perf_counter()
            rows, history = anneal(jobs, run, args.iterations)
            seconds = time.perf_counter()-start
            result = metrics(rows)
            if result['objective'] > base['objective'] or any(b>a for a,b in zip(history, history[1:])):
                raise ValueError('Best-so-far invariant failed')
            record = dict(scenario=scenario, seed=run, **result, seconds=seconds)
            records.append(record)
            values.append(result)
            write_csv(out/f'sa_{scenario}_seed{run}.csv', rows)
            if run == 0:
                limit = math.ceil(max(base['makespan_min'], result['makespan_min'])/120)*120
                (out/f'baseline_{scenario}.svg').write_text(gantt(base_rows, f'Scenario {scenario}: baseline', limit))
                (out/f'optimized_{scenario}.svg').write_text(gantt(rows, f'Scenario {scenario}: simulated annealing, seed 0', limit))
                (out/f'convergence_{scenario}.svg').write_text(convergence(history))
                write_csv(out/f'history_{scenario}.csv', [dict(iteration=i, best_objective=v) for i,v in enumerate(history)])
        mean = statistics.mean(v['objective'] for v in values)
        summary = dict(scenario=scenario, baseline_objective=base['objective'], sa_mean_objective=mean,
                       sa_std_objective=statistics.stdev(v['objective'] for v in values),
                       sa_best_objective=min(v['objective'] for v in values),
                       improvement_pct=100*(base['objective']-mean)/base['objective'],
                       baseline_makespan=base['makespan_min'], baseline_overtime=base['overtime_min'],
                       sa_mean_makespan=statistics.mean(v['makespan_min'] for v in values),
                       sa_mean_overtime=statistics.mean(v['overtime_min'] for v in values),
                       baseline_seconds=base_seconds,
                       sa_mean_seconds=statistics.mean(r['seconds'] for r in records if r['scenario']==scenario))
        summaries.append(summary)
        print(f"{scenario}: baseline J={base['objective']}, SA mean J={mean:.1f}, improvement={summary['improvement_pct']:.1f}%; all schedules valid")
    write_csv(out/'runs.csv', records)
    write_csv(out/'summary.csv', summaries)
    (out/'config.json').write_text(json.dumps(dict(data_seeds=[41,42,43], runs=args.runs, iterations=args.iterations, initial_temperature=100, cooling=.995, turnover_min=TURNOVER, work_end_min=WORK_END, objective='makespan + total overtime', clinical_validation=False), indent=2))
    sections = []
    for s in summaries:
        key=s['scenario']
        sections.append(f'''<section><h2>场景 {key}</h2><p>基线目标值：{s['baseline_objective']}；SA 平均目标值：{s['sa_mean_objective']:.1f} ± {s['sa_std_objective']:.1f}（样本标准差）；平均改善：{s['improvement_pct']:.1f}%</p><p>平均完成时间：{s['baseline_makespan']} → {s['sa_mean_makespan']:.1f} 分钟；总加班：{s['baseline_overtime']} → {s['sa_mean_overtime']:.1f} 分钟。</p><img src="baseline_{key}.svg"><img src="optimized_{key}.svg"><img src="convergence_{key}.svg"></section>''')
    report = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>手术室排程实验报告</title><style>body{font-family:system-ui,sans-serif;background:#f1f5f9;color:#0f172a;max-width:1100px;margin:40px auto;padding:0 20px;line-height:1.7}section{background:white;padding:24px;margin:24px 0;border-radius:12px}img{width:100%;height:auto}h1{line-height:1.3}a{color:#2563eb}</style><h1>基于模拟退火的手术室排程优化</h1><p>教学模拟 · 2 间手术室 · 每组 15 台手术 · 3 组固定随机场景</p><p>目标 J = 完成时间 + 总加班时间。08:00 开始，16:00 正常工作结束，手术之间周转 15 分钟。所有手术均可在任一房间执行，不考虑医生、急诊及术后床位。</p>'''
    report += f'<p>每场景 {args.runs} 次独立优化，每次 {args.iterations} 次迭代。展示图固定使用 seed 0，统计涵盖全部运行。未证明全局最优，结果仅适用于这些模拟条件。</p>'
    report += ''.join(sections)+'<p><a href="summary.csv">汇总 CSV</a> · <a href="runs.csv">全部运行 CSV</a> · <a href="config.json">实验参数</a></p></html>'
    (out/'report.html').write_text(report, encoding='utf-8')
    print(f'Report: {out / "report.html"}')


if __name__ == '__main__':
    main()
