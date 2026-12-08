import { createContext, useContext } from 'react';

/**
 * La conversación está a la vista. Con el chat cerrado su panel sigue montado,
 * pero oculto: lo que hay dentro no debe actuar como si el cliente lo viera.
 */
export const ConversationShown = createContext(true);

export const useConversationShown = () => useContext(ConversationShown);
