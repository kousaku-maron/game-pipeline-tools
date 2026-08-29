# Create VRoid XWear Outfit

VRoid素体を基準に全身コーデを設計し、衣装や装着物を部品ごとにHunyuan3DやTripoで3D化して、
BlenderとXWearへ渡すWorkflowです。

このWorkflowには画像生成、Hunyuan3D / Tripo、Blender、Unity/XWear Packager、VRoid Studio上の手動確認が
含まれます。すべてを自動化するPipelineではありません。

全身コーデと部品別4面図は、Codex DesktopのImageGenで生成するか、Codexが準備したPromptと
Referenceを外部画像生成Toolへ渡して生成します。OpenAI APIを直接呼び出すScriptは含みません。

## Flow

```text
VRoid / Blend素体
  -> 素体4面図
  -> Prompt・コーデ仕様・Referenceの準備
  -> 画像生成Mode選択
       -> Codex ImageGenで生成
       -> 外部画像生成ToolへHandoff
  -> 全身コーデGeometryマスター4面図
  -> コーデの反復修正
  -> 部品別Geometry 4面図（Neutral Gray Clay）
  -> 2×2をFront / Left / Back / RightへLossless分割
  -> Hunyuan3D / TripoでShape生成
  -> BlenderでFit・Cleanup・Retopology
  -> Material Look Reference作成
  -> UV・Texture・Material・Weight調整
  -> XWear Packager
  -> VRoid Studioで検証
```

## Image Generation Mode

画像生成が必要な各工程で、次のどちらかを選択します。工程ごとにModeを変更しても構いません。

1. `codex-imagegen`
   - CodexがPromptとReferenceを検証し、ImageGenで画像生成と生成後チェックまで行う
2. `handoff`
   - Codexは実効Prompt、基準画像、Style Reference、入力順の提案まで行う
   - ユーザーが任意の外部Toolで生成し、生成画像をCodexへ戻してチェックを続ける

Modeが指定されていない場合、Codexは画像を生成せず、どちらで進めるかユーザーへ確認します。
これにより、Codexの利用枠を消費するImageGen呼び出しを明示的に選択できます。
一度選択したModeは、ユーザーが変更を指示するまで後続の修正・部品別生成にも引き継ぎます。

## Geometry-first Policy

Shape生成へ直接入力する画像と、色・質感を決める画像を分離します。

1. `Geometry Reference`
   - 正投影、同一縮尺、同一位置のFront / Left / Back / Right
   - 全面を同じ明るいNeutral GrayのMatte Clay Materialで表示
   - Silhouette、主要な面、Layer、厚み、大きな開口、接続部だけを明瞭にする
   - 金属反射、色、柄、傷、汚れ、錆、縫い目風Noise、細かいRivetを含めない
   - Shape生成Toolへ入力するのはこちらだけ
2. `Material Look Reference`
   - 色、Metallic、Roughness、布・革・金属の違い、傷、汚れ、経年表現を定義
   - BlenderでShapeをCleanupし、Silhouetteと主要構造を確定した後に作る
   - Shape生成Toolへは入力せず、UV・Texture・Material制作だけに使う

細いSlit、多数の小孔、小Rivet、薄い板厚、浅い刻印などはImage-to-3Dで溶けやすいため、必須なら
Geometry Referenceでは少数・大きめ・深めに単純化します。最終DetailはBlenderのBoolean、Array、
Normal、Textureなどで追加します。

## Prompt Templates

- [Codex Full Outfit Entry Point](prompts/codex_full_outfit_master.md)
  - Codex ImageGenまたは外部ToolへのHandoffを選択して開始する
- [Full Outfit Master 4-view](prompts/full_outfit_master_4view.md)
  - 素体4面図へ汎用的な全身コーデをNeutral GrayのGeometryとして追加する
- [Outfit Revision](prompts/outfit_revision.md)
  - 承認済みマスターを一項目ずつ修正する
- [Codex Part Turnaround Entry Point](prompts/codex_part_turnaround.md)
  - 対象部品、生成Mode、Reference、出力先を指定して部品別生成を開始する
- [Part Specification Template](prompts/part_spec.template.md)
  - Blenderで独立して扱うModeling Unitの範囲と境界を定義する
- [Part Geometry Turnaround 4-view](prompts/part_turnaround_4view.md)
  - 承認済みコーデから対象部品だけのShape生成用Geometry 4面図を作る
- [Material Look Reference](prompts/material_look_reference.md)
  - Cleanup済みGeometryへ適用する色・質感の参照画像を後工程で作る

## Default Base Reference

対象素体の4面図が指定・生成されていない場合は、
[Default VRoid Base 4-view](references/base-turnarounds/default-vroid-base-4view.png)を使用します。

