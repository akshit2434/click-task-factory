# click task factory: brand

Used by the submission deck (`deck/`) and the demo video. Keep everything here concrete; if something is not listed, leave it out.

## Name and wordmark

- Name: **click task factory** (always lowercase in the wordmark; "click task factory" in running text).
- Wordmark: `click/task-factory` set in JetBrains Mono, weight 700, letter-spacing -0.02em. `click/` in Paper at 55% opacity, `task-factory` in full Paper on Ink (or full Ink on Paper).
- Lockup: wordmark followed by a reward chip `1.0` (see motif) at cap height, 0.5em gap.
- Team line under it in Inter 500: `Langचेन`. Never stretch, outline, add gradients or shadows.

## Colours (only these)

| Role | Name | Hex | Use |
|---|---|---|---|
| Background, text | Ink | `#0E1116` | dark slides, body text on light |
| Background, text | Paper | `#F4F1EA` | light slides, text on Ink |
| Pass, reward 1.0 | Signal | `#1FBF75` | passing gates, oracle 1.0, key numbers |
| Fail, reward 0.0 | Flare | `#FF5A36` | nop 0.0, killed mutants, breakers, failures |

Greys are Ink at 60% (`#6E7176` on Paper) and Paper at 55% (`#8F8F8C` on Ink). One accent per element: a number is Signal or Flare, never both. Signal and Flare never touch as fills.

## Type

- Display: **Space Grotesk** 600/700 (`deck/fonts/SpaceGrotesk.ttf`, OFL). Headlines, big numbers. Tracking -0.02em.
- Text: **Inter** 400/500 (`deck/fonts/Inter.ttf`, OFL). Captions, labels, body.
- Code and file names only: **JetBrains Mono** 400/700 (`deck/fonts/JetBrainsMono.ttf`, OFL).
- Scale on a 1280x720 slide (video 1920x1080: multiply by 1.5): headline 48, big number 120, subhead 24, body 20, caption 15, code 16. Max 2 sizes besides the headline per slide.
- Headlines are full sentences that state the point, sentence case, no full stop, max 9 words.

## Motif: the reward track

The idea is "a task is a package that must go from 0.0 to 1.0 through gates".

- **Reward chip**: a pill with a mono number, `0.0` in Flare outline, `1.0` in Signal fill with Ink text. Used for nop/oracle and as the wordmark accent.
- **Track**: a 2px horizontal line from `0.0` (left) to `1.0` (right). Gates are short vertical ticks (2x16px) on the track; a passed gate is Signal, a failed gate is Flare, a gate not reached is grey.
- **Package**: a square with a 2px outline and a folded corner cut (top right, 12% of the side), holding the task id in mono. Packages move along the track in the video; on slides they stand still at 1.0.
- Grid: 12 columns, 72px outer margin, 24px gutter, 8px spacing unit. Everything snaps.

## Diagrams

- Boxes: 2px outline, 6px radius, no fill or Paper-on-Ink tint (Ink 6%). Labels in Inter 500, file names under them in JetBrains Mono at caption size.
- Arrows: 2px, straight or one right angle, open chevron head. No curves, no shadows, no icons, no gradients.
- Only real stages and files (`prepare.py`, `gates.py` ...). No "AI engine" or cloud clip-art boxes.
- Loops are drawn as a dashed bracket in Flare under the stages they repeat, labelled with the limit ("max 3 repairs").

## Code and terminal screenshots

- Real output only, never mocked. Crop to the lines that matter (max 14 lines).
- Frame: Ink background, 16px padding, 8px radius, no window chrome or traffic lights; JetBrains Mono 16px, Paper text.
- Highlight one thing per shot: a 2px Signal underline (pass) or Flare underline (fail) on the line that proves the point.
- Browser screenshots (the HTML report) sit on Paper with a 1px Ink 15% outline, no device frame.

## Voice

Plain English, short. Numbers over adjectives. No emoji, no em dashes, no words like revolutionary, seamless, state of the art.
