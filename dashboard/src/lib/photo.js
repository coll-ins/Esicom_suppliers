// Read a photo file, shrink it on this device, and return a JPEG data URL to upload.
// Small files upload fast on a phone network and load fast in the items list.
export function photoDataUrl(file, max = 1000) {
  return new Promise((resolve, reject) => {
    if (!file || !file.type.startsWith('image/')) {
      reject(new Error('Choose a JPG, PNG or WebP photo.'))
      return
    }
    if (file.size > 25 * 1024 * 1024) {
      reject(new Error('That photo is too big. Use one under 25 MB.'))
      return
    }
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      URL.revokeObjectURL(url)
      const scale = Math.min(1, max / Math.max(img.naturalWidth || 1, img.naturalHeight || 1))
      const w = Math.max(1, Math.round(img.naturalWidth * scale))
      const h = Math.max(1, Math.round(img.naturalHeight * scale))
      const canvas = document.createElement('canvas')
      canvas.width = w
      canvas.height = h
      canvas.getContext('2d').drawImage(img, 0, 0, w, h)
      resolve(canvas.toDataURL('image/jpeg', 0.82))
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('That photo could not be read. Try another one.'))
    }
    img.src = url
  })
}
