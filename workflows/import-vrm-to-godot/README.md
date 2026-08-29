# Import VRM to Godot

VRM形式のGLBをGodotへImportし、すべての`Skeleton3D`へVRM用Humanoid BoneMapを設定する
Workflowです。

## Components

- 汎用Tool:
  [`tools/godot/scripts/configure_model_import.sh`](../../tools/godot/scripts/configure_model_import.sh)
- VRM用BoneMap原本:
  [`resources/godot/skeleton_profiles/vrm/bone_map.tres`](../../resources/godot/skeleton_profiles/vrm/bone_map.tres)

## Requirements

- Godot 4 Project
- Projectの`res://`配下に配置したVRM形式のGLB
- Projectの`res://`配下に配置したVRM用BoneMap

このリポジトリ内の`bone_map.tres`を、リポジトリ外にあるGodot Projectから直接参照することは
できません。実行前に対象Projectへコピーします。

## Workflow

1. 対象Godot Project内にVRM用BoneMapが配置済みか確認する
2. 未配置なら配置先を決める
3. `resources/godot/skeleton_profiles/vrm/bone_map.tres`を指定先へコピーする
4. 同名ファイルが存在する場合は、確認なく上書きしない
5. VRM GLBとBoneMapの`res://` Pathを指定してToolを実行する

実行例：

```bash
/path/to/game-pipeline-tools/tools/godot/scripts/configure_model_import.sh \
  --project-dir /path/to/godot-project \
  --model-path res://path/to/model.glb \
  --bone-map-path res://path/to/vrm.tres
```

Godot実行ファイルは、`--godot`、環境変数`GODOT`、`PATH`上の`godot`の優先順で
解決されます。

```bash
/path/to/game-pipeline-tools/tools/godot/scripts/configure_model_import.sh \
  --project-dir /path/to/godot-project \
  --model-path res://path/to/model.glb \
  --bone-map-path res://path/to/vrm.tres \
  --godot /path/to/godot
```

Toolの引数とImport処理の詳細は[Godot Tools](../../tools/godot/README.md)を参照してください。

## Verification

GodotのAdvanced Import Settingsで次を確認します。

- 対象のすべての`Skeleton3D`にVRM用BoneMapが設定されている
- BoneMapのProfileが`SkeletonProfileHumanoid`になっている
- VRMの主要BoneがHumanoid BoneへMappingされている
- ImportとReimportでErrorが発生していない

対象GLB自体は変更されませんが、対応する`.glb.import`は更新されます。
