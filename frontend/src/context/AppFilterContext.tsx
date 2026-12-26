import React, { createContext, useContext, useState } from 'react';
import type { DataOriginMode, DateRangeOption } from '../types';

interface AppFilterContextValue {
  originMode: DataOriginMode;
  setOriginMode: (m: DataOriginMode) => void;
  dateRange: DateRangeOption;
  setDateRange: (r: DateRangeOption) => void;
  buildingId: number | null;
  setBuildingId: (id: number | null) => void;
  searchQuery: string;
  setSearchQuery: (q: string) => void;
}

const AppFilterContext = createContext<AppFilterContextValue | null>(null);

export const AppFilterProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [originMode, setOriginMode] = useState<DataOriginMode>('ALL');
  const [dateRange, setDateRange] = useState<DateRangeOption>('all');
  const [buildingId, setBuildingId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState('');

  return (
    <AppFilterContext.Provider
      value={{
        originMode,
        setOriginMode,
        dateRange,
        setDateRange,
        buildingId,
        setBuildingId,
        searchQuery,
        setSearchQuery,
      }}
    >
      {children}
    </AppFilterContext.Provider>
  );
};

export function useAppFilters(): AppFilterContextValue {
  const ctx = useContext(AppFilterContext);
  if (!ctx) throw new Error('useAppFilters must be used inside AppFilterProvider');
  return ctx;
}
