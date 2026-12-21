import { createStore } from "zustand/vanilla";

import { PREFERENCE_DEFAULTS, PREFERENCE_KEYS, type PreferenceKey, type PreferenceValueMap } from "../domain/registry";
import { applyPreference } from "./apply-preference";
import { persistPreference } from "./persist-preference";

/** Настройки раскладки этого браузера (cookie): боковая панель, ширина содержимого, шапка. */
export type PreferencesState = {
  values: PreferenceValueMap;
  isSynced: boolean;
  setPreference: <K extends PreferenceKey>(key: K, value: PreferenceValueMap[K]) => void;
  resetPreferences: () => void;
};

export const createPreferencesStore = (initialValues: Partial<PreferenceValueMap> = {}) => {
  const values: PreferenceValueMap = {
    ...PREFERENCE_DEFAULTS,
    ...initialValues,
  };

  return createStore<PreferencesState>()((set) => ({
    values,
    isSynced: false,

    setPreference: (key, value) => {
      applyPreference(key, value);
      set((state) => ({ values: { ...state.values, [key]: value } as PreferenceValueMap }));
      void persistPreference(key, value);
    },

    resetPreferences: () => {
      for (const key of PREFERENCE_KEYS) {
        const value = PREFERENCE_DEFAULTS[key];
        applyPreference(key, value);
        void persistPreference(key, value);
      }
      set({ values: { ...PREFERENCE_DEFAULTS } });
    },
  }));
};
