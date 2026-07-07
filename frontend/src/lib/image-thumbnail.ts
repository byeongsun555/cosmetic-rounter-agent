/**
 * 이미지를 작은 썸네일 data URL로 변환.
 *
 * 근거: 원본 이미지(1~5MB)를 base64로 localStorage에 저장하면 한도(~5MB)를
 *       이미지 한두 장으로 초과한다. 채팅 미리보기에는 작은 썸네일로 충분하므로
 *       canvas로 리사이즈 + JPEG 압축하여 수십 KB 수준으로 줄인다.
 */
const MAX_DIMENSION = 512 // 썸네일 최대 변 길이(px) — 미리보기 화질 ↑, ~20KB
const JPEG_QUALITY = 0.7

export async function createImageThumbnail(file: File): Promise<string> {
  const objectUrl = URL.createObjectURL(file)
  try {
    const img = await loadImage(objectUrl)

    const scale = Math.min(1, MAX_DIMENSION / Math.max(img.width, img.height))
    const w = Math.round(img.width * scale)
    const h = Math.round(img.height * scale)

    const canvas = document.createElement("canvas")
    canvas.width = w
    canvas.height = h
    const ctx = canvas.getContext("2d")
    if (!ctx) {
      // canvas 미지원 시 원본 data URL 폴백 (드문 케이스)
      return await fileToDataUrl(file)
    }
    ctx.drawImage(img, 0, 0, w, h)
    return canvas.toDataURL("image/jpeg", JPEG_QUALITY)
  } catch {
    // 디코딩 실패 시 원본 data URL 폴백
    return await fileToDataUrl(file)
  } finally {
    URL.revokeObjectURL(objectUrl)
  }
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = reject
    img.src = src
  })
}

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.readAsDataURL(file)
  })
}
