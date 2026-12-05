<template>
  <!-- Password Gate -->
  <div
    v-if="appConfig.auth_required && !appConfig.authenticated"
    class="flex min-h-screen items-center justify-center p-4"
  >
    <form
      class="w-full max-w-xs rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      @submit.prevent="submitLogin"
    >
      <div class="mb-4 flex items-center gap-2.5">
        <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
          <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M3 10h18M3 14h18M10 3v18M5 3h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2z" />
          </svg>
        </div>
        <h1 class="text-base font-semibold text-slate-900">订货单工作台</h1>
      </div>
      <input
        v-model="loginPassword"
        type="password"
        placeholder="访问密码"
        class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
      />
      <p v-if="loginError" class="mt-2 text-xs text-rose-600">{{ loginError }}</p>
      <button
        type="submit"
        class="mt-3 w-full rounded-lg bg-blue-600 py-2 text-sm font-semibold text-white hover:bg-blue-700"
      >
        登录
      </button>
    </form>
  </div>

  <!-- Main Workspace -->
  <div v-else class="min-h-screen pb-10">
    <!-- Top Application Bar -->
    <header class="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div class="mx-auto flex h-14 max-w-[1400px] items-center justify-between gap-3 px-4">
        <div class="flex items-center gap-2.5">
          <div class="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
            <svg class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M3 10h18M3 14h18M10 3v18M5 3h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2z" />
            </svg>
          </div>
          <h1 class="text-sm font-semibold tracking-tight text-slate-900 sm:text-base">订货单工作台</h1>
          <span
            v-if="appConfig.api_enabled || appConfig.mock_ai"
            class="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 sm:inline-flex"
          >
            <span class="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            {{ appConfig.mock_ai ? 'Mock' : appConfig.api_provider.toUpperCase() }}
          </span>
        </div>

        <div class="flex items-center gap-2">
          <button
            type="button"
            class="inline-flex h-8 max-w-[200px] items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            @click="showTplModal = true"
          >
            <svg class="h-3.5 w-3.5 shrink-0 text-emerald-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
            </svg>
            <span class="truncate">{{ tplConfig.uploadedTemplateName || tplConfig.templateId }}</span>
          </button>

          <button
            type="button"
            class="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            @click="resetSession"
          >
            重置
          </button>

          <button
            v-if="appConfig.auth_required"
            type="button"
            class="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-600 hover:bg-slate-50"
            @click="doLogout"
          >
            退出
          </button>

          <button
            type="button"
            :disabled="!items.length || exporting"
            class="inline-flex h-8 items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-45"
            @click="handleExport"
          >
            <svg class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            <span>{{ exporting ? '导出中...' : '导出 .xlsx' }}</span>
          </button>
        </div>
      </div>
    </header>

    <main class="mx-auto max-w-[1400px] space-y-4 px-3 pt-4 sm:px-4">
      <UploadZone
        :photos="photos"
        :prompts="prompts"
        :crop-mode="cropMode"
        :uploading="uploading"
        :parsing-json="parsingJson"
        :recognizing="recognizing"
        :recognize-done="recognizeDone"
        :api-enabled="appConfig.api_enabled"
        :api-provider="appConfig.api_provider"
        :mock-ai="appConfig.mock_ai"
        :max-upload-mb="appConfig.max_upload_mb"
        @update:crop-mode="(v) => (cropMode = v)"
        @upload-files="handleUploadFiles"
        @remove-photo="handleRemovePhoto"
        @import-json="handleImportJson"
        @recognize-all="handleRecognizeAll"
      />

      <ProductTable
        :items="items"
        @open-crop="openCropModal"
        @preview-image="(url) => (previewUrl = url)"
        @delete-row="deleteRow"
        @add-blank-row="addBlankRow"
      />

      <!-- Compact Document Metadata & Export Card -->
      <section class="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50/60 px-4 py-2.5">
          <h2 class="text-sm font-semibold text-slate-900">单据信息</h2>
          <button
            type="button"
            class="text-xs font-medium text-blue-600 hover:text-blue-700"
            @click="showTplModal = true"
          >
            模板与列映射设置
          </button>
        </div>

        <div class="space-y-3 p-4">
          <div class="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div>
              <label class="mb-1 block text-[11px] font-medium text-slate-500">店面号</label>
              <input
                v-model="headerOverrides.C2"
                type="text"
                placeholder="模板默认"
                class="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label class="mb-1 block text-[11px] font-medium text-slate-500">客户名称</label>
              <input
                v-model="headerOverrides.H2"
                type="text"
                placeholder="客户名称"
                class="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label class="mb-1 block text-[11px] font-medium text-slate-500">订货日期</label>
              <input
                v-model="headerOverrides.K2"
                type="text"
                class="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs tabular-nums focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label class="mb-1 block text-[11px] font-medium text-slate-500">联系电话</label>
              <input
                v-model="headerOverrides.H3"
                type="text"
                placeholder="联系电话"
                class="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label class="mb-1 block text-[11px] font-medium text-slate-500">付款方式</label>
              <input
                v-model="headerOverrides.K3"
                type="text"
                placeholder="付款方式"
                class="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
            <div class="flex items-center gap-2">
              <label class="text-xs font-medium text-slate-500">文件名</label>
              <input
                v-model="exportFilename"
                type="text"
                class="w-52 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
              />
            </div>

            <button
              type="button"
              :disabled="!items.length || exporting"
              class="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-45"
              @click="handleExport"
            >
              {{ exporting ? '生成中...' : '导出 .xlsx' }}
            </button>
          </div>
        </div>
      </section>
    </main>

    <!-- Modals -->
    <CropModal
      v-if="sessionId"
      :visible="cropState.visible"
      :session-id="sessionId"
      :row="cropState.row"
      :saving="cropState.saving"
      @close="cropState.visible = false"
      @confirm="handleCropConfirm"
    />

    <TemplateMapperModal
      v-if="sessionId"
      :visible="showTplModal"
      :session-id="sessionId"
      :templates="templates"
      :config="tplConfig"
      :inspection="tplInspection"
      @close="showTplModal = false"
      @update-config="(c) => Object.assign(tplConfig, c)"
      @update-inspection="(i) => (tplInspection = i)"
      @templates-updated="(list) => { templates = list; notify('已设为默认模板') }"
    />

    <!-- High-res Image Lightbox -->
    <div
      v-if="previewUrl"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4"
      @click="previewUrl = ''"
    >
      <div class="relative max-h-[90vh] max-w-4xl overflow-hidden rounded-xl bg-white p-1.5 shadow-2xl" @click.stop>
        <button
          type="button"
          class="absolute right-3 top-3 flex h-7 w-7 items-center justify-center rounded-full bg-slate-900/75 text-base text-white hover:bg-slate-900"
          @click="previewUrl = ''"
        >
          ×
        </button>
        <img :src="previewUrl" alt="预览" class="max-h-[85vh] max-w-full rounded-lg object-contain" />
      </div>
    </div>

    <!-- Floating Toast -->
    <div
      v-if="banner.message"
      class="fixed bottom-5 right-5 z-50 flex max-w-md items-center gap-3 rounded-lg border px-3.5 py-2.5 text-xs shadow-lg"
      :class="
        banner.type === 'error'
          ? 'border-rose-200 bg-rose-50 text-rose-800'
          : 'border-slate-800 bg-slate-900 text-white'
      "
    >
      <span>{{ banner.message }}</span>
      <button type="button" class="opacity-70 hover:opacity-100" @click="banner.message = ''">×</button>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { api } from './api/client'
