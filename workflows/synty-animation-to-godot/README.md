# Synty Animation to Godot

Synty Polygon Skeleton向けのAnimation FBX群を、元のAnimation curveを変更せずに1つの
Multi-Take FBXへまとめ、GodotへBoneMap・REST pose付きでImportするWorkflowです。

処理は次の2段階に分かれます。

```text
Loose Synty FBXs
  -> strict 52-bone Multi-Take FBX
  -> explicit Godot install / import / validation
```

Multi-Take FBXの生成だけではWorkflow完了としません。
[`scripts/install_synty_animation_pack.sh`](scripts/install_synty_animation_pack.sh)が成功し、
対象FBXへSynty BoneMap、`RESET` REST pose、`animation/trimming = false`が設定されたうえで、
Import後のSkeleton・Take・track検証に合格した状態を完了条件とします。

Godotが生成する`.fbx.import`自体はProject固有Resourceとして対象Project側で管理し、
このWorkflowには設定原本と再現可能な適用・検証処理を置きます。

## Components

- Synty用BoneMap原本:
  [`resources/godot/skeleton_profiles/synty_polygon/bone_map.tres`](../../resources/godot/skeleton_profiles/synty_polygon/bone_map.tres)
- Synty用REST pose原本（利用者がローカル生成）:
  `resources/godot/skeleton_profiles/synty_polygon/rest_pose.tres`
- Multi-Take生成:
  [`scripts/build_synty_multitake_fbx.sh`](scripts/build_synty_multitake_fbx.sh)
- REST pose原本生成:
  [`scripts/create_synty_rest_pose_reference.py`](scripts/create_synty_rest_pose_reference.py)
- Godotへの配置・Import・検証:
  [`scripts/install_synty_animation_pack.sh`](scripts/install_synty_animation_pack.sh)
- 汎用Godot Import Tool:
  [`tools/godot/scripts/configure_model_import.sh`](../../tools/godot/scripts/configure_model_import.sh)

## Requirements

- Blender（Bundled `io_scene_fbx` Add-onを使用）
- Godot 4 Editor
- 利用者が正規に用意したSynty Animation PackのPolygon FBX
- Synty 52-bone Polygon SkeletonのT-poseを保存したGodot `Animation` Resource

Blenderはbinary FBXのDecoder / Encoderとしてだけ使用します。FBXをBlender SceneへImportせず、
FBX Export operatorも呼びません。

## Skeleton Contract

このWorkflowが受け入れるSkeletonは次のいずれかです。

- 52 bones: Canonical Synty Polygon Skeleton
- 50 bones: 52-bone版から`Prop_L`と`Prop_R`だけが存在しないもの

50-bone TakeはAnimation curveを変更せず、52-bone canonical graphへ接続します。出力Skeletonには
次の2 bonesが存在します。

```text
Hand_L -> Prop_L
Hand_R -> Prop_R
```

骨名、親子関係、PreRotation、FBX axis、unitまたはtime modeが一致しないFBXは処理を中止します。
Take名には各FBXのfilename stemを使用し、大文字・小文字を無視して重複する名前は拒否します。

## Prepare REST Pose Reference

[`resources/godot/skeleton_profiles/synty_polygon/bone_map.tres`](../../resources/godot/skeleton_profiles/synty_polygon/bone_map.tres)
は再配布可能な設定としてGit管理します。一方、REST poseはSynty Skeletonのtransform dataを
含みます。SyntyのEULAはAsset source fileをTeam外へ共有しないよう定めているため、このpublic
repositoryでは`resources/godot/skeleton_profiles/synty_polygon/rest_pose.tres`を
`.gitignore`対象とします。

各利用者は、ライセンスされたGodot Project内にある、52 bones × Position / Rotation / Scaleの
`RESET.tres`から自己完結した原本を生成します。

```bash
python3 \
  /path/to/game-pipeline-tools/workflows/synty-animation-to-godot/scripts/create_synty_rest_pose_reference.py \
  --source-animation /path/to/licensed-project/RESET.tres \
  --dry-run
```

検証後に生成します。

```bash
python3 \
  /path/to/game-pipeline-tools/workflows/synty-animation-to-godot/scripts/create_synty_rest_pose_reference.py \
  --source-animation /path/to/licensed-project/RESET.tres
```

既存原本を更新する場合だけ`--overwrite`を付けます。生成される`rest_pose.tres`は`RESET` Animationを
SubResourceとして内包し、FBXや別の`res://` Resourceを参照しません。

既存Godot Project内のAnimationLibraryを自己完結形式へ移行する場合は、参照を壊さないよう
既存UIDを維持できます。

```bash
python3 .../create_synty_rest_pose_reference.py \
  --source-animation /path/to/project/RESET.tres \
  --output /path/to/project/Assets/rest_poses/synty.tres \
  --resource-uid uid://existing_animation_library_uid
```

