# Reference Assets

このDirectoryには、Create VRoid XWear Outfit Workflowで再利用するCanonical Referenceと、
採用済みのOutfit Master Exampleを格納します。作業中の生成画像は格納しません。

## Default VRoid Base 4-view

[default-vroid-base-4view.png](base-turnarounds/default-vroid-base-4view.png)は、対象素体の
4面図が指定・生成されていない場合に使う既定Referenceです。

仕様：

- 4096 x 4096 PNG
- T-pose
- 正投影、4方向で同一縮尺
- 左上: Front
- 右上: Character Left
- 左下: Back
- 右下: Character Right
- Blender World Axis: Front `-Y`、Up `+Z`
- Render対象: `Body`、`Face`、`Hair`

## Selection Priority

1. 実際に装着する対象モデルから生成した4面図
2. この既定Reference

既定Referenceは、Promptの検証、コーデの初期Design、対象モデル未決定時の作業に使用します。
体型が異なるモデルへの最終Fit寸法は保証しないため、実制作では対象モデルの4面図へ差し替えます。

## Outfit Master Examples

`outfit-master-examples/`には、全身コーデ4面図Promptの検証や、部品Geometryを設計するときの
Design Referenceとして再利用する、採用済みのMaster画像を格納します。既存2枚は色・金属感を
含むため、Shape生成Toolへ直接入力するGeometry Referenceではありません。

- [simple-dark-fantasy-armor-4view.png](outfit-master-examples/simple-dark-fantasy-armor-4view.png):
  頭装備なしのシンプルな中世Dark Fantasy鎧
- [simple-dark-fantasy-armor-with-helmet-4view.png](outfit-master-examples/simple-dark-fantasy-armor-with-helmet-4view.png):
  同一装備へ顔を隠す密閉型兜を追加したVersion

## Part Turnaround Examples

`part-turnaround-examples/`には、承認済みOutfit MasterからBlender用Modeling Unitを単体化した、
再利用可能なPrompt検証例を格納します。

- [simple-dark-fantasy-helmet/part_geometry_4view.png](part-turnaround-examples/simple-dark-fantasy-helmet/part_geometry_4view.png):
  密閉型兜をNeutral Gray Clayで単純化したShape生成向けGeometry 4面図。`geometry_views/`に
  Front、Left、Back、Rightの分割済み入力画像を格納
- [simple-dark-fantasy-helmet/part_turnaround_4view.png](part-turnaround-examples/simple-dark-fantasy-helmet/part_turnaround_4view.png):
  旧VersionのMaterial-rich 4面図。色、Metallic、傷、小Rivet、通気孔を比較するMaterial Design
  Referenceとして保持し、Shape生成へは直接入力しない
