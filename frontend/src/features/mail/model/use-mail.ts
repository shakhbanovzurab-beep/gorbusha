import { create } from "zustand";

import type { Mail, MailFolderView } from "../domain/mail";

type Config = {
  selected: Mail["id"] | null;
  folder: MailFolderView;
};

type MailStore = {
  mail: Config;
  setMail: (mail: Config) => void;
  setFolder: (folder: MailFolderView) => void;
};

const useMailStore = create<MailStore>((set) => ({
  mail: {
    selected: null,
    folder: "inbox",
  },
  setMail: (mail) => set({ mail }),
  setFolder: (folder) => set((state) => ({ mail: { ...state.mail, folder, selected: null } })),
}));

export function useMail() {
  const mail = useMailStore((state) => state.mail);
  const setMail = useMailStore((state) => state.setMail);

  return [mail, setMail] as const;
}

export function useFolder() {
  const folder = useMailStore((state) => state.mail.folder);
  const setFolder = useMailStore((state) => state.setFolder);

  return [folder, setFolder] as const;
}
