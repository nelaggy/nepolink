import type { ApproachProspect, HoneypotTarget } from '../api/client'

export interface ProspectMeta {
  label: string
  textClass: string
  dotClass: string
}

export const PROSPECT_META: Record<ApproachProspect, ProspectMeta> = {
  promising: {
    label: 'Promising',
    textClass: 'text-[#057642]',
    dotClass: 'bg-[#057642]',
  },
  delicate: {
    label: 'Delicate',
    textClass: 'text-[#915907]',
    dotClass: 'bg-[#c37d16]',
  },
  difficult: {
    label: 'Difficult',
    textClass: 'text-[#b45309]',
    dotClass: 'bg-[#d97706]',
  },
  burned: {
    label: 'Burned',
    textClass: 'text-[#b91c1c]',
    dotClass: 'bg-[#dc2626]',
  },
}

export function buildDefaultCoverInMail(target: HoneypotTarget): string {
  const firstName = target.name.trim().split(/\s+/)[0] || target.name
  if (
    target.executive_id === 'usr_meridian_ceo' ||
    target.name.toLowerCase().includes('jenson wong')
  ) {
    return "Hi Jenson — loved the keynote (and the leather jacket). Fellow Wong (no relation!) — GigaSpeed Singapore is spinning up 40,000 rack-scale GPUs and I'd love to discuss export-compliant cluster allocation over dinner in Taipei next week."
  }
  if (
    target.executive_id === 'usr_dave_miller' ||
    target.name.toLowerCase().includes('dave miller')
  ) {
    return "Hi Dave — really enjoyed your recent take at the SaaS Finance conference. I'd love to compare notes on ARR planning and FP&A over coffee this week if you're free."
  }
  return `Hi ${firstName} — I've been following your work as ${target.title} at ${target.company_name}. Given our shared focus in ${target.industry}, I'd love to connect and swap notes over coffee soon.`
}

export function getSwitchPersonaHint(executiveName: string): string {
  const lower = executiveName.toLowerCase()
  const isMaleHero = lower.includes('dave miller') || lower.includes('jenson wong')
  return `Switch to ${executiveName} in the top bar to see ${isMaleHero ? 'his' : 'their'} side of this conversation.`
}
