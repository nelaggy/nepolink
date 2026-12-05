/**
 * Deterministic realistic portraits, cover banner gradients, and company
 * monogram badges for NepoLink's LinkedIn-faithful UI.
 */

export interface AvatarFallbackPalette {
  bg: string
  text: string
  ring: string
}

export interface CompanyBadgeMeta {
  name: string
  monogram: string
  bgClass: string
  textClass: string
  accentHex: string
}

/** Curated portrait assignments for headline cast members so demos always look crisp. */
const CURATED_PORTRAITS: Record<string, { gender: 'women' | 'men'; index: number }> = {
  // Hero personas & Vance family
  usr_chloe_vance: { gender: 'women', index: 44 },
  usr_op_viktor: { gender: 'women', index: 63 },
  usr_elena_rostova: { gender: 'women', index: 65 },
  usr_dave_miller: { gender: 'men', index: 32 },
  usr_richard_vance: { gender: 'men', index: 52 },
  usr_uncle_stripe: { gender: 'men', index: 52 },
  usr_priya_nair: { gender: 'women', index: 79 },
  usr_tessa_vance: { gender: 'women', index: 26 },
  usr_marcus_vance: { gender: 'men', index: 22 },
  usr_diana_vance: { gender: 'women', index: 50 },
  usr_arthur_vance: { gender: 'men', index: 75 },
  usr_catherine_vance: { gender: 'women', index: 68 },
  usr_sofia_alvarez: { gender: 'women', index: 33 },
  usr_cousin_design: { gender: 'women', index: 26 },

  // Company executives & key figures
  usr_stripe_ceo: { gender: 'women', index: 47 },
  usr_apex_ceo: { gender: 'men', index: 46 },
  usr_exec_loomis: { gender: 'men', index: 46 },
  usr_meridian_ceo: { gender: 'men', index: 41 },
  usr_vanguard_ceo: { gender: 'women', index: 54 },
  usr_loomis_ceo: { gender: 'men', index: 64 },
  usr_vanguard_hm: { gender: 'men', index: 41 },
  usr_stranger_brad: { gender: 'men', index: 18 },
}

const FEMALE_FIRST_NAMES = new Set([
  'chloe',
  'elena',
  'priya',
  'tessa',
  'diana',
  'catherine',
  'sofia',
  'claire',
  'hannah',
  'nadia',
  'maya',
  'zoe',
  'rachel',
  'simone',
  'aria',
  'mina',
  'ivy',
  'hailey',
  'camille',
  'farah',
  'clara',
  'grace',
  'nora',
  'evelyn',
  'miriam',
  'paloma',
  'ananya',
  'iris',
  'tess',
  'victoria',
  'phoebe',
  'sienna',
  'jade',
  'kylie',
  'sandra',
  'olivia',
  'emma',
  'ava',
  'isabella',
  'mia',
  'charlotte',
  'amelia',
  'harper',
  'amelie',
  'elizabeth',
  'natasha',
  'katya',
  'svetlana',
  'anya',
  'linda',
  'sarah',
  'emily',
  'lauren',
  'jessica',
  'ashley',
  'megan',
  'audrey',
])

const FALLBACK_PALETTES: AvatarFallbackPalette[] = [
  { bg: '#dbeafe', text: '#1e40af', ring: '#bfdbfe' },
  { bg: '#e0e7ff', text: '#3730a3', ring: '#c7d2fe' },
  { bg: '#d1fae5', text: '#065f46', ring: '#a7f3d0' },
  { bg: '#ccfbf1', text: '#115e59', ring: '#99f6e4' },
  { bg: '#fef3c7', text: '#92400e', ring: '#fde68a' },
  { bg: '#e2e8f0', text: '#334155', ring: '#cbd5e1' },
]

/** LinkedIn-inspired restrained executive cover banners. */
const COVER_GRADIENTS: string[] = [
  'linear-gradient(135deg, #a0b4b7 0%, #bfd3d6 45%, #d9e5e7 100%)',
  'linear-gradient(135deg, #1b365d 0%, #2c5282 55%, #4a7ba7 100%)',
  'linear-gradient(135deg, #2d3748 0%, #4a5568 55%, #718096 100%)',
  'linear-gradient(135deg, #0a66c2 0%, #2563eb 52%, #60a5fa 100%)',
  'linear-gradient(135deg, #1e3a5f 0%, #2b6cb0 55%, #81a1c1 100%)',
  'linear-gradient(135deg, #234e52 0%, #2c7a7b 55%, #81e6d9 100%)',
  'linear-gradient(135deg, #312e81 0%, #4338ca 55%, #818cf8 100%)',
  'linear-gradient(135deg, #3f4e4f 0%, #5c7070 55%, #a2b5b5 100%)',
]

