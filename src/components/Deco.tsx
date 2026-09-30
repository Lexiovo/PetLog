/**
 * 手绘装饰件：参考图里那套「手写便签 + 涂鸦下划线 + 线稿猫咪」的品牌温度。
 * 全部用 react-native-svg 描边画出来，不依赖图片资源。
 */
import React from 'react';
import { StyleProp, Text, TextStyle, View, ViewStyle } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { colors, fontHand } from '../theme';

/** 涂鸦下划线：wave（波浪）/ swoosh（一笔回勾）/ bar（短粗色条，标题下的那道）。 */
export function Squiggle({
  width = 120,
  height = 12,
  variant = 'swoosh',
  color = colors.ink,
  strokeWidth = 2,
  style,
}: {
  width?: number;
  height?: number;
  variant?: 'wave' | 'swoosh' | 'bar';
  color?: string;
  strokeWidth?: number;
  style?: StyleProp<ViewStyle>;
}) {
  const d =
    variant === 'wave'
      ? 'M2 8c9-7 17 5 26-1s17 5 26-1 17 5 26-1 17 5 26-1'
      : variant === 'bar'
        ? 'M4 6h112'
        : 'M3 8c20 5 44-5 68-5 15 0 30 3 43 7';
  return (
    <View style={[{ width, height }, style]}>
      <Svg width={width} height={height} viewBox="0 0 120 12">
        <Path
          d={d}
          stroke={color}
          strokeWidth={variant === 'bar' ? Math.max(strokeWidth, 4) : strokeWidth}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
      </Svg>
    </View>
  );
}

/** 手写便签：斜体手写体 + 一笔回勾下划线，对应参考图右上角那几句话。 */
export function HandNote({
  text,
  color = colors.ink2,
  size = 15,
  align = 'left',
  underline = true,
  underlineVariant = 'swoosh',
  style,
}: {
  text: string;
  color?: string;
  size?: number;
  align?: 'left' | 'right' | 'center';
  underline?: boolean;
  underlineVariant?: 'wave' | 'swoosh';
  style?: StyleProp<ViewStyle>;
}) {
  /** 涂鸦下划线跟最长一行对齐：全角按 1em、半角按 0.52em 估宽（比 text.length 准）。 */
  const lineWidth = (line: string) =>
    [...line].reduce((w, ch) => w + (ch.charCodeAt(0) > 0x2e7f ? size : size * 0.52), 0);
  const squiggleW = Math.min(Math.max(...text.split('\n').map(lineWidth)) + 16, 168);

  return (
    <View
      style={[
        { alignItems: align === 'right' ? 'flex-end' : align === 'center' ? 'center' : 'flex-start' },
        style,
      ]}
    >
      <Text
        style={
          {
            fontFamily: fontHand,
            fontSize: size,
            color,
            lineHeight: size * 1.55,
            textAlign: align,
          } as TextStyle
        }
      >
        {text}
      </Text>
      {underline ? (
        <Squiggle
          width={squiggleW}
          height={10}
          variant={underlineVariant}
          color={color}
          strokeWidth={1.8}
          style={{ marginTop: -2, opacity: 0.85 }}
        />
      ) : null}
    </View>
  );
}

/** 品牌猫头标记（logo 用）。 */
export function CatMark({ size = 30, color = colors.ink }: { size?: number; color?: string }) {
  return (
    <View style={{ width: size, height: size }}>
      <Svg width={size} height={size} viewBox="0 0 24 24">
        <Path
          d="M6.2 10.2 5 4.2 10.2 7.5M17.8 10.2 19 4.2 13.8 7.5M5.2 12c0-3.3 3-5.8 6.8-5.8s6.8 2.5 6.8 5.8-3 6.3-6.8 6.3S5.2 15.3 5.2 12z"
          stroke={color}
          strokeWidth={1.7}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
        <Path
          d="M9.3 11.6h.01M14.7 11.6h.01"
          stroke={color}
          strokeWidth={2.2}
          strokeLinecap="round"
          fill="none"
        />
        <Path
          d="M12 13.4v1.1M10.1 15.6c.6.7 1.2 1 1.9 1s1.3-.3 1.9-1"
          stroke={color}
          strokeWidth={1.5}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
      </Svg>
    </View>
  );
}

export type DoodleVariant = 'sleep' | 'eat' | 'peek' | 'sit' | 'stretch';

