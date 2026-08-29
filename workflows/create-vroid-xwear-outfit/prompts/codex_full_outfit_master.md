# Codex Request: Prepare or Generate Full Outfit Master

以下の`{...}`を実際の値へ置き換え、Codexへ依頼します。Style Referenceがなければ、その行を
削除します。

`生成Mode`は次のいずれかです。

- `codex-imagegen`: Codex ImageGenで画像生成まで行う
- `handoff`: 外部画像生成Toolへ渡すPackageの提案・作成まで行い、画像は生成しない
- `未指定`: Codexが上記2案を提示してユーザーへ確認し、画像は生成しない

```text
VRoid XWear向けの全身コーデGeometryマスター4面図を準備してください。

生成Mode：
{codex-imagegen | handoff | 未指定}

外部画像生成Tool（handoffで決まっている場合のみ）：
{TOOL_NAME_OR_UNDECIDED}

共通Prompt：
workflows/create-vroid-xwear-outfit/prompts/full_outfit_master_4view.md

コーデ仕様：
{OUTFIT_SPEC_PATH}

基準素体4面図：
{BASE_4VIEW_PATH | default | 提案して}

Style Reference（任意・複数可）：
{STYLE_REFERENCE_PATHS}

出力Directory：
{OUTPUT_DIR}

まず、共通Promptの「コーデ仕様」Sectionを記入済み仕様で置き換え、画像生成へ渡せる実効Promptを
組み立ててください。基準素体4面図を最優先のImage Referenceとし、Style Referenceは衣装の
Silhouette、Layer、主要な部品形状だけに使用してください。色、Metallic、Roughness、柄、傷、
汚れは仕様へ記録しても、Geometryマスターの描画には適用しないでください。

コーデ仕様に未記入のPlaceholderがないことと、すべての入力画像を読めることを確認してください。

基準素体4面図がdefaultの場合は、Workflow同梱のDefault VRoid Base 4-viewを使用してください。
「提案して」の場合は、対象モデル固有の4面図とDefault Referenceのどちらが適切か提案し、ユーザーが
選択するまで画像を生成しないでください。

生成Modeがcodex-imagegenの場合：
- 入力が揃っていれば、再確認を挟まずImageGenで生成してください。
- 生成後に画像を表示し、下記の検証項目を簡潔に評価してください。
- 採用結果を出力Directoryへ`full_outfit_geometry_master_4view.png`として保存してください。
- 同名Fileが存在する場合は上書きせず、`-v2`のようにVersionを付けてください。
- 使用した実効Promptと入力Reference一覧を同じDirectoryへ保存してください。

生成Modeがhandoffの場合：
- ImageGenを呼び出さないでください。
- 完成した実効Promptを提示してください。
- 入力画像をImage 1、Image 2...の順で、役割とPathを一覧化してください。
- 外部Tool名が指定されていれば、そのToolへ渡しやすい形式へ整えてください。
- 外部Toolが未決定なら、汎用Packageを提示して使用するToolをユーザーへ確認してください。
- ユーザーが外部Toolで生成して戻せる状態になったら、そこで停止してください。

生成Modeが未指定または記載されていない場合：
- codex-imagegenとhandoffの違いを短く提示し、どちらで進めるか確認してください。
- ユーザーが選択するまでImageGenを呼び出さないでください。

生成画像の検証項目：
- 左上Front、右上Left、左下Back、右下Rightの2×2配置
- 素体の体型、Pose、Scale、Camera、足元位置の維持
- 4方向での衣装Design、Layer、部品境界の一致
- 全衣装が同一の明るいNeutral Gray Matte Clayで、色や表面Textureがないこと
- Silhouette、主要な面、Layer、厚み、開口、接続部が読み取れること
- 小Rivet、多数の小孔、傷、汚れ、錆、柄などがGeometryとして混入していないこと
- 頭、手、足の欠け、文字、武器、不要な小物がないこと
```

対象モデル固有の4面図がない場合は、`BASE_4VIEW_PATH`へ次を指定します。

```text
workflows/create-vroid-xwear-outfit/references/base-turnarounds/default-vroid-base-4view.png
```
