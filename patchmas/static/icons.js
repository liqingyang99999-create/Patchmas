const shapes = {
  file: '<path d="M14 2H5v20h14V7Zm0 0v6h5M8 12h8m-8 4h6"/>',
  down: '<path d="M12 3v12M7 10l5 5 5-5M4 15v5h16v-5"/>',
  next: '<path d="m9 6 6 6-6 6"/>',
  back: '<path d="M20 12H4m7-7-7 7 7 7"/>',
  scan: '<path d="M21 12a9 9 0 1 1-3-6.7L20 7m0-5v5h-5"/>',
  light: '<path d="M9 18h6m-5 3h4M9 15c0-2-3-3-3-7a6 6 0 1 1 12 0c0 4-3 5-3 7ZM1 9h1m20 0h1M3 2l1 1m16 0 1-1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.2"/>',
  stack: '<path d="m3 7 9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4"/>',
  close: '<path d="m5 5 14 14M5 19 19 5"/>',
  out: '<path d="M13 4h7v7m-8 1 8-8m-9 1H4v15h15v-7"/>',
  replay: '<path d="M3 10a9 9 0 1 1 2 8m-2-8V4m0 6h6"/><path d="m10 8 6 4-6 4z"/>',
  receipt: '<path d="M5 3h14v18l-4-2-3 2-3-2-4 2zM9 8h6m-6 4h6m-6 4h3"/>',
  ok: '<path d="m4 12 5 5L20 6"/>',
  undo: '<path d="M4 10h10a6 6 0 0 1 6 6v3M10 4l-6 6 6 6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/>',
  open: '<path d="M4 12h16M14 6l6 6-6 6"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>'
}
export function icon(key) {
  return `<svg class="ico" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${shapes[key]}</svg>`
}