import CropModal from './components/CropModal.vue'
import ProductTable from './components/ProductTable.vue'
import TemplateMapperModal from './components/TemplateMapperModal.vue'
import UploadZone from './components/UploadZone.vue'

const appConfig = reactive({
  auth_required: false,
  authenticated: true,
  api_enabled: false,
  api_provider: 'none',
  mock_ai: false,
  max_upload_mb: 20,
})
const loginPassword = ref('')
const loginError = ref('')

const sessionId = ref('')
const photos = ref([])
const prompts = ref({ gemini: '', chatgpt: '' })
const items = ref([])
const cropMode = ref('auto_aspect')
const previewUrl = ref('')

const uploading = ref(false)
const parsingJson = ref(false)
const recognizing = ref(false)
const recognizeDone = ref(0)
const exporting = ref(false)

const banner = reactive({ type: 'success', message: '' })
let toastTimer = null

const cropState = reactive({
  visible: false,
  row: null,
  saving: false,
})

const templates = ref([])
const tplInspection = ref(null)
const showTplModal = ref(false)
const tplConfig = reactive({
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
  columnMapping: {
    B: 'item_no',
    C: 'image',
    D: 'size',
    E: 'ctns',
    F: 'pcs_per_ctn',
    G: 'keep_formula',
    H: 'unit',
    I: 'price',
    J: 'keep_formula',
    K: 'cbm',
    L: 'weight',
  },
})

