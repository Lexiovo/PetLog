import { useCallback, useEffect, useRef, useState } from 'react';

interface AsyncState<T> {
  data: T | null;
  loading: boolean; // 仅首次加载为 true(骨架屏)
  refreshing: boolean; // deps/dataVersion 驱动的后台重取，保留旧 data 不闪骨架
  error: string | null;
  reload: () => void;
}

/**
 * 通用异步数据加载 hook。
 * 首次加载走 loading(骨架屏)；之后 deps 变化 / reload() 触发「后台刷新」——
 * 保留上一次的 data、只置 refreshing，避免每次编辑后全 App 骨架闪烁。
 */
export function useAsync<T>(
  fetcher: () => Promise<T>,
  deps: unknown[] = [],
  enabled = true,
): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const loadedOnce = useRef(false);

  // fetcher 通常是内联箭头函数，用 deps 控制刷新时机。
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fetcher, deps);

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const first = !loadedOnce.current;
    if (first) setLoading(true);
    else setRefreshing(true);
    setError(null);
    run()
      .then((res) => {
        if (alive) setData(res);
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '加载失败');
      })
      .finally(() => {
        if (!alive) return;
        loadedOnce.current = true;
        setLoading(false);
        setRefreshing(false);
      });
    return () => {
      alive = false;
    };
  }, [run, tick, enabled]);

  const reload = useCallback(() => setTick((t) => t + 1), []);

  return { data, loading, refreshing, error, reload };
}
