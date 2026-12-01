<template>
  <div
    v-if="visible"
    class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-3 sm:p-6"
  >
    <div class="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl">
      <div class="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <h3 class="text-sm font-semibold text-slate-900">裁剪图片</h3>
        <button
          type="button"
          class="rounded-md px-2 py-0.5 text-lg text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          @click="$emit('close')"
        >
          ×
        </button>
      </div>

      <div class="flex-1 overflow-auto bg-slate-900 p-4">
        <div class="mx-auto max-h-[58vh] w-full">
          <img
            ref="imgRef"
            :src="photoUrl"
            alt="裁剪原图"
            class="block max-h-[56vh] max-w-full"
            @load="initCropper"
          />
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50 px-4 py-3">
        <div class="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            @click="rotate(-90)"
          >
            ↺ 左转
          </button>
          <button
            type="button"
            class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            @click="rotate(90)"
          >
            ↻ 右转
          </button>
          <button
            type="button"
            class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            @click="resetFull"
          >
            整图
          </button>
          <span class="mx-1 text-slate-300">|</span>
          <button
            v-for="opt in ratioOptions"
            :key="opt.label"
            type="button"
            class="rounded-lg border px-2.5 py-1.5 text-xs font-medium transition"
            :class="
              Number.isNaN(activeRatio) && Number.isNaN(opt.value) || activeRatio === opt.value
                ? 'border-blue-600 bg-blue-50 text-blue-700'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-100'
            "
            @click="setAspect(opt.value)"
          >
            {{ opt.label }}
          </button>
        </div>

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
            :disabled="saving"
            class="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            @click="confirmCrop"
          >
            {{ saving ? '保存中...' : '保存' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import Cropper from 'cropperjs'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  visible: Boolean,
  sessionId: { type: String, required: true },
  row: { type: Object, default: null },
  saving: Boolean,
})

const emit = defineEmits(['close', 'confirm'])

const imgRef = ref(null)
let cropper = null
const activeRatio = ref(NaN)
const ratioOptions = [
  { label: '自由', value: NaN },
  { label: '4:3', value: 4 / 3 },
  { label: '16:9', value: 16 / 9 },
]

function setAspect(ratio) {
  activeRatio.value = ratio
  cropper?.setAspectRatio(ratio)
}

const photoUrl = computed(() => {
  if (!props.row?.photo_id || !props.sessionId) return ''
  return `/api/sessions/${props.sessionId}/images/${props.row.photo_id}`
})

function destroyCropper() {
  if (cropper) {
    cropper.destroy()
    cropper = null
  }
}

watch(
  () => props.visible,
  (val) => {
    if (!val) destroyCropper()
  },
)

onBeforeUnmount(destroyCropper)

function initCropper() {
  destroyCropper()
  if (!imgRef.value || !props.visible) return

  cropper = new Cropper(imgRef.value, {
    viewMode: 1,
    autoCropArea: 0.65,
    responsive: true,
    background: false,
    movable: false,
    zoomable: false,
    ready() {
      if (!cropper) return
      const initialRot = props.row?.rotation || 0
      if (initialRot) cropper.rotateTo(initialRot)

      const imgData = cropper.getImageData()
      const nw = imgData.naturalWidth || 1000
      const nh = imgData.naturalHeight || 1000
      const b = props.row?.bbox
      if (b) {
        cropper.setData({
          x: (b.x1 / 1000) * nw,
          y: (b.y1 / 1000) * nh,
          width: Math.max(20, ((b.x2 - b.x1) / 1000) * nw),
          height: Math.max(20, ((b.y2 - b.y1) / 1000) * nh),
        })
      }
    },
  })
}

function rotate(deg) {
  cropper?.rotate(deg)
}

function resetFull() {
  if (!cropper) return
  const imgData = cropper.getImageData()
  cropper.setData({
    x: 0,
    y: 0,
    width: imgData.naturalWidth,
    height: imgData.naturalHeight,
  })
}

function confirmCrop() {
  if (!cropper || !props.row) return
  const data = cropper.getData(true)
  const imgData = cropper.getImageData()
  const rot = ((Math.round(data.rotate || 0) % 360) + 360) % 360
  const rotatedW = rot === 90 || rot === 270 ? imgData.naturalHeight : imgData.naturalWidth
  const rotatedH = rot === 90 || rot === 270 ? imgData.naturalWidth : imgData.naturalHeight

  const clamp = (v) => Math.max(0, Math.min(1000, Math.round(v)))
  const x1 = clamp((data.x / rotatedW) * 1000)
  const y1 = clamp((data.y / rotatedH) * 1000)
  const x2 = clamp(((data.x + data.width) / rotatedW) * 1000)
  const y2 = clamp(((data.y + data.height) / rotatedH) * 1000)

  emit('confirm', {
    photoId: props.row.photo_id,
    bbox: { x1, y1, x2: Math.max(x1 + 20, x2), y2: Math.max(y1 + 20, y2) },
    rotation: rot,
    targetRowId: props.row.id,
  })
}
</script>
