const PRESETS_KEY = 'aqe_template_presets_v1'

export const FIELD_OPTIONS = [
  { value: 'ignore', label: '忽略 / 不写入' },
  { value: 'keep_formula', label: '保留模板原公式' },
  { value: 'image', label: '产品图片 (居中嵌入)' },
  { value: 'item_no', label: '货号 (Item NO.)' },
  { value: 'size', label: '尺寸 (Size)' },
  { value: 'ctns', label: '箱数 (CTNS)' },
  { value: 'pcs_per_ctn', label: '装箱数 (PCS-CTN)' },
  { value: 'unit', label: '单位 (UNIT)' },
  { value: 'price', label: '单价 (PRICE)' },
  { value: 'cbm', label: '体积 (CBM)' },
  { value: 'weight', label: '重量 (G.W)' },
]

export function loadPresets() {
  try {
    const raw = localStorage.getItem(PRESETS_KEY)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export function savePreset(preset) {
  const list = loadPresets().filter((p) => p.name !== preset.name)
  list.unshift({ ...preset, updatedAt: Date.now() })
  localStorage.setItem(PRESETS_KEY, JSON.stringify(list.slice(0, 20)))
  return list
}

export function deletePreset(name) {
  const list = loadPresets().filter((p) => p.name !== name)
  localStorage.setItem(PRESETS_KEY, JSON.stringify(list))
  return list
}
