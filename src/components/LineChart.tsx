/**
 * 轻量折线图：用绝对定位的圆点 + 旋转的线段连接相邻点绘制，曲线下方铺陶土渐变面积。
 * 适配 web / iOS / Android。点按图表选中最近的点，顶部气泡显示数值。
 */
import React, { useState } from 'react';
import {
  GestureResponderEvent,
  LayoutChangeEvent,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import Svg, { Defs, LinearGradient, Path, Stop } from 'react-native-svg';
import { colors, radius } from '../theme';

export interface LinePoint {
  label: string; // x 轴标签，如「9月」
  value: number;
}

const PAD_TOP = 26; // 顶部留给数值气泡
const PAD_BOTTOM = 4;
const DOT = 9;
const THICK = 2.5;

export function LineChart({
  data,
  height = 150,
  unit = '',
  color = colors.brand,
}: {
  data: LinePoint[];
  height?: number;
  unit?: string;
  color?: string;
}) {
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  const n = data.length;
  const plotH = height - PAD_TOP - PAD_BOTTOM;
  const values = data.map((d) => d.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min;
  const lo = range === 0 ? min - 1 : min - range * 0.18;
  const hi = range === 0 ? max + 1 : max + range * 0.18;

  const xAt = (i: number) => (n <= 1 ? width / 2 : (i / (n - 1)) * width);
  const yAt = (v: number) => PAD_TOP + plotH * (1 - (v - lo) / (hi - lo));

  const activeIdx = active ?? n - 1; // 默认高亮最新点

  function onTouch(e: GestureResponderEvent) {
    if (n === 0 || width === 0) return;
    const x = e.nativeEvent.locationX;
    let nearest = 0;
    let best = Infinity;
    for (let i = 0; i < n; i++) {
      const d = Math.abs(xAt(i) - x);
      if (d < best) {
        best = d;
        nearest = i;
      }
    }
    setActive(nearest);
  }

  function onLayout(e: LayoutChangeEvent) {
    setWidth(e.nativeEvent.layout.width);
  }

  return (
    <View>
      <View
        style={[styles.plot, { height }]}
        onLayout={onLayout}
        onStartShouldSetResponder={() => true}
        onResponderGrant={onTouch}
        onResponderMove={onTouch}
      >
        {width > 0 && n > 0 ? (
          <>
            {/* 曲线下方渐变面积 */}
            {n >= 2 ? (
              <Svg
                width={width}
                height={height}
                style={StyleSheet.absoluteFill as object}
                viewBox={`0 0 ${width} ${height}`}
              >
                <Defs>
                  <LinearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">
                    <Stop offset="0" stopColor={color} stopOpacity="0.28" />
                    <Stop offset="1" stopColor={color} stopOpacity="0.02" />
                  </LinearGradient>
                </Defs>
                <Path
                  d={`${data
                    .map((d, i) => `${i === 0 ? 'M' : 'L'} ${xAt(i)} ${yAt(values[i])}`)
                    .join(' ')} L ${xAt(n - 1)} ${height - PAD_BOTTOM} L ${xAt(0)} ${height - PAD_BOTTOM} Z`}
                  fill="url(#areaFill)"
                />
              </Svg>
            ) : null}

            {/* 连接线段 */}
            {data.slice(0, -1).map((_, i) => {
              const x1 = xAt(i);
              const y1 = yAt(values[i]);
              const x2 = xAt(i + 1);
              const y2 = yAt(values[i + 1]);
              const len = Math.hypot(x2 - x1, y2 - y1);
              const angle = (Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI;
              return (
                <View
                  key={`seg-${i}`}
                  style={{
                    position: 'absolute',
                    left: (x1 + x2) / 2 - len / 2,
                    top: (y1 + y2) / 2 - THICK / 2,
                    width: len,
                    height: THICK,
                    borderRadius: THICK,
                    backgroundColor: color,
                    transform: [{ rotate: `${angle}deg` }],
                  }}
                />
              );
            })}

            {/* 数据点 */}
            {data.map((d, i) => {
              const on = i === activeIdx;
              return (
                <View
                  key={`dot-${i}`}
                  style={{
                    position: 'absolute',
                    left: xAt(i) - (on ? DOT : DOT - 2) / 2,
                    top: yAt(d.value) - (on ? DOT : DOT - 2) / 2,
                    width: on ? DOT : DOT - 2,
                    height: on ? DOT : DOT - 2,
                    borderRadius: DOT,
                    backgroundColor: on ? color : colors.card,
                    borderWidth: 2,
                    borderColor: color,
                  }}
                />
              );
            })}

            {/* 选中点数值气泡 */}
            {data[activeIdx] ? (
              <View
                style={[
                  styles.tip,
                  {
                    left: Math.min(Math.max(xAt(activeIdx) - 34, 0), Math.max(width - 68, 0)),
                  },
                ]}
              >
                <Text style={styles.tipVal}>
                  {data[activeIdx].value}
                  {unit}
                </Text>
                <Text style={styles.tipLabel}>{data[activeIdx].label}</Text>
              </View>
            ) : null}
          </>
        ) : null}
      </View>

      {/* x 轴首尾标签 */}
      {n > 0 ? (
        <View style={styles.axis}>
          <Text style={styles.axisText}>{data[0].label}</Text>
          <Text style={styles.axisText}>{data[n - 1].label}</Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  plot: { width: '100%', position: 'relative' },
  tip: {
    position: 'absolute',
    top: 0,
    width: 68,
    alignItems: 'center',
    backgroundColor: colors.ink,
    borderRadius: radius.md,
    paddingVertical: 4,
  },
  tipVal: { color: '#FFFFFF', fontSize: 12, fontWeight: '800' },
  tipLabel: { color: 'rgba(255,255,255,.75)', fontSize: 9 },
  axis: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 6 },
  axisText: { fontSize: 11, color: colors.ink3 },
});