/** 线稿猫咪涂鸦：sleep 蜷睡 / eat 吃饭 / peek 探头 / sit 坐姿 / stretch 伸懒腰。 */
export function DoodleCat({
  variant = 'sleep',
  width = 132,
  height,
  color = colors.ink,
  strokeWidth = 2,
  style,
}: {
  variant?: DoodleVariant;
  width?: number;
  height?: number;
  color?: string;
  strokeWidth?: number;
  style?: StyleProp<ViewStyle>;
}) {
  const box: Record<DoodleVariant, { w: number; h: number; d: string[] }> = {
    sleep: {
      w: 120,
      h: 80,
      d: [
        // 蜷起的身体
        'M16 60c0-19 15-34 38-34 21 0 36 11 40 24 2 8-4 15-15 15H28c-8 0-12-2-12-5z',
        // 头 + 耳
        'M20 44c-4-2-7-8-3-13 4-4 11-3 15 2',
        'M18 33l-4-11 12 7',
        // 闭眼 + 呼吸
        'M25 40c1.6 1.7 4.3 1.7 5.9 0',
        // 尾巴
        'M92 52c9 5 18-2 18-11 0-7-6-11-11-8',
        // 爪
        'M44 60c0-3.5 3.5-6 7-6',
        // zzz
        'M52 18h8l-8 9h8M66 8h7l-7 8h7',
      ],
    },
    eat: {
      w: 130,
      h: 84,
      d: [
        // 碗
        'M6 60h50',
        'M11 60c0 9 9 16 20 16s20-7 20-16',
        // 猫头探向碗
        'M66 34c0-13 11-22 24-22s24 9 24 22-11 24-24 24',
        'M76 16 70 3l15 9',
        'M104 13l8-11 2 15',
        'M84 36c1.7 2.2 5.4 2.2 7.1 0',
        // 胡须
        'M64 42h14M64 49h14',
        // 咔嚓两笔
        'M2 40l-5-5M12 32l-3-7M24 29v-8',
      ],
    },
    peek: {
      w: 120,
      h: 70,
      d: [
        // 台沿
        'M4 58h112',
        // 探出来的头
        'M28 58c0-17 12-30 32-30s32 13 32 30',
        'M37 32 32 15l18 11',
        'M83 32l5-17-18 11',
        // 眼睛 + 鼻
        'M50 46h.01M70 46h.01',
        'M60 52c1.2 1.7 3.6 1.7 4.8 0',
      ],
    },
    sit: {
      w: 100,
      h: 90,
      d: [
        // 坐姿身体
        'M32 84c0-22 8-38 18-46 6-5 14-5 20 0 10 8 18 24 18 46',
        // 头
        'M38 32c0-11 8-19 18-19s18 8 18 19-8 20-18 20-18-9-18-20z',
        'M42 16l-5-12 13 7',
        'M74 16l5-12-13 7',
        // 眼 + 嘴
        'M48 30h.01M68 30h.01',
        'M56 38c1.4 1.8 4.2 1.8 5.6 0',
        // 前爪
        'M42 84c0-5 4-9 9-9M67 84c0-5-4-9-9-9',
        // 尾巴
        'M86 78c10 2 16-4 15-12',
      ],
    },
    stretch: {
      w: 160,
      h: 80,
      d: [
        // 主轮廓：鼻尖→脸→双耳→拱背→尾巴大 C 卷（一气呵成）
        'M11 65c-1-12 3-24 15-29l-2-19 16 16 10-18 6 19',
        'M58 34c16-3 30 1 37 11 7-10 21-18 35-15 15 4 23 18 18 31-5 12-22 15-33 8-8-5-8-14-1-17',
        // 肚皮线：下巴→后腰
        'M13 64c19 7 45 7 71-2 5-2 9-6 11-11',
        // 眯眼 + 嘴
        'M25 44c1.5 1.6 4 1.6 5.5 0',
        'M22 52c1.6 1.8 4.2 1.8 5.8 0',
        // 前爪
        'M33 68c0-4.5 4-8 9-8',
        // 背上两道小闪光线
        'M116 5l3 13M129 11l3 12',
      ],
    },
  };

  const b = box[variant];
  const h = height ?? (width * b.h) / b.w;
  return (
    <View style={[{ width, height: h }, style]}>
      <Svg width={width} height={h} viewBox={`0 0 ${b.w} ${b.h}`}>
        {b.d.map((d, i) => (
          <Path
            key={i}
            d={d}
            stroke={color}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        ))}
      </Svg>
    </View>
  );
}

/**
 * 空状态小景：伸懒腰的小猫 + 一句话，把「还没有内容」说得有点温度。
 * 用在列表/卡片空态，居中排布。
 */
export function EmptyHint({
  text,
  width = 118,
  color = colors.ink3,
  size = 13,
  style,
}: {
  text: string;
  /** 小猫宽度（高度按比例自适应）。 */
  width?: number;
  color?: string;
  size?: number;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View style={[{ alignItems: 'center', paddingVertical: 10 }, style]}>
      <DoodleCat variant="stretch" width={width} color={color} strokeWidth={1.9} />
      <Text style={{ fontSize: size, color, textAlign: 'center', marginTop: 6, lineHeight: size * 1.6 }}>
        {text}
      </Text>
    </View>
  );
}
