# Geometry Generation Notes

- 生成日：2026-08-23
- 生成Mode：Codex built-in ImageGen
- Use case：`precise-object-edit`
- 採用画像：[part_geometry_4view.png](part_geometry_4view.png)
- 実効Prompt：[geometry_effective_prompt.md](geometry_effective_prompt.md)
- 入力Reference：[geometry_input_references.md](geometry_input_references.md)

## Geometry-first Changes

- 旧ExampleのDark Steel、Metallic Highlight、傷、汚れ、Edge Wear、Brass色を削除
- 小Rivetと縦長通気孔を削除し、BlenderのBoolean / Array工程へ延期
- Dome、Center Ridge、Visor、太いVision Slit、Hinge Housing、Bevor、首元FlangeをMacro Geometryとして維持
- 全面を同一のLight Neutral Gray Matte Clay Materialへ統一

## Visual Validation

- Pass：1254×1254の正方形2×2 Master
- Pass：左上Front、右上Left、左下Back、右下Rightの配置
- Pass：人物、頭部、顔、目、髪、首、他の鎧、文字、枠、床、風景がない
- Pass：4方向でDome、Center Ridge、Visor、Vision Slit、Hinge Housing、Flangeが概ね対応
- Pass：金属反射、色、傷、汚れ、通気孔、小Rivet、Surface Noiseがない
- Pass：全体が切れず、各Quadrant内で近いScaleと十分な余白を持つ
- Pass：`geometry_views/`へ627×627のFront、Left、Back、RightをLossless分割
  - [front.png](geometry_views/front.png)
  - [left.png](geometry_views/left.png)
  - [back.png](geometry_views/back.png)
  - [right.png](geometry_views/right.png)

## Known Boundary

ImageGenの出力は、数学的に同一Camera・完全な正投影・Pixel単位で一致するCAD図面ではありません。
今回の画像は視覚上の整合性を通過したShape生成用Referenceです。Hunyuan3D / Tripoの結果で左右差、
Slit、Shell厚、Flangeを確認し、採用MeshはBlenderで対称化・Cleanupしてください。
