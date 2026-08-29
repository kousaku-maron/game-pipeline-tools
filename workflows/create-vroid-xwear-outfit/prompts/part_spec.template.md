# Part Specification Template

`{{...}}`をすべて記入し、
[Codex Part Turnaround Entry Point](codex_part_turnaround.md)の`PART_SPEC_PATH`へ指定します。
独立して3D生成するBlender用Modeling Unitごとに1ファイル作成してください。

```text
Part ID：
{{FilesystemとObject名に使える一意なID。例：helmet_closed、pauldron_left}}

部品名：
{{人が読める名称}}

Blender Modeling Unit：
{{1つの3D生成結果に含める単位}}

XWearでの格納先：
{{例：armor_body衣装、helmetアクセサリー、未定}}

対象Side：
{{center、left、right、pair}}

Mirror方針：
{{片側だけ生成してBlenderでMirror、左右を別形状として生成、対象外}}

含める範囲：
{{板、布、ベルト、留め具、装飾など、この部品に含めるもの}}

除外する範囲：
{{素体や隣接装備など、別部品として扱うもの}}

隣接部品との境界：
{{接続位置、重なり順、差し込み、隙間、可動Clearance}}

開口部・内側・厚み：
{{首、腕、脚などの開口、内側の補完方針、板厚}}

装着時の形：
{{基準Poseでの向き、曲率、垂れ方、身体からの距離}}

変形方針：
{{剛体、単一Bone追従、Skin Weight、Soft garmentなど}}

Geometryとして必ず保持するDetail：
{{Silhouette、主要な面、Layer、厚み、大きな開口、接続部}}

Geometry生成で単純化するDetail：
{{必須のSlitや孔を、少数・大きめ・深めにする方針。不要なら「なし」}}

BlenderまたはTexture工程へ延期するDetail：
{{小孔、小Rivet、浅い溝、縫い目、傷、汚れ、錆、柄など}}

Material Look（後工程）：
{{色、Metallic、Roughness、布・革・金属の違い、表面の経年表現}}

見えない面の補完：
{{Masterで確認できない背面や内側をどう保守的に補うか}}

避ける要素：
{{追加してはいけない形状、装飾、左右差、表現}}
```