Syntyのライセンス条件は[Synty Asset Licences & EULA Overview](https://syntystore.com/pages/licences-overview)
で確認してください。

## Build Multi-Take FBX

`--source-dir`以下のFBXを再帰的に取得します。`original`全体のような広いDirectoryではなく、
`Polygon/Masculine`、`Polygon/Feminine`、`Polygon`など、1つの出力に含める正確なRootを指定します。

最初にdry-runします。dry-runでも全FBXをdecodeし、SkeletonとAnimation graphを検証します。

```bash
/path/to/game-pipeline-tools/workflows/synty-animation-to-godot/scripts/build_synty_multitake_fbx.sh \
  --source-dir /path/to/pack/SourceFiles/Animations/Polygon/Masculine \
  --output-fbx /path/to/processed/base_locomotion_polygon_masculine.fbx \
  --expected-takes 171 \
  --blender /path/to/blender \
  --dry-run
```

検証後に生成します。

```bash
/path/to/game-pipeline-tools/workflows/synty-animation-to-godot/scripts/build_synty_multitake_fbx.sh \
  --source-dir /path/to/pack/SourceFiles/Animations/Polygon/Masculine \
  --output-fbx /path/to/processed/base_locomotion_polygon_masculine.fbx \
  --expected-takes 171 \
  --blender /path/to/blender
```

既存出力を更新する場合だけ`--overwrite`を付けます。

### Canonical Template

既定では、安定したpath順で最初に見つかった52-bone FBXをcanonical static graphとして使用します。
再現性のためTemplateを固定したい場合は、sourceに含まれる52-bone FBXを明示します。

```bash
.../build_synty_multitake_fbx.sh \
  --source-dir /path/to/Polygon/Masculine \
  --template-fbx /path/to/Polygon/Masculine/Idle/A_Idle_Crouching_Masc.fbx \
  --output-fbx /path/to/processed/base_locomotion_polygon_masculine.fbx \
  --expected-takes 171
```

Template自身も`--source-dir`以下にあれば、通常の1 Takeとして出力へ含まれます。

### Strict Output Contract

- Source AnimationCurve objectとkey payloadをそのままcloneする
- 複数AnimationLayerと、そのLayer Weight curveを接続ごと保持する
- Animation object IDとcanonical boneへのconnectionだけを再割り当てする
- Armature object transform trackを生成しない
- Root移動を追加でBakeしない
- frame sampling、resampling、curve interpolation変更を行わない
- Armature / Skeleton / bone名をBlender Exporterで変更しない
- 出力は52 bones、source FBX数と同数のunique Takesを持つ

### Malformed Layer Weight Link

一部のSynty Idles FBXには、`Weight::AnimCurveNode`から、`Objects`内に存在しない
`AnimationCurve` IDを指すdangling `d|Weight` connectionがあります。これはcurve objectもkey payloadも
存在しないvendor export由来の壊れた参照です。

このWorkflowは、対象が`Weight::AnimCurveNode`で、実在するweight curveがなく、欠損リンクが正確に
1本だけの場合に限り、そのdangling connectionを出力から除外します。Weight node、AnimationLayer、
実在する全AnimationCurveはそのまま保持し、修復件数を
`repaired_dangling_weight_links`として報告します。その他のmissing object参照やstatic object trackは
従来どおり処理を中止します。

## Install into Godot

対象Godot Editorを閉じ、Project、FBX、3つの`res://`配置先を明示してdry-runします。

```bash
/path/to/game-pipeline-tools/workflows/synty-animation-to-godot/scripts/install_synty_animation_pack.sh \
  --project-dir /path/to/godot-project \
  --source-fbx /path/to/processed/base_locomotion_polygon_masculine.fbx \
  --model-path res://Assets/animations/origin/synty/base_locomotion_polygon_masculine.fbx \
  --bone-map-path res://Assets/bone_maps/synty.tres \
  --rest-pose-path res://Assets/rest_poses/synty.tres \
  --expected-takes 171 \
  --godot /path/to/godot \
  --dry-run
```

検証後に同じCommandから`--dry-run`を外して実行します。配置先に異なるファイルが存在する場合は
処理を中止します。意図した更新の場合だけ`--overwrite`を追加します。

Installは次を行います。

1. Multi-Take FBXを`--model-path`へ配置する
2. BoneMap原本を`--bone-map-path`へ配置する
3. ローカルREST pose原本を`--rest-pose-path`へ配置する
4. 既存`.fbx.import`を維持したままImport設定を更新し、Reimportする
5. Import結果のSkeleton、Take、trackと設定を検証する

既存ファイルと原本が同一の場合は再コピーしません。

## Godot Import Contract

対象`Skeleton3D`へ次を設定します。

```text
retarget/bone_map                      = Synty BoneMap
rest_pose/external_animation_library  = Synty REST AnimationLibrary
rest_pose/load_pose                   = 2
rest_pose/selected_animation          = RESET
animation/trimming                    = false
```

Validationは次を確認します。

- Import後のSkeletonが52 bones
- `Prop_L/R`が左右のHand boneをparentに持つ
- 指定したBoneMapとREST poseが設定済み
- `RESET`が選択済み
- Animation trimmingが無効
- 指定したTake数とImport animation数が一致
- object transform trackが0
- 存在しないboneを対象とするtrackが0
- final keyが`Animation.length`を超えない

対象FBXのUIDと既存AnimationLibraryのUIDは、このWorkflowが直接書き換えません。AnimationLibraryの
抽出やruntime rigへの登録は、利用側Projectの責務です。

## Repository Boundary

このWorkflowにはSyntyのsource FBX、生成したMulti-Take FBX、Project固有の`.fbx.import`や
AnimationLibraryを格納しません。入力と出力は毎回CLI引数で明示します。