const headerOverrides = reactive({
  C2: '',
  H2: '',
  K2: new Date().toISOString().slice(0, 10).replace(/-/g, '.'),
  H3: '',
  K3: '',
})
const exportFilename = ref('鑫茂家居订货单.xlsx')

function notify(message, type = 'success') {
  if (toastTimer) clearTimeout(toastTimer)
  banner.type = type
  banner.message = message
  if (type !== 'error') {
    toastTimer = setTimeout(() => {
      banner.message = ''
    }, 3500)
  }
}

function onKeyDown(e) {
  if (e.key === 'Escape' && previewUrl.value) {
    previewUrl.value = ''
  }
}

async function initWorkspace() {
  try {
    const sess = await api.createSession()
    sessionId.value = sess.session_id
    const tplRes = await api.listTemplates()
    templates.value = tplRes.templates || []
    if (templates.value.length) {
      const def = templates.value.find((t) => t.is_default) || templates.value[0]
      tplConfig.templateId = def.template_id
      const info = await api.inspectTemplate({
        sessionId: sessionId.value,
        templateId: def.template_id,
      })
      tplInspection.value = info
      tplConfig.sheetName = info.active_sheet
      tplConfig.dataStartRow = info.data_start_row
      tplConfig.preallocatedRows = info.preallocated_rows || 24
      tplConfig.columnMapping = { ...(info.suggested_mapping || {}) }
    }
  } catch (err) {
    notify(err.message, 'error')
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKeyDown)
  try {
    const cfg = await api.getConfig()
    Object.assign(appConfig, cfg)
    if (!cfg.auth_required || cfg.authenticated) {
      await initWorkspace()
    }
  } catch (err) {
    notify(err.message, 'error')
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeyDown)
  if (toastTimer) clearTimeout(toastTimer)
})

async function submitLogin() {
  loginError.value = ''
  try {
    await api.login(loginPassword.value)
    appConfig.authenticated = true
    loginPassword.value = ''
    await initWorkspace()
  } catch (err) {
    loginError.value = err.message
  }
}

async function doLogout() {
  await api.logout()
  appConfig.authenticated = false
}

async function resetSession() {
  if (sessionId.value) {
    await api.deleteSession(sessionId.value).catch(() => {})
  }
  photos.value = []
  items.value = []
  prompts.value = { gemini: '', chatgpt: '' }
  await initWorkspace()
  notify('已重置会话')
}

async function handleUploadFiles(files) {
  uploading.value = true
  try {
    const res = await api.uploadPhotos(sessionId.value, files)
    photos.value = res.photos
    prompts.value = res.prompts
    notify(`已上传 ${res.added.length} 张照片`)
  } catch (err) {
    notify(err.message, 'error')
  } finally {
    uploading.value = false
  }
}

async function handleRemovePhoto(photoId) {
  try {
    const res = await api.deletePhoto(sessionId.value, photoId)
    photos.value = res.photos
    prompts.value = res.prompts
  } catch (err) {
    notify(err.message, 'error')
  }
}

