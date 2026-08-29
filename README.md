# Game Pipeline Tools

ゲームアセットを制作ツールからゲームエンジンへ受け渡すための、再利用可能なCLIと
目的別Workflowを管理します。

## Directory Structure

```text
tools/       単独で再利用できる、アプリケーション別のCLI
resources/   複数Workflowから再利用する、アプリケーション別のCanonical Resource
workflows/   特定の成果を得るための手順、固有スクリプト、Prompt、参照リソース
```

依存方向は次の一方向に限定します。

```text
workflows -> tools
workflows -> resources
```

`tools`と`resources`は特定Workflowの構成を参照しません。複数Workflowから再利用される処理は
`tools`へ、Canonical Resourceは`resources`へ置きます。特定のゲーム、形式、サービス、
制作目的にだけ必要なものは`workflows`へ置きます。

## Tools

- [Blender Tools](tools/blender/README.md)
  - 分離Root／単一Root両対応の、全frame検証付きRoot Motion bake
  - Animationを含まないゲーム向けGLBのExport
  - モデルの正投影4面図のRender
- [Cascadeur Tools](tools/cascadeur/README.md)
  - `.casc`からanimation-only binary FBXを非破壊Export
- [Godot Tools](tools/godot/README.md)
  - Model ImportへHumanoid BoneMapを設定してReimport
- [Image Tools](tools/image/README.md)
  - 2×2の4面図をMulti-view Shape生成用のFront、Left、Back、RightへLossless分割

## Resources

- [Cascadeur Resources](resources/cascadeur/README.md)
  - Cascy Skeleton用Canonical FBX
- [Godot Resources](resources/godot/README.md)
  - Synty PolygonとVRMのHumanoid Skeleton Profile

## Workflows

- [Elden Ring Animation to Cascadeur](workflows/elden-ring-animation-to-cascadeur/README.md)
  - loose HKXをBlender Actionへ取り込み、Cascy SkeletonへRetargetしてMulti-Take FBXを生成
- [Cascadeur Animation to Godot](workflows/cascadeur-animation-to-godot/README.md)
  - 複数`.casc`を明示的にRoot Motion化し、Godot default import検証済みMulti-Take FBXを生成
- [Import VRM to Godot](workflows/import-vrm-to-godot/README.md)
  - VRM形式のGLBへVRM用BoneMapを設定してGodotへImport
- [Synty Animation to Godot](workflows/synty-animation-to-godot/README.md)
  - Synty Polygon Animation FBX群をstrict Multi-Take化し、BoneMap・REST pose付きでGodotへImport
- [Create VRoid XWear Outfit](workflows/create-vroid-xwear-outfit/README.md)
  - VRoid素体4面図から全身コーデと部品別Geometry 4面図を設計し、Hunyuan3D / Tripo・Blender・XWearへ渡す

## Repository Boundary

このリポジトリには、スクリプト、Prompt、再配布可能な参照リソースだけを格納します。
ユーザーが用意する入力データとPipeline生成物は格納しません。

対象外の例：

- Elden Ringのゲームデータ、HKX、ANIBND、DCX
- Player Animation Repositories Collectionの配布ファイル
- Cascy参照FBX
- 作業中または個別案件のPNG、Blend、FBX、GLB、Godot Import成果物

複数Workflowから再利用する小規模なCanonical Resourceは、この境界の例外として
`resources/<application>/`で管理します。1つのWorkflowにだけ必要なReferenceは、引き続き
`workflows/*/references/`で管理します。

## 基本方針

- 入力元と出力先は呼び出し時に明示する
- ユーザーのプロジェクト構成や配置先を推測しない
- 既存ファイルを確認なく上書きしない
- 参照リソースと、ユーザープロジェクトへ配置したリソースを区別する
- Workflow固有の前提を汎用Toolへ持ち込まない
