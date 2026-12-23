import { create } from "zustand";

/** Conversation state lives here so it survives moving between pages. */
export const useChatStore = create((set) => ({
  documentId: null, // null = search every document
  messages: [],
  setDocumentId: (documentId) => set({ documentId }),
  addMessage: (message) =>
    set((state) => ({ messages: [...state.messages, message] })),
  clear: () => set({ messages: [] }),
}));
