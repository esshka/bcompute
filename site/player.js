const video = document.querySelector('video')
const controls = document.querySelector('figcaption')
const toggle = controls.querySelector('button')
const seek = controls.querySelector('input')
const time = controls.querySelector('output')

function update() {
  toggle.textContent = video.paused ? '▶' : 'Ⅱ'
  toggle.setAttribute('aria-label', video.paused ? 'Play recording' : 'Pause recording')
  seek.value = video.currentTime
  time.value = video.currentTime.toFixed(1) + ' / ' + Number(seek.max).toFixed(1) + ' s'
}

function togglePlayback() {
  if (video.paused) video.play().catch(update)
  else video.pause()
}

video.controls = false
controls.hidden = false
video.addEventListener('loadedmetadata', () => {
  seek.max = video.duration
  update()
})
for (const event of ['play', 'pause', 'timeupdate']) video.addEventListener(event, update)
toggle.addEventListener('click', togglePlayback)
video.addEventListener('click', togglePlayback)
seek.addEventListener('input', () => {
  video.currentTime = Number(seek.value)
})
video.addEventListener('error', () => {
  controls.hidden = true
  video.controls = true
})
