# 3D Look-Dev & Realism Checklist (Native Blender EEVEE)

Load this reference when lighting, shading, or dressing grounded native Blender EEVEE sets (distilled from `@cryptowluha`'s 20 realism cards plus Blender destruction physics). Apply selectively per shot to lift realism without bloating render time.

## 1. Lighting & Atmosphere

- **Lower the Sun (#6):** Place the key light `10-15 deg` above the horizon and to the side of the camera (never straight overhead or right behind the lens) for long sculptural shadows.
- **Mix Warm & Cold (#12):** Pair cool blue sky/moonlight fill with one warm orange practical (lamp, window, campfire, headlight) and place the hero between them so both sides catch distinct color.
- **Fade the Distance (#5):** Match fog color to the sky behind it (never flat gray fog under blue sky); keep mist denser low in valleys and thinner higher up.
- **Show the Sunbeams (#13):** Carve selective volumetric beams through gaps, trees, blinds, or flashlights with subtle drifting dust. Keep beams brightest at the gap and let them fade quickly (avoid filling the whole frame with haze).
- **Let It Glow (#10):** Restrict bloom strictly to true bright sources (lamps, embers, eyes, CRT screens) with a soft fast-fading halo, and make sure those sources cast colored light onto nearby geometry.
- **Blur the Background (#15):** Use shallow depth of field on close-ups and reveals so far lamps turn into soft bokeh while the hero face or clue stays sharp. Disable DoF during fast action or chases.

## 2. Surfaces, Ground & Architecture

- **Round Every Edge (#20):** Add a subtle `2-3%` Bevel modifier to boxes, walls, furniture, and steps so edges catch a thin specular highlight line. Never leave razor-sharp CG corners, and avoid soapy over-rounding.
- **Wet the Ground (#1):** For night rain streets, darken wet asphalt near black, place flat mirror puddles only in low spots, and keep rough streaks between puddles that stretch reflections toward the camera.
- **Fill the Ground (#2):** Never leave large flat empty ground planes. Scatter uneven, clumped groups of grass blades, dry leaves, pebbles, twigs, or debris (avoid uniform grid spacing).
- **Break the Repeat (#17):** Kill visible texture tiling by rotating/flipping tiles randomly, layering macro light/dark stain masks, and masking seams with moss, cracks, or puddles.
- **Nothing Is Clean (#8):** Localize wear where it physically happens: mud low near the ground, dust on flat tops, scratches/bare metal on edges, and varied roughness (dull dusty zones vs glossy clean zones). Avoid uniform grime noise.
- **Darken the Corners (#14):** Use subtle contact ambient occlusion where objects meet floors, inside shelves, corners, and cloth folds so props never look like they are floating.
- **Give Metal a Sky (#9):** Always give metallic props a real environment map (bright sky, horizon, dark ground) plus fine micro-scratches so metal reflects the world instead of flat gray.
- **Rooms Behind the Glass (#18):** Use varied interior-mapped or parallax cards behind building windows (some dark, some lit, varied curtains/furniture). Never light every window identically.
- **Give Water a Bottom (#3):** Grade water color by depth (clear at the shore, turquoise mid, deep dark blue far out) with foam where it touches rocks or edges.
- **Leave Footprints (#16):** For snow, mud, or ash, give footsteps and tire tracks real recessed depth with raised rims rather than flat painted decals.

## 3. Characters, Creatures, Scale & Physics

- **Life in the Eyes (#4):** Avoid pure `#FFFFFF` eyeballs. Use slightly gray sclera, a wet clearcoat cornea layer, one tiny bright upper catchlight spark, and a soft upper-eyelid shadow. *(Keep horror creature eye sizes small/recessed per `creature-foundry` Anti-Plushie rules.)*
- **Let the Light Through (#7):** Backlight thin parts (ears, wings, cloth, leaves) with subtle subsurface glow in their own warm hue while keeping bones, ribs, and veins dark.
- **Show How Big It Is (#11):** For giants/kaiju, place tiny humans, cars, streetlights, or birds near the base, shoot from low ground looking up, fade the upper body into light fog, and animate **slowly**.
- **Real Physics & Destruction (Blender Rigid Body + `cell_fracture`):** For collapses, impacts, or shattered walls/props, fracture structures into supported pieces with Blender Rigid Body and `cell_fracture` instead of painted impact textures.
- **Speed Blur Note (#19):** Keep EEVEE `use_motion_blur=False` for default fast renders per our render budget; reserve selective directional motion blur for intentional high-speed chase/vehicle beats while keeping the hero sharp.