優先順位は次のとおりです。

1. 実際に装着する対象モデルから生成した4面図
2. Workflow同梱のDefault VRoid Base 4-view

同梱Referenceは初期DesignとPrompt検証用です。最終的な装着精度が必要な場合は、必ず対象モデル
固有の4面図へ差し替えます。Referenceの仕様は[Reference Assets](references/README.md)を参照して
ください。

## 1. Render Base Turnaround

実際に使用する素体が決まっている場合は、そのBlendから正投影・同一縮尺の4面図を生成します。

```bash
/path/to/game-pipeline-tools/tools/blender/scripts/render_model_turnaround.sh \
  --source-blend /path/to/model.blend \
  --output-dir /path/to/concept/00_base_turnaround \
  --front-axis=-Y \
  --up-axis=+Z
```

詳細は[Blender Tools](../../tools/blender/README.md)を参照してください。

対象素体が未指定の場合はこの工程を省略し、Default Base Referenceを使います。

## 2. Prepare or Create Full Outfit Master

`model_4view_2x2.png`を基準画像として画像生成へ入力します。Style Referenceがある場合は、
各画像の役割を明示して追加します。

[Outfit Specification Template](prompts/outfit_spec.template.md)を作業先へコピーし、
`{{...}}`をすべて記入します。

```bash
cp \
  /path/to/game-pipeline-tools/workflows/create-vroid-xwear-outfit/prompts/outfit_spec.template.md \
  /path/to/concept/01_outfit_geometry_master/outfit_spec.md
```

[Codex Full Outfit Entry Point](prompts/codex_full_outfit_master.md)へ生成Mode、記入済みコーデ仕様、
基準素体4面図、任意のStyle Referenceと出力DirectoryのPathを指定し、Codexへそのまま依頼します。Codexは
[Full Outfit Master Prompt](prompts/full_outfit_master_4view.md)を共通指示として読み、ImageGenで
生成するか、外部Tool向けのHandoff Packageを提示します。

どちらを使うか決めていない場合は、生成Modeを`未指定`にします。この場合、Codexは実効Promptと
Reference構成を提案したあと、画像生成を行う前にユーザーへ選択を確認します。

対象モデル固有の4面図がある場合はそれを使います。ない場合は、同梱のDefault VRoid Base
4-viewを基準画像として指定します。

Codex ImageGenの生成結果、または外部Toolから戻した生成結果を確認し、対象モデル側の
`concept/01_outfit_geometry_master/`へ保存します。使用した`outfit_spec.md`、実効Prompt、Reference一覧も
同じ案件側で管理し、採用した画像と対応付けます。このRepositoryへ個別案件の生成画像は保存しません。

[Dark Fantasy Heavy Armor Example](prompts/examples/dark_fantasy_heavy_armor.md)は、
コーデ仕様の記入例として使用できます。

### Usage and Billing Boundary

