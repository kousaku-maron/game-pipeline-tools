# Legacy Material-rich Effective Prompt

このPromptは旧Exampleの再現用です。Shape生成には
[Geometry Effective Prompt](geometry_effective_prompt.md)を使用します。

```text
Use case: precise-object-edit
Asset type: isolated four-view technical turnaround for Tripo multi-view 3D generation and later Blender fitting

INPUT IMAGE ROLES
- Image 1 is the approved full-outfit master and the authoritative design source. Extract and reconstruct only its closed helmet.
- Image 2 is a supporting fit reference only. Use it only to infer the wearable head cavity, scale, and clearance. Never show Image 2's person, head, face, hair, skin, clothing, or body in the output.
- If the inputs conflict in style or shape, Image 1 always wins.

PRIMARY REQUEST
Create a clean, enlarged, isolated four-view turnaround of the exact same closed helmet shown in Image 1. This is one Blender modeling unit and one assembled wearable object. Remove the complete character and every non-helmet element. Redraw the helmet clearly rather than merely cropping Image 1.

TARGET PART
Part ID: helmet_closed
Part name: simple dark-fantasy fully enclosed helmet
XWear destination: rigid accessory following the Head bone
Target side: centered
Symmetry: fundamentally bilateral; preserve the small functional hinge details visible in Image 1

INCLUDE
- compact rounded egg-shaped steel skull shell
- subtle narrow center ridge from forehead across the crown to the rear
- fitted closed face visor that conceals the entire face
- narrow straight horizontal vision slit; its interior is dark and empty, with no eyes
- restrained vertical breathing slots across the lower visor
- small practical side hinge plates and muted-brass rivets
- sturdy lower bevor/chin plate
- short rear profile and short lower neck flange
- all components shown assembled in their normal closed wearing position

EXCLUDE
Remove the head, face, eyes, skin, ears, hair, neck, gorget, shoulders, breastplate, cloth, chainmail, weapons, and every other armor part. Do not include a mannequin, display stand, floor, cast shadow, detached components, or exploded view.

DESIGN INVARIANTS
- Match Image 1's helmet silhouette, proportions, curvature, front projection, visor construction, ridge, slit, ventilation pattern, hinge placement, lower rim, and rear contour.
- Preserve its material: dull cool dark-gray steel, low gloss, restrained scuffs and edge wear, tiny muted-brass hinge rivets only.
- Do not redesign or ornament the helmet.
- It must remain an original austere medieval dark-fantasy helmet, not a copy of any named or recognizable franchise helmet.
- Front, left, back, and right must depict the same single physical helmet with corresponding geometry and details.
- Keep the object vertically upright exactly as worn in Image 1.

WEARABLE-SHELL GEOMETRY
- The helmet is a hollow wearable shell, never a solid head-shaped mass.
- Include one continuous bottom opening through which the head and neck enter.
- Show believable thin metal thickness along the lower rim, vision slit, and ventilation openings.
- The cavity behind all openings is dark and empty; no human anatomy is inside.
- The lower flange would overlap the gorget slightly when worn, but do not include the gorget.
- No floating geometry, impossible intersections, or details that appear in only one view.

FOUR-VIEW LAYOUT
- One square 2x2 sheet.
- Upper-left: exact orthographic front view.
- Upper-right: exact orthographic wearer-left side view.
- Lower-left: exact orthographic back view.
- Lower-right: exact orthographic wearer-right side view.
- Same orthographic camera, scale, vertical orientation, center position, lighting, and ground-free elevation in all four quadrants.
- Center the helmet independently in each quadrant and enlarge it to use roughly 60% of the quadrant while retaining comfortable equal margins.
- Entire helmet visible in every view; no cropping.
- No perspective, three-quarter view, foreshortening, tilt, or mismatched rotation.

RENDERING
Clean polished anime/game technical concept rendering consistent with Image 1, neutral product-style presentation, uniform bright neutral-gray background, flat even studio lighting with minimal soft shading only to explain curvature.

AVOID
No visible person or body; no open or raised visor; no transparent visor; no glowing eyes; no face-like mask; no horns, wings, plume, crest, spikes, crown, skull motif, heraldry, logo, weapon, excessive gold, new decoration, text, labels, arrows, dimensions, panel borders, signature, or watermark.

OUTPUT
One high-resolution square 2x2 isolated technical turnaround containing only the same assembled closed helmet in Front, Left, Back, and Right views. Prioritize cross-view geometric consistency and Tripo-friendly readable silhouette.
```
