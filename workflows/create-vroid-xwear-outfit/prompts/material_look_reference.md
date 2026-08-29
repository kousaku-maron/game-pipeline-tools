# Material Look Reference Prompt

Shape生成、BlenderでのCleanup、Retopology、主要なGeometry Detailの追加が完了した後に使用します。
このPromptの出力はUV・Texture・Material制作の参照専用で、Hunyuan3DやTripoなどのShape生成へ
入力しません。

```text
【目的】

画像1のCleanup済みGeometry 4面図へ、指定した色と表面材質だけを適用し、
Texture・Material制作向けのMaterial Look Referenceを作成してください。


【入力画像の役割】

画像1：
変更してはいけないCleanup済みGeometryの正投影4面図です。Silhouette、寸法比、主要な面、開口、
部品境界、厚み、Camera、Scale、配置を完全に維持してください。

画像2以降（存在する場合）：
色、材質、配色境界、経年表現だけのStyle Referenceです。人物、形状、Camera、構図は使用しません。


【Material Look仕様】

対象部品またはコーデ：
{対象名}

Base Colorと配色境界：
{色と、どの既存面・部品へ適用するか}

材質：
{金属、布、革、樹脂など。Metallic、Roughness、Specularの傾向}

表面Detail：
{傷、汚れ、錆、Edge Wear、布目、柄、縫い目。不要なら「なし」}

避ける表現：
{過剰な汚れ、強い反射、追加装飾など}


【Geometry Lock】

- 画像1の外形、奥行き、曲率、厚み、開口、Slit、孔、部品境界を変更しない
- 新しい板、Rivet、縫い目、溝、突起、刻印など、形状に見える要素を追加しない
- 4方向すべてで同じ位置へ同じMaterialを適用する
- Perspective、Pose、Scale、Camera、2×2配置を変更しない
- Geometry変更が必要に見えても画像内では直さず、Blender側の修正項目として分離する


【出力条件】

- 左上Front、右上Left、左下Back、右下Right
- 画像1と同じ正投影、同一縮尺、同一位置、同一余白
- NeutralなStudio Lighting。材質差が読めるが白飛びしない強さ
- 無地の明るいNeutral Gray背景
- 文字、Label、矢印、寸法線、Logo、透かしなし
- 人物、Mannequin、床、風景、追加物なし

これはLook Development用Referenceです。Shape生成用Geometry Referenceとして使用しないでください。
```
