/**
 * 轻量图标：用 emoji 字形渲染，与全站 emoji 视觉语言一致，无需 SVG 依赖。
 * 仅 Sheet/Toast 等少数组件强依赖它（关闭 x、Toast 前缀图标）；
 * 屏幕内多数图标仍直接用 emoji 文本。size→字号，color→文字色，strokeWidth 忽略。
 */
import React from 'react';
import { StyleProp, Text, TextStyle } from 'react-native';

const GLYPHS = {
  x: '✕',
  check: '✓',
  plus: '＋',
  trash: '🗑️',
  edit: '✏️',
  sparkles: '✨',
  camera: '📸',
  mic: '🎙️',
  bell: '🔔',
  play: '▶',
  calendar: '📅',
  weight: '⚖️',
  share: '📤',
  image: '🖼️',
  paw: '🐾',
  // 导航 / 页头等具名图标（仍以 emoji 呈现，与全站视觉一致）
  home: '🏠',
  film: '🎬',
  clipboard: '📋',
  user: '👤',
  settings: '⚙️',
  upload: '⬆️',
  'chevron-right': '›',
  mail: '✉️',
  lock: '🔒',
} as const;

export type IconName = keyof typeof GLYPHS;

export function Icon({
  name,
  size = 18,
  color,
  strokeWidth: _strokeWidth,
  style,
}: {
  // 具名图标走 GLYPHS；其余字符串(多为 emoji 字形)原样渲染。
  name: IconName | (string & {});
  size?: number;
  color?: string;
  strokeWidth?: number; // 兼容旧调用，emoji 版本忽略
  style?: StyleProp<TextStyle>;
}) {
  const glyph = (GLYPHS as Record<string, string>)[name] ?? name;
  return (
    <Text
      allowFontScaling={false}
      style={[{ fontSize: size * 0.92, lineHeight: size * 1.1, color, textAlign: 'center' }, style]}
    >
      {glyph}
    </Text>
  );
}
