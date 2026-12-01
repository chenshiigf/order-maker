<template>
  <div
    v-if="visible"
    class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-3 sm:p-6"
  >
    <div class="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl">
      <div class="flex items-center justify-between border-b border-slate-200 px-5 py-3">
        <h3 class="text-sm font-semibold text-slate-900">模板与列映射</h3>
        <button
          type="button"
          class="rounded-md px-2 py-0.5 text-lg text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          @click="$emit('close')"
        >
          ×
        </button>
      </div>

      <div class="flex-1 space-y-4 overflow-y-auto p-5 text-xs">
        <!-- Template Source Selection -->
        <div class="grid gap-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 sm:grid-cols-2">
          <div>
            <label class="mb-1 block font-medium text-slate-700">模板文件</label>
            <select
              v-model="localConfig.templateId"
              class="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              @change="onSelectServerTemplate"
            >
              <option v-for="t in templates" :key="t.template_id" :value="t.template_id">
                {{ t.name }} ({{ t.template_id }})
              </option>
            </select>
          </div>

          <div>
            <label class="mb-1 block font-medium text-slate-700">上传 .xlsx</label>
            <div class="flex items-center gap-2">
              <label
                class="inline-flex cursor-pointer items-center rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 font-medium text-blue-700 hover:bg-blue-100"
              >
                <span>{{ uploadingTpl ? '解析中...' : '选择文件' }}</span>
                <input type="file" accept=".xlsx" class="hidden" @change="onUploadTemplate" />
              </label>
              <span v-if="localConfig.uploadedTemplateName" class="truncate text-emerald-700">
                {{ localConfig.uploadedTemplateName }}
              </span>
            </div>
          </div>
        </div>

        <!-- Sheet & Row Settings -->
        <div class="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div>
            <label class="mb-1 block font-medium text-slate-600">工作表</label>
            <select
              v-model="localConfig.sheetName"
              class="w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              @change="onSheetChange"
            >
              <option v-for="s in inspection?.sheets || []" :key="s" :value="s">{{ s }}</option>
            </select>
          </div>
          <div>
            <label class="mb-1 block font-medium text-slate-600">起始行</label>
            <input
              v-model.number="localConfig.dataStartRow"
              type="number"
              min="1"
              class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label class="mb-1 block font-medium text-slate-600">预留行</label>
            <input
              v-model.number="localConfig.preallocatedRows"
              type="number"
              min="1"
              class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </div>
          <div>
            <label class="mb-1 block font-medium text-slate-600">行高</label>
            <label class="flex items-center gap-1.5 pt-1 text-slate-700">
              <input v-model="localConfig.preserveTemplateRowHeight" type="checkbox" />
              保持原行高
            </label>
            <input
              v-if="!localConfig.preserveTemplateRowHeight"
              v-model.number="localConfig.minRowHeightPt"
              type="number"
              min="30"
              max="300"
              placeholder="最小行高 pt"
              class="mt-1.5 w-full rounded-lg border border-slate-300 px-2 py-1 text-xs"
            />
          </div>
          <div class="col-span-2 flex flex-col justify-center gap-1.5 sm:col-span-1">
            <label class="flex items-center gap-1.5 text-slate-700">
              <input v-model="localConfig.trimUnusedRows" type="checkbox" />
              删多余空行
            </label>
            <label class="flex items-center gap-1.5 text-slate-700">
              <input v-model="localConfig.keepTemplateItemNoIfEmpty" type="checkbox" />
              空货号保留原值
            </label>
          </div>
        </div>

        <!-- Column Mapping -->
        <div v-if="inspection?.columns?.length">
          <div class="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h4 class="font-semibold text-slate-800">列映射</h4>
            <div class="flex flex-wrap items-center gap-1.5">
              <select
                v-if="presets.length"
                class="rounded-lg border border-slate-300 px-2 py-1 text-xs"
                @change="applySelectedPreset($event.target.value)"
              >
                <option value="">载入方案...</option>
                <option v-for="p in presets" :key="p.name" :value="p.name">{{ p.name }}</option>
              </select>
              <input
                v-model="presetName"
                type="text"
                placeholder="方案名称"
                class="w-28 rounded-lg border border-slate-300 px-2 py-1 text-xs"
              />
              <button
                type="button"
                class="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                @click="saveCurrentPreset"
              >
                保存方案
              </button>
            </div>
          </div>

          <div class="grid gap-2 sm:grid-cols-3 md:grid-cols-4">
            <div
              v-for="col in inspection.columns"
              :key="col.col"
              class="rounded-lg border border-slate-200 bg-slate-50/60 p-2"
            >
              <div class="mb-1 flex items-center justify-between">
                <span class="font-mono font-bold text-blue-700">{{ col.col }} 列</span>
                <span class="max-w-[120px] truncate text-[11px] text-slate-500" :title="col.header">
                  {{ col.header }}
                </span>
              </div>
              <select
                v-model="localConfig.columnMapping[col.col]"
                class="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs"
              >
                <option v-for="opt in FIELD_OPTIONS" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </option>
              </select>
            </div>
          </div>
        </div>

        <!-- Template Preview Table -->
        <div v-if="inspection?.preview_rows?.length">
          <h4 class="mb-1.5 font-semibold text-slate-700">模板预览</h4>
          <div class="max-h-44 overflow-auto rounded-lg border border-slate-200">
            <table class="w-full border-collapse text-[11px]">
              <tbody>
                <tr
                  v-for="(r, rIdx) in inspection.preview_rows.slice(0, 8)"
                  :key="rIdx"
                  :class="rIdx + 1 === localConfig.dataStartRow ? 'bg-blue-50/70' : ''"
                >
                  <td class="border border-slate-200 bg-slate-100 px-2 py-1 font-mono text-slate-500">
                    {{ rIdx + 1 }}
                  </td>
                  <td
                    v-for="(val, cIdx) in r.slice(0, 12)"
                    :key="cIdx"
                    class="max-w-[110px] truncate border border-slate-200 px-2 py-1 text-slate-700"
                    :title="val"
                  >
                    {{ val }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50 px-5 py-3">
        <button
          type="button"
          :disabled="savingDefault"
          class="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-50"
          @click="saveAsDefault"
        >
          {{ savingDefault ? '保存中...' : '设为默认模板' }}
        </button>

        <div class="flex gap-2">
          <button
            type="button"
            class="rounded-lg border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            @click="$emit('close')"
          >
            取消
          </button>
          <button
            type="button"
            class="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
            @click="applyAndClose"
          >
            应用
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { api } from '../api/client'
import { FIELD_OPTIONS, loadPresets, savePreset } from '../utils/presets'

const props = defineProps({
  visible: Boolean,
  sessionId: { type: String, required: true },
  templates: { type: Array, default: () => [] },
  config: { type: Object, required: true },
  inspection: { type: Object, default: null },
})

const emit = defineEmits(['close', 'update-config', 'update-inspection', 'templates-updated'])

const uploadingTpl = ref(false)
const savingDefault = ref(false)
const presets = ref(loadPresets())
const presetName = ref('')
const localConfig = reactive({
  templateId: 'default_order.xlsx',
  uploadedTemplateId: null,
  uploadedTemplateName: '',
  sheetName: '',
  dataStartRow: 5,
  preallocatedRows: 24,
  trimUnusedRows: true,
  keepTemplateItemNoIfEmpty: true,
  preserveTemplateRowHeight: true,
  minRowHeightPt: 80,
  columnMapping: {},
})

watch(
  () => props.visible,
  (open) => {
    if (open) {
      Object.assign(localConfig, {
        ...props.config,
        columnMapping: { ...(props.config.columnMapping || {}) },
      })
      presets.value = loadPresets()
    }
  },
)

function syncFromInspection(info) {
  emit('update-inspection', info)
  localConfig.sheetName = info.active_sheet
  localConfig.dataStartRow = info.data_start_row
  localConfig.preallocatedRows = info.preallocated_rows || 1
  localConfig.columnMapping = { ...(info.suggested_mapping || {}) }
}

async function onSelectServerTemplate() {
  localConfig.uploadedTemplateId = null
  localConfig.uploadedTemplateName = ''
  const info = await api.inspectTemplate({
    sessionId: props.sessionId,
    templateId: localConfig.templateId,
  })
  syncFromInspection(info)
}

async function onSheetChange() {
  const info = await api.inspectTemplate({
    sessionId: props.sessionId,
    templateId: localConfig.uploadedTemplateId ? null : localConfig.templateId,
    sheetName: localConfig.sheetName,
  })
  if (!localConfig.uploadedTemplateId) syncFromInspection(info)
}

async function onUploadTemplate(e) {
  const file = e.target.files?.[0]
  if (!file) return
  uploadingTpl.value = true
  try {
    const info = await api.inspectTemplate({ sessionId: props.sessionId, file })
    localConfig.uploadedTemplateId = info.uploaded_template_id
    localConfig.uploadedTemplateName = file.name
    syncFromInspection(info)
  } finally {
    uploadingTpl.value = false
    e.target.value = ''
  }
}

async function saveAsDefault() {
  savingDefault.value = true
  try {
    const res = await api.saveDefaultTemplate({
      sessionId: props.sessionId,
      templateId: localConfig.uploadedTemplateId ? null : localConfig.templateId,
      uploadedTemplateId: localConfig.uploadedTemplateId,
      filename: localConfig.uploadedTemplateName,
    })
    localConfig.templateId = res.default_template_id
    localConfig.uploadedTemplateId = null
    localConfig.uploadedTemplateName = ''
    emit('templates-updated', res.templates)
  } finally {
    savingDefault.value = false
  }
}

function saveCurrentPreset() {
  const name = presetName.value.trim()
  if (!name) return
  presets.value = savePreset({
    name,
    dataStartRow: localConfig.dataStartRow,
    preallocatedRows: localConfig.preallocatedRows,
    trimUnusedRows: localConfig.trimUnusedRows,
    keepTemplateItemNoIfEmpty: localConfig.keepTemplateItemNoIfEmpty,
    preserveTemplateRowHeight: localConfig.preserveTemplateRowHeight,
    minRowHeightPt: localConfig.minRowHeightPt,
    columnMapping: { ...localConfig.columnMapping },
  })
  presetName.value = ''
}

function applySelectedPreset(name) {
  const found = presets.value.find((p) => p.name === name)
  if (!found) return
  localConfig.dataStartRow = found.dataStartRow
  localConfig.preallocatedRows = found.preallocatedRows
  localConfig.trimUnusedRows = found.trimUnusedRows
  localConfig.keepTemplateItemNoIfEmpty = found.keepTemplateItemNoIfEmpty
  localConfig.preserveTemplateRowHeight = found.preserveTemplateRowHeight ?? true
  localConfig.minRowHeightPt = found.minRowHeightPt
  localConfig.columnMapping = { ...found.columnMapping }
}

function applyAndClose() {
  emit('update-config', {
    ...localConfig,
    columnMapping: { ...localConfig.columnMapping },
  })
  emit('close')
}
</script>