async function handleImportJson({ rawText, coordFormat }) {
  parsingJson.value = true
  try {
    const res = await api.importAiJson(sessionId.value, rawText, coordFormat, cropMode.value)
    items.value.push(...res.items)
    notify(`已导入 ${res.items.length} 条商品`)
  } catch (err) {
    notify(err.message, 'error')
  } finally {
    parsingJson.value = false
  }
}

async function handleRecognizeAll() {
  if (!photos.value.length) return
  recognizing.value = true
  recognizeDone.value = 0
  const orderedSlots = new Map()
  const failedIndices = []
  let lastError = ''
  const queue = [...photos.value]
  const concurrency = 2

  async function worker() {
    while (queue.length) {
      const photo = queue.shift()
      try {
        const res = await api.recognizePhoto(sessionId.value, photo.photo_id, {
          cropMode: cropMode.value,
        })
        orderedSlots.set(photo.photo_index, res.items || [])
      } catch (err) {
        failedIndices.push(photo.photo_index)
        lastError = err.message || '识别失败'
      } finally {
        recognizeDone.value += 1
      }
    }
  }

  try {
    await Promise.all(Array.from({ length: Math.min(concurrency, photos.value.length) }, worker))
    const merged = [...photos.value]
      .sort((a, b) => a.photo_index - b.photo_index)
      .flatMap((p) => orderedSlots.get(p.photo_index) || [])
    if (merged.length) {
      items.value.push(...merged)
    }
    if (failedIndices.length) {
      failedIndices.sort((a, b) => a - b)
      notify(`已识别 ${merged.length} 条；第 ${failedIndices.join('、')} 张失败（${lastError}），可重试或手动补录`, 'error')
    } else {
      notify(`识别完成，共 ${merged.length} 条`)
    }
  } finally {
    recognizing.value = false
  }
}

function openCropModal(row) {
  cropState.row = row
  cropState.visible = true
}

async function handleCropConfirm({ photoId, bbox, rotation, targetRowId }) {
  cropState.saving = true
  try {
    const res = await api.cropPhoto(sessionId.value, { photo_id: photoId, bbox, rotation })
    const row = items.value.find((r) => r.id === targetRowId)
    if (row) {
      row.crop_image_id = res.crop_image_id
      row.crop_url = res.crop_url
      row.bbox = res.bbox
      row.rotation = rotation
    }
    notify('裁剪已更新')
    cropState.visible = false
  } catch (err) {
    notify(err.message, 'error')
  } finally {
    cropState.saving = false
  }
}

function deleteRow(idx) {
  items.value.splice(idx, 1)
}

function addBlankRow() {
  items.value.push({
    id: `${Date.now()}-${Math.random().toString(16).slice(2, 6)}`,
    photo_id: photos.value[0]?.photo_id || null,
    photo_index: photos.value[0]?.photo_index || null,
    crop_image_id: null,
    crop_url: null,
    bbox: { x1: 0, y1: 0, x2: 1000, y2: 1000 },
    rotation: 0,
    item_no: '',
    size: '',
    ctns: null,
    pcs_per_ctn: null,
    unit: 'pcs',
    price: null,
    cbm: null,
    weight: null,
  })
}

async function handleExport() {
  exporting.value = true
  try {
    await api.exportExcel({
      session_id: sessionId.value,
      template_id: tplConfig.uploadedTemplateId ? null : tplConfig.templateId,
      uploaded_template_id: tplConfig.uploadedTemplateId,
      sheet_name: tplConfig.sheetName || null,
      data_start_row: tplConfig.dataStartRow,
      preallocated_rows: tplConfig.preallocatedRows,
      trim_unused_rows: tplConfig.trimUnusedRows,
      keep_template_item_no_if_empty: tplConfig.keepTemplateItemNoIfEmpty,
      preserve_template_row_height: tplConfig.preserveTemplateRowHeight,
      min_row_height_pt: tplConfig.minRowHeightPt,
      embed_max_px: 1200,
      column_mapping: tplConfig.columnMapping,
      header_overrides: headerOverrides,
      items: items.value,
      filename: exportFilename.value,
    })
    notify('已导出 Excel')
  } catch (err) {
    notify(err.message, 'error')
  } finally {
    exporting.value = false
  }
}
</script>
