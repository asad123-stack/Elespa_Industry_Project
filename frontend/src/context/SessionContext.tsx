import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";

interface SessionContextValue {
  sessionId: string | null;
  vehicleId: string | null;
  setSessionId: (sessionId: string | null) => void;
  setVehicleId: (vehicleId: string | null) => void;
  setCurrentSession: (sessionId: string, vehicleId: string) => void;
}

const SessionContext = createContext<SessionContextValue | undefined>(undefined);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [vehicleId, setVehicleId] = useState<string | null>(null);
  const setCurrentSession = useCallback(
    (nextSessionId: string, nextVehicleId: string) => {
      setSessionId(nextSessionId);
      setVehicleId(nextVehicleId);
    },
    [],
  );
  const value = useMemo(
    () => ({
      sessionId,
      vehicleId,
      setSessionId,
      setVehicleId,
      setCurrentSession,
    }),
    [sessionId, vehicleId, setCurrentSession],
  );

  return (
    <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
  );
}

export function useSession() {
  const context = useContext(SessionContext);
  if (!context) {
    throw new Error("useSession must be used within SessionProvider");
  }
  return context;
}
