<template>
  <section class="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
    <!-- Integrated Grid Toolbar & Inline Summary -->
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50/60 px-4 py-2.5">
      <div class="flex flex-wrap items-center gap-x-4 gap-y-1">
        <h2 class="text-sm font-semibold text-slate-900">商品明细</h2>
        <div class="flex flex-wrap items-center gap-3 text-xs tabular-nums text-slate-500">
          <span>
            <strong class="font-semibold text-slate-800">{{ items.length }}</strong> 项
          </span>
          <span class="text-slate-300">|</span>
          <span>
            箱数 <strong class="font-semibold text-slate-800">{{ formatNum(totals.ctns, 0) }}</strong>
          </span>
          <span class="text-slate-300">|</span>
          <span>
            数量 <strong class="font-semibold text-slate-800">{{ formatNum(totals.qty, 0) }}</strong>
          </span>
          <span class="text-slate-300">|</span>
          <span>
            金额 <strong class="font-semibold text-blue-600">¥{{ formatNum(totals.amount, 2) }}</strong>
          </span>
          <span class="text-slate-300">|</span>
          <span>
            CBM <strong class="font-semibold text-slate-800">{{ formatNum(totals.cbm, 3) }}</strong>
          </span>
        </div>
      </div>

      <button
        type="button"
        class="h-7 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        @click="$emit('add-blank-row')"
      >
        + 新增行
      </button>
    </div>

    <div v-if="!items.length" class="py-12 text-center text-xs text-slate-400">
      暂无商品明细
    </div>

    <div v-else class="overflow-x-auto">
      <table class="w-full min-w-[980px] border-collapse text-left text-xs">
        <thead class="border-b border-slate-200 bg-slate-50 text-[11px] font-medium text-slate-600">
          <tr>
            <th class="w-12 px-2.5 py-2 text-center">#</th>
            <th class="w-24 px-2 py-2 text-center">图片</th>
            <th class="w-28 px-2 py-2">货号</th>
            <th class="w-32 px-2 py-2">尺寸</th>
            <th class="w-20 px-2 py-2 text-right text-slate-900">
              <span class="inline-flex items-center gap-1">
                <span class="h-1.5 w-1.5 rounded-full bg-amber-500" />箱数
              </span>
            </th>
            <th class="w-20 px-2 py-2 text-right text-slate-900">
              <span class="inline-flex items-center gap-1">
                <span class="h-1.5 w-1.5 rounded-full bg-amber-500" />装箱数
              </span>
            </th>
            <th class="w-20 px-2 py-2 text-right">总数量</th>
            <th class="w-16 px-2 py-2">单位</th>
            <th class="w-24 px-2 py-2 text-right text-slate-900">
              <span class="inline-flex items-center gap-1">
                <span class="h-1.5 w-1.5 rounded-full bg-amber-500" />单价
              </span>
            </th>
            <th class="w-24 px-2 py-2 text-right">总金额</th>
            <th class="w-20 px-2 py-2 text-right">体积 CBM</th>
            <th class="w-20 px-2 py-2 text-right">重量 G.W</th>
            <th class="w-20 px-2 py-2 text-center">操作</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100 bg-white">
          <tr
            v-for="(row, idx) in items"
            :key="row.id"
            :class="duplicateReasons[row.id] ? 'bg-amber-50/40 hover:bg-amber-50/70' : 'hover:bg-slate-50/80'"
          >
            <td class="px-2.5 py-1.5 text-center tabular-nums text-slate-500">
              <div class="font-medium text-slate-700">{{ idx + 1 }}</div>
              <div v-if="row.photo_index" class="text-[10px] text-slate-400">
                P{{ row.photo_index }}
              </div>
              <span
                v-if="duplicateReasons[row.id]"
                :title="duplicateReasons[row.id]"
                class="mt-0.5 inline-block rounded bg-amber-100 px-1 py-0.5 text-[9px] font-semibold text-amber-800"
              >
                重复
              </span>
            </td>

            <!-- 4:3 Thumbnail -->
            <td class="px-2 py-1.5 text-center">
              <div
                v-if="row.crop_url || row.photo_id"
                class="group relative mx-auto h-[60px] w-20 overflow-hidden rounded-md border border-slate-200 bg-slate-50"
              >
                <button
                  type="button"
                  title="查看大图"
                  class="block h-full w-full"
                  @click="row.crop_url ? $emit('preview-image', row.crop_url) : $emit('open-crop', row)"
                >
                  <img
                    v-if="row.crop_url"
                    :src="row.crop_url"
                    alt="商品图"
                    class="h-full w-full object-contain"
                  />
                  <span v-else class="flex h-full items-center justify-center text-[10px] text-slate-400">
                    框选
                  </span>
                </button>
                <button
                  v-if="row.photo_id"
                  type="button"
                  class="absolute inset-x-0 bottom-0 bg-slate-900/75 py-0.5 text-[10px] text-white opacity-0 transition hover:bg-blue-600 group-hover:opacity-100"
                  @click.stop="$emit('open-crop', row)"
                >
                  裁剪
                </button>
              </div>
              <span v-else class="text-[11px] text-slate-300">-</span>
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model="row.item_no"
                type="text"
                placeholder="模板默认"
                class="w-full rounded border border-transparent bg-transparent px-2 py-1 text-xs text-slate-800 placeholder:text-slate-300 hover:border-slate-200 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model="row.size"
                type="text"
                class="w-full rounded border border-transparent bg-transparent px-2 py-1 text-xs text-slate-800 hover:border-slate-200 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model.number="row.ctns"
                type="number"
                step="any"
                class="w-full rounded border border-transparent bg-amber-50/40 px-2 py-1 text-right text-xs font-semibold tabular-nums text-slate-900 hover:border-amber-300 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model.number="row.pcs_per_ctn"
                type="number"
                step="any"
                class="w-full rounded border border-transparent bg-amber-50/40 px-2 py-1 text-right text-xs font-semibold tabular-nums text-slate-900 hover:border-amber-300 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-2 py-1.5 text-right font-mono tabular-nums text-slate-500">
              {{ calcQty(row) }}
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model="row.unit"
                type="text"
                class="w-full rounded border border-transparent bg-transparent px-2 py-1 text-xs text-slate-700 hover:border-slate-200 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model.number="row.price"
                type="number"
                step="any"
                class="w-full rounded border border-transparent bg-amber-50/40 px-2 py-1 text-right text-xs font-semibold tabular-nums text-slate-900 hover:border-amber-300 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-2 py-1.5 text-right font-mono font-medium tabular-nums text-blue-600">
              {{ calcAmount(row) }}
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model.number="row.cbm"
                type="number"
                step="any"
                class="w-full rounded border border-transparent bg-transparent px-2 py-1 text-right text-xs tabular-nums text-slate-700 hover:border-slate-200 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-1 py-1.5">
              <input
                v-model.number="row.weight"
                type="number"
                step="any"
                class="w-full rounded border border-transparent bg-transparent px-2 py-1 text-right text-xs tabular-nums text-slate-700 hover:border-slate-200 focus:border-blue-500 focus:bg-white focus:outline-none"
              />
            </td>

            <td class="px-2 py-1.5 text-center">
              <button
                type="button"
                class="rounded px-2 py-1 text-[11px] font-medium text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                @click="$emit('delete-row', idx)"
              >
                删除
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  items: { type: Array, default: () => [] },
})

