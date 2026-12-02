/** Un UUIDv7 (RFC 9562): los primeros 48 bits son los milisegundos, así los ids que
 * genera la mesa se ordenan solos y el servidor sabe que son del dispositivo (E7.2). */
export function uuidv7(now = Date.now()): string {
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  let ms = now
  for (let i = 5; i >= 0; i--) {
    bytes[i] = ms % 256
    ms = Math.floor(ms / 256)
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x70
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

const DEVICE_KEY = "basyss-device-id"

/** El id de este dispositivo para la carga del partido: se genera una vez y queda. */
export function deviceId(): string {
  let id = localStorage.getItem(DEVICE_KEY)
  if (!id) {
    id = uuidv7()
    localStorage.setItem(DEVICE_KEY, id)
  }
  return id
}
