# Codex Request: Prepare or Generate Part Turnaround

以下の`{...}`を実際の値へ置き換え、Blenderで独立して扱うModeling UnitごとにCodexへ依頼します。
任意項目を使わない場合は、その行を削除します。

`生成Mode`は次のいずれかです。

- `codex-imagegen`: Codex ImageGenで画像生成まで行う
- `handoff`: 外部画像生成Toolへ渡すPackageの提案・作成まで行い、画像は生成しない
- `継承`: このWorkflowで直前に選択した生成Modeを使う
- `未指定`: Codexが上記2案を提示してユーザーへ確認し、画像は生成しない

```text
VRoid XWear向け3D部品のShape生成用Geometry 4面図を準備してください。

生成Mode：
{codex-imagegen | handoff | 継承 | 未指定}

外部画像生成Tool（handoffで決まっている場合のみ）：
{TOOL_NAME_OR_UNDECIDED}

共通Prompt：
workflows/create-vroid-xwear-outfit/prompts/part_turnaround_4view.md

パーツ仕様：
{PART_SPEC_PATH}

承認済み全身コーデGeometryマスター4面図：
{APPROVED_OUTFIT_MASTER_PATH}

基準素体4面図（任意・Fitと空洞形状のReferenceだけに使用）：
{BASE_4VIEW_PATH | default | なし}

補助Geometry Reference（任意・複数可）：
{GEOMETRY_REFERENCE_PATHS}

出力Directory：
{OUTPUT_DIR}

共通Promptをすべて読み、「対象部品」Sectionを記入済みパーツ仕様で置き換えて、画像生成へ
渡せる実効Promptを組み立ててください。

入力画像の役割と優先順位は次のとおりです。
1. 承認済み全身コーデGeometryマスター：対象部品のShape、比率、装着方向の最優先Reference
2. 基準素体4面図：装着時のScale、位置、空洞、ClearanceだけのReference
3. 補助Geometry Reference：Masterで見えない面を保守的に補完するためのReference

Shapeや装飾について入力画像同士が競合した場合は、必ず承認済み全身コーデGeometryマスターを
優先してください。Material、色、傷、汚れなどのLook情報はGeometryへ適用しません。パーツ仕様に
未記入のPlaceholderがないことと、すべての入力画像を読めることを確認してください。

1回の生成対象は、パーツ仕様に記載された1つのBlender Modeling Unitだけです。複数の独立部品を
1枚へ追加しないでください。左右Pairを1つのUnitとして指定した場合だけ、Pairを同時に扱えます。

基準素体4面図がdefaultの場合は、Workflow同梱のDefault VRoid Base 4-viewを使用してください。
「なし」の場合は、承認済みMasterだけから装着形状を判断してください。

生成Modeがcodex-imagegenの場合：
- 入力が揃っていれば、再確認を挟まずImageGenで生成してください。
- 承認済みMasterを編集元として、対象部品以外をすべて取り除いてください。
- 生成結果を表示し、下記の検証項目を簡潔に評価してください。
- 採用結果を出力Directoryへ`part_geometry_4view.png`として保存してください。
- 同名の採用画像が存在する場合は上書きせず、`part_geometry_4view-v2.png`のようにVersionを付けてください。
- 使用した実効Promptと入力Reference一覧も同じDirectoryへ保存してください。
- 4面図が検証を通過したら、`tools/image/scripts/split_turnaround_2x2.sh`で同じDirectory内の
  `geometry_views/`へ`front.png`、`left.png`、`back.png`、`right.png`を出力してください。
- 分割画像は再生成、Resize、背景編集せず、採用した2×2画像の各Quadrantをそのまま使用してください。

生成Modeがhandoffの場合：
- ImageGenを呼び出さないでください。
- 完成した実効Promptを提示してください。
- 入力画像をImage 1、Image 2...の順で、役割とPathを一覧化してください。
- 外部Tool名が指定されていれば、そのToolへ渡しやすい形式へ整えてください。
- 外部Toolが未決定なら、汎用Packageを提示して使用するToolをユーザーへ確認してください。
- ユーザーが外部Toolで生成して戻せる状態になったら、そこで停止してください。

生成Modeが継承の場合：
- このWorkflowで直前にユーザーが選択した生成Modeを使用してください。
- 継承元を確認できない場合は未指定として扱ってください。

生成Modeが未指定または記載されていない場合：
- codex-imagegenとhandoffの違いを短く提示し、どちらで進めるか確認してください。
- ユーザーが選択するまでImageGenを呼び出さないでください。

生成画像の検証項目：
- 左上Front、右上Left、左下Back、右下Rightの2×2配置
- 4方向が同じ物理部品であり、Silhouette、厚み、開口、接続部が対応していること
- 対象部品だけが表示され、素体、人物、他の衣装、床、風景がないこと
- 装着時の形を保った空のWearable Shellで、身体表面が混入していないこと
- 全面が同じ明るいNeutral Gray Matte Clayで、色、金属反射、Texture、傷、汚れがないこと
- Macro Geometryは維持され、小孔、小Rivet、浅い傷などのSurface Detailが抑制されていること
- 必須のSlitや孔は少数・大きめ・深めで、4方向に対応していること
- 対象SideとMirror方針が守られ、意図しない左右反転がないこと
- 部品の欠け、不要なGeometry、文字、枠、透かし、Perspectiveがないこと
- 分割後の4画像が同一解像度で、Front、Left、Back、Rightへ正しく対応していること
```

対象モデル固有の4面図がない場合に`BASE_4VIEW_PATH`へ指定するDefault Reference：

```text
workflows/create-vroid-xwear-outfit/references/base-turnarounds/default-vroid-base-4view.png
```
