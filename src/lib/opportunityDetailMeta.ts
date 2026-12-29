import type { Opportunity } from '../data/mockData'
import { heroImage } from './opportunityDetail'

/** Small helper kept separate so pages can set social metadata without UI imports. */
export function resolveHeroImageForMetadata(opp: Opportunity): string | null {
  return heroImage(opp)?.src ?? null
}
