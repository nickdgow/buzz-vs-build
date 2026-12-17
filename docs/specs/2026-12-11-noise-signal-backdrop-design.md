# Noise and signal backdrop: design (Dec 11, 2026)

Approved as mockup #28 after 28 rounds of HTML mockups on Dec 11
(`backdrop/design28.html` in the session scratchpad).

## Why

The page background was plain. The tagline says "Hype is noise. Code is signal.",
so the backdrop draws exactly that, in the site's own two colors: noise in talk
amber on the left, signal in building indigo on the right.

## What a visitor sees

- **Left, noise:** a sound wave of dotted vertical columns at random lengths under a
  slowly travelling outline, all one shade of amber. Column lengths change slowly.
  Hovering sends ripples out from the cursor that push the columns as they pass.
- **Right, signal:** a smooth indigo sine wave on the same center line, about the same
  height as the sound wave. As the cursor nears it, the wave glows and a soft orb of
  light rides it under the cursor.
- **The middle stays clear:** both sides fade out gradually (an eased fade about 560px
  long) before the tagline and search bar.
- **Other pages** (Categories, a topic, Our data): the backdrop fades to 40% strength
  in light mode and 45% in dark, reaches only into the side margins and gaps between
  tiles, moves at half speed, and ignores the mouse, so the data comes first.
- **Hidden** on windows narrower than 900px (phones), where there are no side margins.
- **Reduced motion:** a visitor whose device asks for less motion gets a still frame.
- Colors follow the Light/Dark choice, using `style.LIGHT` and `style.DARK`.

## Numbers (from the mockup)

| Part | Value |
| --- | --- |
| Wave columns | every 8px across the left 36% of the window; dots 1.8px, every 4px |
| Wave height | envelope 70 + 55·sin + 30·sin, × min(1.5, height/650) × 2.11, eased off at 47% of the height |
| Wave dots | amber at 55% (light) or 62% (dark) |
| Ripple | within 160px of the cursor, up to 9px |
| Sine | amplitude min(20% of height, 190px), wavelength 300px, from the middle to the right edge |
| Glow | within 90px of the wave; orb 120px across |

## How it's built

- `app/backdrop.js`: the drawing, inlined by `app/style.py` into one script (`BACKDROP`),
  injected with the theme script. It runs once per page load (Streamlit re-sends it on
  every rerun), adds a fixed canvas behind the page, and reads the theme from the
  `data-bvb-scheme` mark the theme script already sets. Page changes are read from the
  address, since Streamlit switches pages without reloading.
- CSS keeps the canvas behind Streamlit's content and hides the script's empty slot.

## Not in scope

No change to any chart, tile, or text. No new packages.
