import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect } from "react"

import { api, AUTH_EVENT, migrateStoredKey } from "@/lib/api"

/** Who this browser is signed in as (GET /auth/me), re-checked whenever sign-in state changes. */
export function useSession() {
  const qc = useQueryClient()
  useEffect(() => {
    // Signed in, out or switched: drop every cached answer from the previous session and refetch.
    const onChange = () => void qc.resetQueries()
    window.addEventListener(AUTH_EVENT, onChange)
    return () => window.removeEventListener(AUTH_EVENT, onChange)
  }, [qc])
  return useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      await migrateStoredKey()
      return api.me()
    },
    retry: false,
    staleTime: 60_000,
  })
}
