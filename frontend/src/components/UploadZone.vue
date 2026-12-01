<template>
  <section
    class="overflow-hidden rounded-xl border bg-white shadow-sm transition"
    :class="isDragging ? 'border-blue-500 ring-2 ring-blue-500/20' : 'border-slate-200'"
    @dragover.prevent="isDragging = true"
    @dragleave.prevent="isDragging = false"
    @drop.prevent="onDrop"
  >
    <!-- Panel Toolbar -->
    <div class="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-200 bg-slate-50/60 px-4 py-2.5">
      <div class="flex items-center gap-2">
        <h2 class="text-sm font-semibold text-slate-900">现场照片</h2>
        <span
          v-if="photos.length"
          class="rounded-md bg-slate-200/80 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-slate-700"
        >
          {{ photos.length }}
        </span>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <!-- Mode Segmented Switch -->
        <div class="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
          <button
            type="button"
            class="rounded-md px-2.5 py-1 font-medium transition"
            :class="
              activeTab === 'api'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            "
            @click="activeTab = 'api'"
          >
            API 识别
          </button>
          <button
            type="button"
            class="rounded-md px-2.5 py-1 font-medium transition"
            :class="
              activeTab === 'relay'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            "
            @click="activeTab = 'relay'"
          >
            JSON 导入
          </button>
        </div>

        <!-- Crop Aspect Selector -->
        <select
          :value="cropMode"
          aria-label="裁剪画幅"
          class="h-8 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 focus:border-blue-500 focus:outline-none"
          @change="$emit('update:cropMode', $event.target.value)"
        >
          <option value="auto_aspect">画幅: 智能 4:3/16:9</option>
          <option value="4:3">画幅: 4:3</option>
          <option value="16:9">画幅: 16:9</option>
          <option value="free">画幅: 自由</option>
        </select>

        <!-- Primary API Recognize Button -->
        <button
          v-if="activeTab === 'api'"
          type="button"
          :disabled="!photos.length || recognizing || !(apiEnabled || mockAi)"
          class="inline-flex h-8 items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-45"
          @click="$emit('recognize-all')"
        >
          <svg
            v-if="recognizing"
            class="h-3.5 w-3.5 animate-spin"
            fill="none"
            viewBox="0 0 24 24"
          >
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="3" />
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v3a5 5 0 00-5 5H4z" />
          </svg>
          <span>
            {{ recognizing ? `识别中 ${recognizeDone}/${photos.length}` : '开始识别' }}
          </span>
        </button>
      </div>
    </div>

    <!-- Linear Progress Bar -->
    <div v-if="recognizing" class="h-0.5 w-full bg-slate-100">
      <div
        class="h-full bg-blue-600 transition-all duration-300"
        :style="{ width: `${photos.length ? Math.round((recognizeDone / photos.length) * 100) : 0}%` }"
      />
    </div>

    <div class="p-4">
      <!-- Empty Dropzone -->
      <label
        v-if="!photos.length"
        class="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50/50 px-4 py-6 text-center transition hover:border-blue-400 hover:bg-blue-50/30"
      >
        <input
          type="file"
          multiple
          accept="image/*,.heic,.heif"
          class="hidden"
          @change="onFileChange"
        />
        <svg class="mb-1.5 h-6 w-6 text-slate-400" fill="none" stroke="currentColor" stroke-width="1.6" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
        </svg>
        <p class="text-xs font-medium text-slate-700">
          {{ uploading ? '上传中...' : '点击或拖拽上传照片' }}
        </p>
        <p class="mt-0.5 text-[11px] text-slate-400">JPG / PNG / HEIC · ≤ {{ maxUploadMb }}MB</p>
      </label>

      <!-- Compact Thumbnail Strip + Inline Add Tile -->
      <div v-else class="grid grid-cols-4 gap-2 sm:grid-cols-6 md:grid-cols-8 lg:grid-cols-10">
        <div
          v-for="p in photos"
          :key="p.photo_id"
          class="group relative overflow-hidden rounded-lg border border-slate-200 bg-slate-100"
        >
          <img :src="p.url" :alt="p.filename" class="aspect-square w-full object-cover" />
          <span
            class="absolute left-1 top-1 rounded bg-slate-900/75 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-white"
          >
            {{ p.photo_index }}
          </span>
          <button
            type="button"
            title="移除"
            class="absolute right-1 top-1 flex h-4 w-4 items-center justify-center rounded-full bg-slate-900/75 text-[11px] text-white opacity-90 transition hover:bg-rose-600 sm:opacity-0 sm:group-hover:opacity-100"
            @click="$emit('remove-photo', p.photo_id)"
          >
            ×
          </button>
          <div class="truncate bg-white px-1.5 py-0.5 text-[10px] text-slate-500" :title="p.filename">
            {{ p.filename }}
          </div>
        </div>

        <!-- Inline Add More Photos Tile -->
        <label
          class="flex aspect-square cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50 text-slate-500 transition hover:border-blue-400 hover:bg-blue-50/40 hover:text-blue-600"
        >
          <input
            type="file"
            multiple
            accept="image/*,.heic,.heif"
            class="hidden"
            @change="onFileChange"
          />
          <span class="text-lg leading-none">+</span>
          <span class="mt-1 text-[10px] font-medium">{{ uploading ? '上传中' : '添加' }}</span>
        </label>
      </div>

      <!-- API Unconfigured Notice -->
      <div
        v-if="activeTab === 'api' && !(apiEnabled || mockAi)"
        class="mt-3 rounded-lg border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-800"
      >
        未配置 API Key，请在 <code>.env</code> 中配置 <code>GEMINI_API_KEY</code>，或切换至「JSON 导入」。
      </div>

      <!-- JSON Relay Panel -->
      <div v-if="activeTab === 'relay'" class="mt-3 space-y-2.5 border-t border-slate-100 pt-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs">
            <button
              type="button"
              class="rounded-md px-2.5 py-1 font-medium transition"
              :class="relayTarget === 'gemini' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'"
              @click="relayTarget = 'gemini'"
            >
              Gemini
            </button>
            <button
              type="button"
              class="rounded-md px-2.5 py-1 font-medium transition"
              :class="relayTarget === 'chatgpt' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'"
              @click="relayTarget = 'chatgpt'"
            >
              ChatGPT
            </button>
          </div>

          <div class="flex items-center gap-1.5">
            <button
              type="button"
              :disabled="!photos.length"
              class="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              @click="copyPrompt"
            >
              {{ copied ? '✓ 已复制' : '复制 Prompt' }}
            </button>
            <button
              type="button"
              class="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50"
              @click="showPromptPreview = !showPromptPreview"
            >
              {{ showPromptPreview ? '收起' : '预览' }}
            </button>
          </div>
        </div>

        <pre
          v-if="showPromptPreview"
          class="max-h-44 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-[11px] text-slate-700"
        >{{ currentPrompt || '请先上传照片' }}</pre>

        <textarea
          v-model="rawJson"
          rows="4"
          placeholder="粘贴返回的 JSON"
          class="w-full rounded-lg border border-slate-200 bg-slate-50/50 p-2.5 font-mono text-xs text-slate-800 focus:border-blue-500 focus:bg-white focus:outline-none"
        />

        <div class="flex items-center justify-between gap-2">
          <button
            type="button"
            :disabled="!photos.length"
            class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-50 disabled:opacity-40"
            @click="fillDemoJson"
          >
            示例数据
          </button>

          <button
            type="button"
            :disabled="!rawJson.trim() || parsingJson"
            class="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-45"
            @click="submitJson"
          >
            {{ parsingJson ? '解析中...' : '解析裁剪' }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  photos: { type: Array, default: () => [] },
  prompts: { type: Object, default: () => ({ gemini: '', chatgpt: '' }) },
  cropMode: { type: String, default: 'auto_aspect' },
  uploading: Boolean,
  parsingJson: Boolean,
  recognizing: Boolean,
  recognizeDone: { type: Number, default: 0 },
  apiEnabled: Boolean,
  apiProvider: { type: String, default: 'none' },
  mockAi: Boolean,
  maxUploadMb: { type: Number, default: 20 },
})