`codex-imagegen`ではユーザー管理のOpenAI API Keyは不要です。ただし無料・無制限ではなく、契約
PlanのCodex利用枠またはCreditsを消費します。`handoff`の料金と利用制限は、選択した外部Toolに
従います。Planごとの条件は変更される可能性があるため、
[OpenAI DocsのPricing](https://learn.chatgpt.com/docs/pricing)を確認してください。

初回は形状だけを扱い、次を優先します。

- 全体Silhouette
- 衣装Layer
- 部品境界
- 関節部分の可動構造
- 正面、側面、背面の接続

色、金属感、布目、傷、汚れはこの段階で評価しません。

## 3. Revise One Element at a Time

一度にDesign全体を再生成せず、[Outfit Revision Prompt](prompts/outfit_revision.md)を使って
現在のマスター画像を一項目ずつ修正します。選択中の生成Modeに従い、Codex ImageGenで編集するか、
外部Tool向けの修正Promptを準備します。各修正で4方向すべてに同じ変更が反映されたことを確認します。
採用画像を直接上書きせず、Revisionごとに別画像として保存します。

## 4. Create Per-part Turnarounds

承認済みマスターから、肩、胸、前腕、腰、脚、靴などを個別に取り出します。左右対称部品は
片側だけを画像化し、BlenderでMirrorすることを基本とします。

[Part Specification Template](prompts/part_spec.template.md)を対象部品のDirectoryへコピーし、
Blenderで独立して生成するModeling Unitの範囲、隣接部品との境界、Mirror方針を記入します。

```bash
cp \
  /path/to/game-pipeline-tools/workflows/create-vroid-xwear-outfit/prompts/part_spec.template.md \
  /path/to/concept/02_parts/helmet_closed/part_spec.md
```

[Codex Part Turnaround Entry Point](prompts/codex_part_turnaround.md)へ生成Mode、記入済みパーツ仕様、
承認済み全身コーデGeometryマスター、任意の基準素体4面図と補助Geometry Reference、出力Directoryを指定し、
Codexへそのまま依頼します。Codexは[Part Turnaround Prompt](prompts/part_turnaround_4view.md)を
共通指示として読み、ImageGenで生成するか、外部Tool向けのHandoff Packageを提示します。

対象部品以外の衣装と素体を非表示にし、装着時の形を保った空のShellとして4方向を作ります。
1回の生成では1つのBlender Modeling Unitだけを扱います。左右Pairを1つのUnitとして定義した場合
だけ、Pairを同時に生成します。

採用したNeutral Grayの2×2画像は4方向の整合性を確認するCanonical Geometry Masterとして
保持します。確認後、[Split Turnaround 2x2](../../tools/image/README.md)でShape生成入力用の4枚へ
機械的に分割します。

```bash
/path/to/game-pipeline-tools/tools/image/scripts/split_turnaround_2x2.sh \
  --input /path/to/concept/02_parts/helmet_closed/part_geometry_4view.png \
  --output-dir /path/to/concept/02_parts/helmet_closed/geometry_views
```

分割Mapping：

- 左上 -> `front.png`
- 右上 -> `left.png`
- 左下 -> `back.png`
- 右下 -> `right.png`

分割後の画像を個別に修正すると方向間の整合性が失われるため、修正が必要な場合は2×2 Masterを
Revisionし、4枚すべてを再分割します。

## 5. Generate and Fit the 3D Parts

部品別のFront、Left、Back、Rightを利用するShape生成Toolへ方向名で対応付けて入力します。
Hunyuan3D-2mv / mv-Turboでは対応する各Viewへ、Tripo Multi-viewでは公式API順の`front`、`left`、
`back`、`right`へ割り当てます。Web UIの表示順ではなく方向Labelを基準にしてください。最初は
低Cost設定でMacro Geometryを確認し、採用する部品だけ高品質で再生成します。

### Tripo Plan and Billing Boundary

2026-08-23時点のTripo Studioでは、Multi-view to Modelの利用に有料Planが必要です。このWorkflowは
Tripoへ渡す画像Packageの準備までを行い、Subscription契約やCredit消費を自動実行しません。

Tripo APIはStudioのSubscriptionとは別のCredit課金で、Multiview to ModelもTaskごとにCreditを
消費します。料金やPlan条件は変更される可能性があるため、実行前に公式情報を確認してください。

- [Tripo Multiview Input Specification](https://platform.tripo3d.ai/docs/generation)
- [Tripo API Pricing](https://platform.tripo3d.ai/docs/billing)
- [Tripo Studio Pricing](https://www.tripo3d.ai/pricing)

Blenderでは次を確認します。

- 素体に対するScale、Position、Clearance
- 裏面、内側、厚み
- 穴、浮遊面、Non-manifold、Normal
- 左右対称部品のMirror
- Material数とPolygon数
- 固定部品のBone追従、可動部品のSkin Weight

## 6. Create Material Look and Texture

ShapeのCleanup、Retopology、主要なBoolean Detailが完了してから、
[Material Look Reference](prompts/material_look_reference.md)を使います。Cleanup済みMeshの同一Camera
4面RenderをGeometry Referenceとし、承認済みコーデ仕様またはStyle Referenceから色・質感だけを
適用します。

Material Lookで確定する対象：

- Base Colorと配色境界
- Metallic / Roughness / Specularの傾向
- 布、革、金属、樹脂などの材質差
- 傷、汚れ、錆、Edge Wear、柄、縫い目などの表面表現

Material Look画像はTexture制作の参照であり、Shape生成の再入力には使いません。形状に見えるDetailが
必要になった場合は、Blender側で追加してGeometry 4面Renderを更新してから次へ進みます。

最後にXWear PackagerとVRoid Studioで、体型変更と複数Poseを検証します。

## Artifact Location

生成画像と3D成果物はこのリポジトリへ格納せず、対象モデル側でVersion管理します。

```text
concept/
  00_base_turnaround/
  01_outfit_geometry_master/
    outfit_spec.md
    effective_prompt.md
    input_references.md
    full_outfit_geometry_master_4view.png
    generation_notes.md
  02_parts/
    helmet_closed/
      part_spec.md
      geometry_effective_prompt.md
      geometry_input_references.md
      part_geometry_4view.png
      geometry_generation_notes.md
      geometry_views/
        front.png
        left.png
        back.png
        right.png
      material_look_effective_prompt.md
      part_material_look_4view.png
    shoulder_left/
    chest/
    forearm_left/
```

このリポジトリにはWorkflow、Prompt、再利用可能なToolだけを格納します。
