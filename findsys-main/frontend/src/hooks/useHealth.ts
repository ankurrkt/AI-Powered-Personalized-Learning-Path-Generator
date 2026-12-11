import { useEffect, useState } from 'react'
import { api } from '../services/api'
import type { HealthStatus } from '../types/api'

type HealthState = { status: 'loading' } | { status: 'ready'; data: HealthStatus } | { status: 'error'; message: string }

export function useHealth(): HealthState {
  const [state, setState] = useState<HealthState>({ status: 'loading' })

  useEffect(() => {
    let active = true
    api.health()
      .then((data) => { if (active) setState({ status: 'ready', data }) })
      .catch((error: unknown) => {
        if (active) setState({ status: 'error', message: error instanceof Error ? error.message : 'Unable to check service status.' })
      })
    return () => { active = false }
  }, [])

  return state
}