const emit = defineEmits([
  'upload-files',
  'remove-photo',
  'import-json',
  'recognize-all',
  'update:cropMode',
])

const isDragging = ref(false)
const activeTab = ref(props.apiEnabled || props.mockAi ? 'api' : 'relay')
const relayTarget = ref('gemini')
const showPromptPreview = ref(false)
const copied = ref(false)
const rawJson = ref('')

watch(
  () => props.apiEnabled || props.mockAi,
  (ready) => {
    if (ready) activeTab.value = 'api'
  },
)

const currentPrompt = computed(() => props.prompts?.[relayTarget.value] || '')

function onFileChange(e) {
  const files = Array.from(e.target.files || [])
  if (files.length) emit('upload-files', files)
  e.target.value = ''
}

function onDrop(e) {
  isDragging.value = false
  const files = Array.from(e.dataTransfer?.files || [])
  if (files.length) emit('upload-files', files)
}

async function copyPrompt() {
  if (!currentPrompt.value) return
  try {
    await navigator.clipboard.writeText(currentPrompt.value)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch {
    showPromptPreview.value = true
  }
}

function fillDemoJson() {
  if (!props.photos.length) return
  const demoItems = props.photos.map((p) => ({
    photo_index: p.photo_index,
    item_no: '',
    size: '32*22*18cm',
    ctns: 5,
    pcs_per_ctn: 24,
    unit: 'pcs',
    price: 12.5,
    cbm: 0.045,
    weight: 8.2,
    box_2d: [150, 220, 620, 780],
    text_box_2d: [650, 260, 860, 740],
  }))
  rawJson.value = JSON.stringify({ items: demoItems }, null, 2)
}

function submitJson() {
  if (!rawJson.value.trim()) return
  const fmt = relayTarget.value === 'gemini' ? 'gemini_yx' : 'auto'
  emit('import-json', { rawText: rawJson.value, coordFormat: fmt })
}
</script>