defineEmits(['open-crop', 'delete-row', 'add-blank-row', 'preview-image'])

const duplicateReasons = computed(() => {
  const itemNoCounts = new Map()
  const fpCounts = new Map()

  const fpFor = (r) => {
    const parts = [r.size?.trim() || '', r.ctns ?? '', r.pcs_per_ctn ?? '', r.price ?? '']
    const nonEmpty = parts.filter((x) => x !== '').length
    return nonEmpty >= 2 ? parts.join('|') : ''
  }

  for (const r of props.items) {
    const code = (r.item_no || '').trim().toUpperCase()
    if (code) {
      itemNoCounts.set(code, (itemNoCounts.get(code) || 0) + 1)
    } else {
      const fp = fpFor(r)
      if (fp) fpCounts.set(fp, (fpCounts.get(fp) || 0) + 1)
    }
  }

  const reasons = {}
  for (const r of props.items) {
    const code = (r.item_no || '').trim().toUpperCase()
    if (code && (itemNoCounts.get(code) || 0) > 1) {
      reasons[r.id] = `货号 ${code} 重复`
    } else if (!code) {
      const fp = fpFor(r)
      if (fp && (fpCounts.get(fp) || 0) > 1) {
        reasons[r.id] = '参数重复'
      }
    }
  }
  return reasons
})

function num(v) {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

function calcQty(row) {
  if (row.ctns == null || row.pcs_per_ctn == null || row.ctns === '' || row.pcs_per_ctn === '') {
    return '-'
  }
  return formatNum(num(row.ctns) * num(row.pcs_per_ctn), 0)
}

function calcAmount(row) {
  if (row.ctns == null || row.pcs_per_ctn == null || row.price == null || row.price === '') {
    return '-'
  }
  return formatNum(num(row.ctns) * num(row.pcs_per_ctn) * num(row.price), 2)
}

const totals = computed(() => {
  return props.items.reduce(
    (acc, r) => {
      const qty = num(r.ctns) * num(r.pcs_per_ctn)
      acc.ctns += num(r.ctns)
      acc.qty += qty
      acc.amount += qty * num(r.price)
      acc.cbm += num(r.cbm)
      return acc
    },
    { ctns: 0, qty: 0, amount: 0, cbm: 0 },
  )
})

function formatNum(v, decimals) {
  if (!Number.isFinite(v)) return '0'
  return v.toLocaleString('zh-CN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}
</script>