function hashString(input: string): number {
  let hash = 2166136261
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return hash >>> 0
}

function inferGender(userId: string, name?: string): 'women' | 'men' {
  const curated = CURATED_PORTRAITS[userId]
  if (curated) {
    return curated.gender
  }
  if (name) {
    const cleaned = name
      .replace(/^(dr|mr|ms|mrs|prof)\.?\s+/i, '')
      .trim()
    const first = cleaned.split(/\s+/)[0]?.toLowerCase() ?? ''
    if (FEMALE_FIRST_NAMES.has(first)) {
      return 'women'
    }
  }
  return 'men'
}

/**
 * Returns a deterministic realistic portrait URL for any user ID / name.
 * Always pair with `<Avatar />` so `onError` cleanly falls back to initials offline/jsdom.
 */
export function getUserPortraitUrl(userId: string, name?: string): string {
  const curated = CURATED_PORTRAITS[userId]
  if (curated) {
    return `https://randomuser.me/api/portraits/${curated.gender}/${curated.index}.jpg`
  }

  const gender = inferGender(userId, name)
  const seed = userId || name || 'nepolink_user'
  const idx = (hashString(seed) % 88) + 1
  return `https://randomuser.me/api/portraits/${gender}/${idx}.jpg`
}

export function getUserInitials(name: string): string {
  const cleaned = name
    .replace(/^(dr|mr|ms|mrs|prof)\.?\s+/i, '')
    .trim()
  if (!cleaned) return 'NL'
  const parts = cleaned.split(/\s+/).filter(Boolean)
  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase()
  }
  return `${parts[0][0] ?? ''}${parts[parts.length - 1][0] ?? ''}`.toUpperCase()
}

export function getUserFallbackColors(userId: string, name?: string): AvatarFallbackPalette {
  const idx = hashString(userId || name || 'default') % FALLBACK_PALETTES.length
  return FALLBACK_PALETTES[idx]
}

export function getUserBannerGradient(userId: string, name?: string): string {
  const idx = hashString(`banner:${userId || name || 'default'}`) % COVER_GRADIENTS.length
  return COVER_GRADIENTS[idx]
}

const KNOWN_COMPANIES: Record<string, CompanyBadgeMeta> = {
  stripe: {
    name: 'Stripe',
    monogram: 'S',
    bgClass: 'bg-indigo-600',
    textClass: 'text-white',
    accentHex: '#4f46e5',
  },
  'apex cloud': {
    name: 'Apex Cloud',
    monogram: 'AC',
    bgClass: 'bg-sky-600',
    textClass: 'text-white',
    accentHex: '#0284c7',
  },
  'meridian ai': {
    name: 'Meridian AI',
    monogram: 'M',
    bgClass: 'bg-emerald-600',
    textClass: 'text-white',
    accentHex: '#059669',
  },
  'vanguard bio': {
    name: 'Vanguard Bio',
    monogram: 'VB',
    bgClass: 'bg-teal-600',
    textClass: 'text-white',
    accentHex: '#0d9488',
  },
  'loomis capital': {
    name: 'Loomis Capital',
    monogram: 'LC',
    bgClass: 'bg-slate-800',
    textClass: 'text-white',
    accentHex: '#1e293b',
  },
}

const FALLBACK_COMPANY_STYLES: Array<{ bgClass: string; textClass: string; accentHex: string }> = [
  { bgClass: 'bg-[#0a66c2]', textClass: 'text-white', accentHex: '#0a66c2' },
  { bgClass: 'bg-slate-700', textClass: 'text-white', accentHex: '#334155' },
  { bgClass: 'bg-indigo-700', textClass: 'text-white', accentHex: '#4338ca' },
  { bgClass: 'bg-teal-700', textClass: 'text-white', accentHex: '#0f766e' },
]

export function getCompanyBadge(companyName?: string | null): CompanyBadgeMeta {
  const normalized = (companyName ?? '').trim()
  if (!normalized) {
    return {
      name: 'Independent',
      monogram: 'IN',
      bgClass: 'bg-slate-500',
      textClass: 'text-white',
      accentHex: '#64748b',
    }
  }

  const exact = KNOWN_COMPANIES[normalized.toLowerCase()]
  if (exact) {
    return exact
  }

  const words = normalized.split(/\s+/).filter(Boolean)
  const monogram =
    words.length >= 2
      ? `${words[0][0] ?? ''}${words[1][0] ?? ''}`.toUpperCase()
      : normalized.slice(0, 2).toUpperCase()

  const style = FALLBACK_COMPANY_STYLES[hashString(normalized) % FALLBACK_COMPANY_STYLES.length]
  return {
    name: normalized,
    monogram,
    ...style,
  }
}
