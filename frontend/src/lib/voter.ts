const VOTER_KEY = "basyss-voter-id"

/** Un UUID v4 al azar (sin `crypto.randomUUID`, que pide un origen seguro). */
const randomUuid = () => {
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

/** La marca de este celular para votar el MVP del público (E12.6): un identificador al
 * azar que se genera la primera vez y queda guardado. No dice nada de quien vota; el
 * servidor guarda solo su huella. Aparte del id de la mesa del planillero. */
export function voterId(): string {
  let id = localStorage.getItem(VOTER_KEY)
  if (!id) {
    id = randomUuid()
    localStorage.setItem(VOTER_KEY, id)
  }
  return id
}
