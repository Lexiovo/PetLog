/**
 * mock 分析引擎：基于 stats 的确定性规则，产出与真实 LLM 同结构的 HealthInsight。
 * 无网络依赖；~400ms 人工延迟让 loading 态可见。
 */
import { HealthInsight, HealthSignal } from '../../mock/types';
import {
  activityStats,
  dueStats,
  HealthInsightInput,
  poopStats,
  tempStats,
  weightStats,
} from './stats';

/** 把等级折算成健康分：满分 10，warn −2，danger −3.5。 */
function scoreOf(signals: HealthSignal[]): number {
  let score = 10;
  for (const s of signals) {
    if (s.level === 'warn') score -= 2;
    else if (s.level === 'danger') score -= 3.5;
  }
  return Math.max(0, Math.min(10, Math.round(score * 10) / 10));
}

export async function mockInsight(input: HealthInsightInput): Promise<HealthInsight> {
  await new Promise((r) => setTimeout(r, 400));

  const signals: HealthSignal[] = [];
  const w = weightStats(input);
  const t = tempStats(input);
  const p = poopStats(input);
  const d = dueStats(input);
  const a = activityStats(input);

  // 体重
  if (w.trend === 'up') {
    signals.push({
      id: 'weight-trend',
      level: w.delta90dPct! >= 5 ? 'warn' : 'ok',
      text: `体重近90天 +${w.delta90dPct}%，上升趋势${w.delta90dPct! >= 5 ? '偏快，建议关注饮食与运动' : '正常'}`,
    });
  } else if (w.trend === 'down') {
    signals.push({
      id: 'weight-trend',
      level: w.delta90dPct! <= -5 ? 'warn' : 'ok',
      text: `体重近90天 ${w.delta90dPct}%，${w.delta90dPct! <= -5 ? '下降明显，建议排查食欲与健康' : '轻微回落'}`,
    });
  } else if (w.trend === 'flat') {
    signals.push({ id: 'weight-trend', level: 'ok', text: '体重平稳，保持现有喂养节奏' });
  } else {
    signals.push({ id: 'weight-no-data', level: 'warn', text: '还没有体重记录，建议先记录一次基线体重' });
  }

  // 体温
  if (t && t.outOfRange) {
    signals.push({
      id: 'temp-out-of-range',
      level: 'danger',
      text: `最近一次体温 ${t.latest}℃（${t.latestDate}），超出正常范围 ${t.normalRange[0]}–${t.normalRange[1]}℃，建议复测或就医`,
    });
  } else if (t) {
    signals.push({ id: 'temp-ok', level: 'ok', text: `最近体温 ${t.latest}℃，处于正常范围` });
  }

  // 排便
  if (p && (p.softCount7d > 0 || (p.avg7d != null && p.avg7d >= 4))) {
    signals.push({
      id: 'poop-soft',
      level: 'warn',
      text: `近7天有 ${p.softCount7d} 次软便（均分 ${p.avg7d}），注意饮食过渡与饮水`,
    });
  } else if (p && p.avg7d != null && p.avg7d <= 2) {
    signals.push({
      id: 'poop-hard',
      level: 'warn',
      text: `近7天排便偏硬（均分 ${p.avg7d}），建议增加饮水与纤维摄入`,
    });
  } else if (p) {
    signals.push({ id: 'poop-ok', level: 'ok', text: '近期排便性状正常' });
  }

  // 疫苗 / 驱虫
  for (const o of d.overdue) {
    signals.push({
      id: `${o.kind}-overdue`,
      level: 'danger',
      text: `「${o.title}」已过期 ${Math.abs(o.daysLeft)} 天（原定 ${o.dueDate}），请尽快补种/补驱`,
    });
  }
  for (const s of d.dueSoon) {
    signals.push({
      id: `${s.kind}-due-soon`,
      level: 'warn',
      text: `「${s.title}」还有 ${s.daysLeft} 天到期（${s.dueDate}），记得提前预约`,
    });
  }
  if (d.dewormStale && d.overdue.every((o) => o.kind !== 'deworm')) {
    signals.push({
      id: 'deworm-stale',
      level: 'warn',
      text: d.lastDeworm
        ? `距上次驱虫已 ${d.lastDeworm.daysAgo} 天，建议安排一次驱虫`
        : '还没有驱虫记录，建议尽快安排',
    });
  }

  // 活跃度
  if (a.daysSinceLastRecord != null && a.daysSinceLastRecord > 60) {
    signals.push({
      id: 'stale-profile',
      level: 'warn',
      text: `已 ${a.daysSinceLastRecord} 天没有新健康记录，建议更新档案`,
    });
  }

  // 按严重程度排序，danger 在前；展示取前 3 条，全部信号保留给 summary 参考
  const order = { danger: 0, warn: 1, ok: 2 } as const;
  signals.sort((x, y) => order[x.level] - order[y.level]);

  const anyDanger = signals.some((s) => s.level === 'danger');
  const score = scoreOf(signals);
  const top = signals[0];
  const summary =
    top && top.level !== 'ok'
      ? top.text
      : signals.length > 0
        ? '各项指标平稳，继续保持~'
        : '健康数据还很少，多记录一些档案后我会更懂 TA~';

  return {
    summary,
    score,
    priority: anyDanger ? 'P0' : 'P1',
    signals: signals.slice(0, 3),
    generatedAt: new Date().toISOString(),
    source: 'mock',
  };
}
