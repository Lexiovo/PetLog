import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../mock/api';
import { Pet } from '../mock/types';
import { useAuth } from './AuthContext';

interface PetContextValue {
  pets: Pet[];
  currentPet: Pet | null;
  currentPetId: string | null;
  setCurrentPetId: (id: string) => void;
  /** 全局数据版本号：任意 mutation 后 refresh() 递增，各页 useAsync 以此为 dep 自动重取。 */
  dataVersion: number;
  /** 冒泡 dataVersion，触发全 App 数据重取。 */
  refresh: () => void;
  /** 首次拉取完成（区分加载中与真空列表）。 */
  petsLoaded: boolean;
}

const PetContext = createContext<PetContextValue | null>(null);

/**
 * 全局宠物态 + 数据版本：顶部切换宠物、或任意编辑后，各页面数据随之刷新。
 * 数据隔离配套：等登录态恢复后再拉宠物列表；未登录或换账号时清空，
 * 退出后不残留上一个账号的宠物数据（表结构文档「接口和前端配套规则」第 4 条）。
 */
export function PetProvider({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const [pets, setPets] = useState<Pet[]>([]);
  const [currentPetId, setCurrentPetId] = useState<string | null>(null);
  const [dataVersion, setDataVersion] = useState(0);
  const [petsLoaded, setPetsLoaded] = useState(false);

  const refresh = useCallback(() => setDataVersion((v) => v + 1), []);

  const userId = user?.id ?? null;

  // 登录态就绪且已登录才拉取；未登录清空（退出/换账号不残留旧数据）。
  // dataVersion 变化时重新拉取；保留当前选中宠物(除非它已被删除)。
  useEffect(() => {
    if (!ready) return;
    if (!userId) {
      setPets([]);
      setCurrentPetId(null);
      return;
    }
    let alive = true;
    api.getPets().then((list) => {
      if (!alive) return;
      setPetsLoaded(true);
      setPets(list);
      setCurrentPetId((prev) =>
        prev && list.some((p) => p.id === prev) ? prev : list[0]?.id ?? null,
      );
    });
    return () => {
      alive = false;
    };
  }, [dataVersion, ready, userId]);

  const value = useMemo<PetContextValue>(
    () => ({
      pets,
      currentPetId,
      currentPet: pets.find((p) => p.id === currentPetId) ?? null,
      setCurrentPetId,
      dataVersion,
      refresh,
      petsLoaded,
    }),
    [pets, currentPetId, dataVersion, refresh, petsLoaded],
  );

  return <PetContext.Provider value={value}>{children}</PetContext.Provider>;
}

export function usePet() {
  const ctx = useContext(PetContext);
  if (!ctx) throw new Error('usePet 必须在 PetProvider 内使用');
  return ctx;
}
