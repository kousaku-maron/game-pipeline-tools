# Legacy Material-rich Generation Notes

この記録は旧Example用です。現在のGeometry-first Workflowでは、色・Metallic・傷・小Rivet・通気孔を
Shape生成画像から分離します。

- 生成日：2026-08-21
- 生成Mode：Codex built-in ImageGen
- Use case：`precise-object-edit`
- 採用画像：[part_turnaround_4view.png](part_turnaround_4view.png)

## Validation

- Pass：左上Front、右上Left、左下Back、右下Rightの2×2配置
- Pass：人物、素体、髪、Gorget、他の鎧、文字、枠がない
- Pass：4方向でCenter Ridge、Visor、Vision Slit、蝶番、首元Flangeが対応している
- Pass：兜全体が欠けず、各Quadrant内で十分に大きく表示されている
- Pass：暗い空洞としてVision Slitと通気孔が表現され、顔や目が混入していない
- Pass：2×2 Masterから次のTripo用4画像をLossless分割し、各QuadrantとのPixel完全一致を確認
  - [front.png](tripo_views/front.png)
  - [left.png](tripo_views/left.png)
  - [back.png](tripo_views/back.png)
  - [right.png](tripo_views/right.png)
- Pass：分割後の4画像はすべて627×627で、既存Fileを`--overwrite`なしで保護する動作を確認
- Note：Masterより通気孔と蝶番Detailがやや精緻化されているため、Tripo生成後に簡略化してもよい
