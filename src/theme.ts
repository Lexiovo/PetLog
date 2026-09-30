/**
 * 设计变量：暖白 + 陶土珊瑚（warm white / terracotta coral / lifestyle）。
 *
 * 色板纪律：**只有三个色相角色** —— 暖白（bg/neutralSoft）、白（card）、陶土珊瑚（brand）。
 * 例外仅一处：`ok` 的 #10B981 只允许出现在「在线 / 已连接 / 正常 / 同步成功」这类
 * **极小面积语义小圆点**上，不得作为主色、按钮色、卡片背景或导航色。
 * 其余 `warn` / `danger` / `accent` 等语义位一律回落到陶土珊瑚的深浅，
 * 不引入第四种色相；中性墨色仅用于文字与分隔线。
 * 颜色 / 圆角 / 阴影 / 字号集中管理，改一处全局生效。
 */
import { Platform, TextStyle, ViewStyle } from 'react-native';

/** 陶土珊瑚深浅阶梯（同色相，仅明度变化）。 */
const terracotta = {
  deep: '#A04C3F', // 深陶土：正文强调 / 危险 / 小字对比
  base: '#C86B4D', // 主陶土珊瑚：按钮 / 选中 / 强调 / 图表折线
  light: '#D08A72', // 浅陶土：次级强调
  soft: '#F0DDD5', // 浅珊瑚背景：提示区域 / 弱强调
  tint: '#F6E7E1', // 极浅提示背景
  line: '#E9D0C8', // 陶土描边
};

/** 语义状态绿：仅限极小面积状态小圆点（在线 / 已连接 / 正常 / 同步成功）。 */
export const statusOk = '#10B981';

export const colors = {
  // —— 品牌：陶土珊瑚 ——
  brand: terracotta.base,
  brandDeep: terracotta.deep,
  brandLight: terracotta.light,
  brandSoft: terracotta.soft,
  brandTint: terracotta.tint,
  brandLine: terracotta.line,

  // —— 中性：深炭褐墨 + 暖白 + 白 ——
  ink: '#23201D',
  ink2: '#8D8580',
  ink3: '#B8B3AE',

  neutralSoft: '#F1ECE7',
  line: '#EDE7E2',

  bg: '#FBF9F5',
  card: '#FFFFFF',

  // —— 深色媒体区（摄像头 / 全屏）——
  media: '#2D2822',

  // —— 语义位别名：warn / danger 回落陶土珊瑚深浅 ——
  // 仅作兼容保留；新代码请直接用上面的 brand* 名，避免误以为是别的色相。
  accent: terracotta.base,
  accentSoft: terracotta.soft,
  accentLight: terracotta.line,

  warn: terracotta.base,
  warnSoft: terracotta.tint,
  warnBorder: terracotta.line,

  danger: terracotta.deep,
  dangerSoft: terracotta.soft,
  dangerBorder: terracotta.line,

  /** 正常 / 在线 / 已连接：仅限小圆点、状态标记或极小图标。 */
  ok: statusOk,
};

export const radius = {
  sm: 12,
  md: 16,
  lg: 22,
  xl: 28,
  pill: 999,
};

export const spacing = {
  screenH: 18,
  cardPad: 16,
  gap: 12,
};

/** 字号阶梯：大标题走编辑风，正文偏舒展。 */
export const type: Record<string, TextStyle> = {
  display: { fontSize: 32, fontWeight: '800', color: colors.ink, letterSpacing: -0.4 },
  title: { fontSize: 22, fontWeight: '800', color: colors.ink },
  section: { fontSize: 18, fontWeight: '800', color: colors.ink },
  cardTitle: { fontSize: 16, fontWeight: '700', color: colors.ink },
  body: { fontSize: 14, color: colors.ink2, lineHeight: 21 },
  meta: { fontSize: 12, color: colors.ink3 },
};

/** 手写涂鸦体：站酷快乐体（ZCOOL KuaiLe），App 启动时由 expo-font 注册同名字重。
 *  覆盖中英混排——系统脚本字体没有中文字形，中文会掉回黑体，便签感就没了。 */
export const fontHand = 'ZCOOLKuaiLe';

/** 编辑风衬线：参考图大标题用的字体（可乐的日记 / 档案）。 */
export const fontSerif = Platform.select({
  ios: 'Georgia',
  android: 'serif',
  default: 'Georgia, "Songti SC", "Noto Serif SC", serif',
}) as string;

export const font = Platform.select({
  ios: 'System',
  android: 'sans-serif',
  default: 'system-ui',
});

/** 卡片阴影：接近纸感，阴影极轻。 */
export const shadow: ViewStyle =
  Platform.select({
    ios: {
      shadowColor: '#5B4636',
      shadowOffset: { width: 0, height: 6 },
      shadowOpacity: 0.06,
      shadowRadius: 14,
    },
    android: { elevation: 2 },
    default: { boxShadow: '0 6px 20px rgba(91,70,54,.06)' },
  }) ?? {};

export const shadowLg: ViewStyle =
  Platform.select({
    ios: {
      shadowColor: '#5B4636',
      shadowOffset: { width: 0, height: 14 },
      shadowOpacity: 0.12,
      shadowRadius: 26,
    },
    android: { elevation: 8 },
    default: { boxShadow: '0 14px 40px rgba(91,70,54,.12)' },
  }) ?? {};
