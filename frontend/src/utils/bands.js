export function buildGradientBands(g1, delta, l) {
  const safeL = Number(l)
  const safeG1 = Math.max(Number(g1), safeL)
  const safeDelta = Math.max(1, Number(delta) || 40)
  const bands = [
    {
      idx: 1,
      min: safeG1,
      max: Infinity,
      range: `>= ${safeG1}`,
      label: `第1档 (>=${safeG1})`
    }
  ]
  if (safeG1 <= safeL) return bands

  let upper = safeG1
  let idx = 2
  while (upper - safeDelta > safeL) {
    const lower = upper - safeDelta
    bands.push({
      idx,
      min: lower,
      max: upper,
      range: `${lower}–${upper - 1}`,
      label: `第${idx}档 (${lower}-${upper - 1})`
    })
    upper = lower
    idx++
  }
  bands.push({
    idx,
    min: safeL,
    max: upper,
    range: `${safeL}–${upper - 1}`,
    label: `第${idx}档 (${safeL}-${upper - 1})`
  })
  return bands
}

export function calcAutoG1(candidates, lineMin = 492) {
  if (!Array.isArray(candidates) || candidates.length === 0) return Number(lineMin)
  const sorted = [...candidates]
    .map((c) => Number(c.total_score))
    .filter((s) => !Number.isNaN(s))
    .sort((a, b) => b - a)
  if (sorted.length === 0) return Number(lineMin)
  const rankIdx = Math.max(0, Math.ceil(sorted.length * 0.1) - 1)
  return Math.max(Number(lineMin), sorted[rankIdx])
}

export const BATCH_VOL_LIMIT = {
  1: 1,
  2: 3,
  3: 6,
  4: 6
}
