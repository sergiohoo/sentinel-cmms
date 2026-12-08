import { computed, onMounted, onUnmounted, ref } from 'vue'

const onlineState = ref(typeof navigator === 'undefined' ? true : navigator.onLine)
let listenerCount = 0

function updateOnlineState() {
  if (typeof navigator !== 'undefined') {
    onlineState.value = navigator.onLine
  }
}

function bindWindowListeners() {
  if (typeof window === 'undefined') return
  window.addEventListener('online', updateOnlineState)
  window.addEventListener('offline', updateOnlineState)
}

function unbindWindowListeners() {
  if (typeof window === 'undefined') return
  window.removeEventListener('online', updateOnlineState)
  window.removeEventListener('offline', updateOnlineState)
}

export function useOnlineStatus() {
  onMounted(() => {
    if (listenerCount === 0) {
      bindWindowListeners()
    }
    listenerCount += 1
    updateOnlineState()
  })

  onUnmounted(() => {
    listenerCount = Math.max(0, listenerCount - 1)
    if (listenerCount === 0) {
      unbindWindowListeners()
    }
  })

  return {
    isOnline: computed(() => onlineState.value),
  }
}
