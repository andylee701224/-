# 中華精測 2026 年度形象片 ｜ Storyboard Preview Design

## Brand

- Product: CHPT 中華精測科技
- Tagline: 精微之尺，定義時代運算 / Precision Defines the Era of Computing
- Mood: Dark premium, cinematic, restrained, engineering authority

## Palette

| Token       | Hex       | Use                                                   |
| ----------- | --------- | ----------------------------------------------------- |
| bg-void     | `#05080F` | Deepest background, S02/S09 negative space            |
| bg-space    | `#0B1320` | Default scene background (deep space blue)            |
| panel       | `#14213D` | Card / panel / exploded layer fill                    |
| titanium    | `#1B263B` | Secondary surface, grid lines                         |
| line        | `#2A3A55` | Hairlines, wireframe edges                            |
| mist        | `#778DA9` | Tertiary text, technical labels                       |
| silver      | `#E0E1DD` | Primary text                                          |
| white       | `#FFFFFF` | Headlines, peak emphasis                              |
| accent-cyan | `#2EC4B6` | AI / data flow / probe signal (primary accent)        |
| accent-gold | `#FCA311` | ESG energy / probe tip reflection (sparing highlight) |
| signal-red  | `#E5383B` | Error / pre-correction state (S06 only)               |

Rule: cyan and gold never appear in the same beat at full intensity. Red is allowed only inside the S06 error-curve correction moment, never elsewhere.

## Typography

- Display headline: `Inter`, weight 800, tracking -0.02em, size 96–140px
- Body / VO subtitle: `Inter`, weight 500, size 28–36px, line-height 1.45
- Technical label / data: `JetBrains Mono`, weight 500, size 18–22px, uppercase tracking 0.08em
- Number columns: `font-variant-numeric: tabular-nums`

## Corners & Density

- Border radius: 2px on panels, 0 on technical labels, 50% on dot indicators
- Spacing scale: 8 / 16 / 24 / 40 / 64 / 96 / 160 px
- Scene padding: 96px vertical / 160px horizontal

## Depth

- Flat fills + single subtle radial glow per scene (not stacked shadows)
- Glow color follows the scene's primary accent (cyan or gold)
- No drop shadows on text

## Motion signature

- Easing vocabulary: `power3.out` (primary entrance), `expo.out` (hero reveal), `power2.inOut` (transition), `sine.inOut` (ambient pulse)
- Hold beats use `sine.inOut` micro-drift (±4px) on hero elements, never autoplay loops
- Transition: full-bleed cyan or black veil wipe, 0.6–0.9s

## Avoid

- Generic blue (`#3b82f6`), neon purple, hot magenta
- Drop shadows, blur halos that bleed into adjacent elements
- Decorative green leaves, globe with sparkles, abstract glowing orbs as AI metaphors
- More than one accent color per scene at peak intensity
- Linear full-bleed gradients on the dark background (use radial)
