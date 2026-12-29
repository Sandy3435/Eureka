import { useEffect } from 'react'
import { useAuth } from '../context/AuthContext'
import { takePendingSave } from '../lib/pendingAction'
import { saveOpportunityForUser } from '../lib/platformStore'
import { trackEvent } from '../lib/analytics'

/**
 * Completes a save the visitor started before signing in. Runs once the
 * authenticated app shell mounts, so the opportunity never has to be found again.
 */
export default function PendingSaveRecovery() {
  const { user } = useAuth()

  useEffect(() => {
    if (!user) return
    const pendingId = takePendingSave()
    if (!pendingId) return
    saveOpportunityForUser(user.id, pendingId)
    trackEvent('opportunity_save', {
      entityType: 'opportunity',
      entityId: pendingId,
      source: 'auth_recovery',
    })
  }, [user])

  return null
}
