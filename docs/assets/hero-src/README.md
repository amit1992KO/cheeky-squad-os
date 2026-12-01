# README hero: source

`index.tsx` and `hero.css` are the scene behind `docs/assets/hero-light.png` and
`hero-dark.png`. The same scene animates; the GIF is not committed because the
README does not show it, and step 4 below rebuilds it. They are a [Stageshow](#license) scene: a React
component built on the Stageshow kit and filmed with its headless-Chrome
script. Neither the kit nor any `node_modules` lives in this repository.

## What it shows

A terminal: `/squad-os:squad-onboard`, the goal typed, then the squad card
filling seat by seat to `Seats: 5/5`, each seat a role and the folder it owns.
The goal, role names and scopes match the README card and
`examples/full-funnel-agency.md`. Kettleworks is fictional.

## Rebuild

You need Node 20.19+, Google Chrome, `ffmpeg`, and a copy of the Stageshow
skill (its folder holds `kit/`, `scripts/`, `playground/` and `package.json`).

1. Copy the skill to a scratch folder, run `npm install` there, and copy this
   folder to `examples/squad-hero/` inside it. The scene imports `../../kit`.
2. Start the playground: `node node_modules/vite/bin/vite.js playground --config playground/vite.config.ts --port 5391`.
3. Rehearse; each run must end `rehearsal passed`:

   ```sh
   U="http://127.0.0.1:5391/?capture=squad-hero"
   node scripts/film.mjs "$U" --select .ss-stage --every 500 --count 28 --gate --out shots/loop.png
   node scripts/film.mjs "$U" --select .ss-stage --dark --every 500 --count 28 --gate --out shots/loop-dark.png
   ```

4. Save the two capture scripts below into `scripts/`, then:

   ```sh
   node scripts/capture-alpha.mjs "$U" hero-light.png light
   node scripts/capture-alpha.mjs "$U" hero-dark.png dark
   DSF=2 node scripts/capture-frames.mjs "$U" frames 80 4
   cd frames
   ffmpeg -f concat -i list.txt -vf "palettegen=max_colors=128:stats_mode=diff:reserve_transparent=0" palette.png
   ffmpeg -f concat -i list.txt -i palette.png -lavfi "[0:v][1:v]paletteuse=dither=none:diff_mode=rectangle" -loop 0 ../hero.gif
   ```

Targets: stills 1660 × 880 (the 830 × 440 design at 2x) with a transparent
ground, each under 350 KB; GIF 1660 × 880, light, white ground, under 1.5 MB.
Check legibility by viewing each still scaled to 830 px wide on `#ffffff` and
`#0d1117`. There is no compact design: on a phone the README scales the 830
design down, and the `--width 390` gate fails on scale alone.

`scripts/capture-alpha.mjs` (the reduced-motion poster, transparent ground):

```js
import { launch } from './browser.mjs'
const [url, out, theme = 'light'] = process.argv.slice(2)
const browser = await launch()
const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2, reducedMotion: 'reduce', colorScheme: theme })
await page.addInitScript((theme) => { window.__stageshow = { theme } }, theme)
await page.goto(url)
const stage = page.locator('.ss-stage').first()
await stage.waitFor({ state: 'visible' })
await page.evaluate(() => document.fonts.ready)
await page.waitForTimeout(1500)
await page.screenshot({ path: out, clip: await stage.boundingBox(), omitBackground: true })
await browser.close()
```

`scripts/capture-frames.mjs` (one loop on the stage clock slowed N times,
plus an ffmpeg concat list with each frame's duration):

```js
import { mkdirSync, writeFileSync } from 'node:fs'
import { launch } from './browser.mjs'
const [url, dir, frameMs = '80', slowArg = '4'] = process.argv.slice(2)
const every = Number(frameMs), slow = Number(slowArg)
mkdirSync(dir, { recursive: true })
const browser = await launch()
const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: Number(process.env.DSF ?? 1), colorScheme: 'light' })
await page.addInitScript((slow) => { window.__stageshow = { slow } }, slow)
const cdp = await page.context().newCDPSession(page)
await cdp.send('Animation.enable')
await cdp.send('Animation.setPlaybackRate', { playbackRate: 1 / slow })
await page.goto(url)
const stage = page.locator('.ss-stage').first()
await stage.waitFor({ state: 'visible' })
const box = await stage.boundingBox()
const mark = () => page.evaluate(() => document.querySelector('[data-mark]')?.getAttribute('data-mark') ?? '')
const start = Date.now(), frames = []
let seenClear = false
for (let i = 0; i < 1000; i++) {
  await page.waitForTimeout(Math.max(0, start + i * every * slow - Date.now()))
  const t = (Date.now() - start) / slow
  const m = await mark()
  if (m === 'clear') seenClear = true
  if (seenClear && m === 'type') break // one full loop, back at the opening frame
  const file = `${String(i).padStart(4, '0')}.png`
  await page.screenshot({ path: `${dir}/${file}`, clip: box })
  frames.push({ file, t })
}
const lines = frames.flatMap((f, i) => [`file '${f.file}'`, `duration ${(((frames[i + 1]?.t ?? f.t + every) - f.t) / 1000).toFixed(3)}`])
writeFileSync(`${dir}/list.txt`, [...lines, `file '${frames.at(-1).file}'`].join('\n') + '\n')
await browser.close()
```

## Social preview

`docs/assets/social-preview.png` is the card GitHub shows when the repository is
shared: the dark still, scaled to fit 1280 x 640 with a margin, on `#0d1117`. GitHub
takes it only as an upload (Settings, General, Social preview). Rebuild it after the
dark still changes, with Python and Pillow:

```python
from PIL import Image

hero = Image.open("docs/assets/hero-dark.png").convert("RGBA")
scale = min((1280 - 96) / hero.width, (640 - 64) / hero.height)
hero = hero.resize((round(hero.width * scale), round(hero.height * scale)), Image.LANCZOS)
card = Image.new("RGBA", (1280, 640), "#0d1117")
card.alpha_composite(hero, ((1280 - hero.width) // 2, (640 - hero.height) // 2))
card.convert("RGB").save("docs/assets/social-preview.png", optimize=True)
```

## License

The images are output and carry this repository's license. `index.tsx` and
`hero.css` are adapted from Stageshow's `fade-crop` and `ai-chat` examples and
use its kit, so they also carry Stageshow's notice:

```text
MIT License

Copyright (c) 2026 Benji Taylor

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

The scene uses no third-party logo, photograph or bundled font.
