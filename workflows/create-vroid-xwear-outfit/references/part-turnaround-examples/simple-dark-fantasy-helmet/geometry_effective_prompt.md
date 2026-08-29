# Geometry Effective Prompt

```text
Use case: precise-object-edit
Asset type: strict orthographic four-view geometry reference for image-to-3D shape generation

INPUT IMAGE ROLE
Image 1 is a material-rich design reference for one simple enclosed dark-fantasy knight helmet. Preserve only its
macro shape identity, proportions, construction, orientation, and 2x2 view order. Ignore and remove its steel color,
metallic response, scratches, grime, edge wear, brass color, tiny rivets, and repeated ventilation holes.

PRIMARY REQUEST
Rebuild the same helmet as a clean geometry-only model sheet optimized for Hunyuan3D multi-view shape generation.
Show one empty wearable helmet shell in four exact orthographic views. This is a shape reference, not a finished
illustration and not a texture reference.

MACRO GEOMETRY TO PRESERVE
- compact rounded egg-shaped dome
- one continuous, low, broad center ridge from forehead over the crown to the rear
- closed fitted faceplate that conceals the entire face area
- one straight horizontal vision opening, made slightly wider and thicker than Image 1 so its depth reads clearly
- the major upper and lower faceplate boundaries
- one simple large circular hinge housing on each side, without rivets or inner ornament
- sturdy lower chin/bevor volume
- short rear profile and one clean lower neck flange
- bilateral symmetry and the same overall proportions in every view

GEOMETRY TO REMOVE OR DEFER
- remove every small ventilation slot from the lower faceplate; leave that surface smooth for later Blender booleans
- remove all small rivets, screw heads, scratches, dents, hammered texture, seams that do not change silhouette,
  engravings, and surface noise
- do not create shallow fake holes, dark painted marks, or tiny floating parts
- do not invent ornaments or additional panels

WEARABLE SHELL
The helmet is an empty wearable shell, not a solid head. Keep one continuous bottom opening and believable clean
thickness at the lower rim and vision opening. The cavity is empty and dark only where the large vision opening or
bottom opening reveals it. Do not include a person, face, eyes, skin, hair, head, neck, mannequin, stand, or other armor.

FOUR-VIEW LAYOUT
- one square 2x2 sheet with no borders
- upper-left: exact orthographic FRONT at 0 degrees, perfectly centered and bilaterally symmetric
- upper-right: exact orthographic wearer-LEFT profile at 90 degrees, never a three-quarter view
- lower-left: exact orthographic BACK at 180 degrees, perfectly centered
- lower-right: exact orthographic wearer-RIGHT profile at 270 degrees, never a three-quarter view
- use the same orthographic camera, scale, vertical orientation, center, baseline, elevation, and margins in all views
- match every ridge, plate boundary, hinge housing, opening, flange, and contour across corresponding views
- show the entire helmet with generous equal padding; no crop, tilt, perspective, foreshortening, or mismatched rotation

GEOMETRY INSPECTION RENDER
Render the complete helmet with one uniform light neutral-gray matte clay material. Use a plain white or extremely
light neutral-gray background, soft diffuse studio lighting, very subtle ambient occlusion only, and low contrast.
Curvature and hard-surface edges must remain readable without dramatic shadows.

STRICTLY AVOID
No metal material, gloss, colored accents, brass, texture, scratches, dirt, rust, edge wear, surface noise, labels,
letters, arrows, dimensions, panel borders, watermark, cast floor shadow, floor, scenery, extra objects, open visor,
transparent visor, horns, plume, crest, spikes, crown, skull motif, heraldry, logo, weapon, face-like features, or
details that appear in only one view.

OUTPUT
One high-resolution square 2x2 geometry-only turnaround of the same simplified enclosed helmet. Prioritize exact
cross-view correspondence, clean macro geometry, readable silhouette, and stable image-to-3D reconstruction over
surface detail.
```
