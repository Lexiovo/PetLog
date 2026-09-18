/**
 * 真实 LLM 调用的 prompt 组装（OpenAI 兼容 messages 格式）。
 * mock 与真实调用共用 stats 输出，保证两边看到的输入一致。
 */
import {
  activityStats,
  dueStats,
  HealthInsightInput,
  poopStats,
  tempStats,
  weightStats,
} from './stats';

export interface ChatMessage {
  role: 'system' | 'user';
  content: string;
}

const SYSTEM_PROMPT = [
  '你是一位资深宠物健康顾问，擅长从体重、体温、排便、疫苗与驱虫记录中发现风险并给出可执行建议。',
  '只输出 JSON 对象，不要输出任何其他文字或代码块标记，结构必须是：',
  '{"summary": "一句话总体评价(中文,60字内)", "score": 0到10的数字(一位小数), "priority": "P0或P1", "signals": [{"id": "英文短横线id", "level": "ok|warn|danger", "text": "一句话信号(中文,40字内)"}]}',
  '规则：signals 最多 3 条，按严重程度降序；存在 danger 信号时 priority 必须是 P0，否则 P1；score 越高越健康。',
].join('\n');

export function buildMessages(input: HealthInsightInput): ChatMessage[] {
  const w = weightStats(input);
  const t = tempStats(input);
  const p = poopStats(input);
  const d = dueStats(input);
  const a = activityStats(input);

  const recent = [...input.records]
    .sort((x, y) => y.date.localeCompare(x.date))
    .slice(0, 20)
    .map((r) => ({
      kind: r.kind,
      title: r.title,
      date: r.date,
      ...(r.tempC != null ? { tempC: r.tempC } : {}),
      ...(r.stoolScore != null ? { stoolScore: r.stoolScore } : {}),
      ...(r.dewormScope ? { dewormScope: r.dewormScope } : {}),
      ...(r.nextDueDate ? { nextDueDate: r.nextDueDate } : {}),
      ...(r.note ? { note: r.note } : {}),
    }));

  const payload = {
    pet: input.pet,
    today: input.today,
    stats: { weight: w, temp: t, poop: p, due: d, activity: a },
    recentRecords: recent,
  };

  return [
    { role: 'system', content: SYSTEM_PROMPT },
    { role: 'user', content: JSON.stringify(payload) },
  ];
}
