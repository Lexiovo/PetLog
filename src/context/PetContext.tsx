import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../mock/api';
import { Pet } from '../mock/types';

interface PetContextValue {
  pets: Pet[];
  currentPet: Pet | null;
  currentPetId: string | null;
  setCurrentPetId: (id: string) => void;
  /** 全局数据版本号：任意 mutation 后 refresh() 递增，各页 useAsync 以此为 dep 自动重取。 */
  dataVersion: number;
  /** 冒泡 dataVersion，触发全 App 数据重取。 */
  refresh: () => void;
}

const PetContext = createContext<PetContextValue | null>(null);

/** 全局宠物态 + 数据版本：顶部切换宠物、或任意编辑后，各页面数据随之刷新。 */
export function PetProvider({ children }: { children: React.ReactNode }) {
  const [pets, setPets] = useState<Pet[]>([]);
  const [currentPetId, setCurrentPetId] = useState<string | null>(null);
  const [dataVersion, setDataVersion] = useState(0);

  const refresh = useCallback(() => setDataVersion((v) => v + 1), []);

  // dataVersion 变化时重新拉取宠物列表；保留当前选中宠物(除非它已被删除)。
  useEffect(() => {
    let alive = true;
    api.getPets().then((list) => {
      if (!alive) return;
      setPets(list);
      setCurrentPetId((prev) =>
        prev && list.some((p) => p.id === prev) ? prev : list[0]?.id ?? null,
      );
    });
    return () => {
      alive = false;
    };
  }, [dataVersion]);

  const value = useMemo<PetContextValue>(
    () => ({
      pets,
      currentPetId,
      currentPet: pets.find((p) => p.id === currentPetId) ?? null,
      setCurrentPetId,
      dataVersion,
      refresh,
    }),
    [pets, currentPetId, dataVersion, refresh],
  );

  return <PetContext.Provider value={value}>{children}</PetContext.Provider>;
}

export function usePet() {
  const ctx = useContext(PetContext);
  if (!ctx) throw new Error('usePet 必须在 PetProvider 内使用');
  return ctx;
}
