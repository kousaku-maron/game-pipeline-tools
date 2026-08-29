# Godot Tools

Godot Editor上のImport設定を、Headless CLIから変更するためのWorkflow非依存Toolを管理します。

## Configure Model Import

指定したFBXまたはGLBに含まれるすべての`Skeleton3D`へHumanoid用BoneMapと、任意の外部
REST pose AnimationLibraryを設定し、対象モデルをReimportします。

```bash
/path/to/game-pipeline-tools/tools/godot/scripts/configure_model_import.sh \
  --project-dir /path/to/godot-project \
  --model-path res://path/to/model.fbx \
  --bone-map-path res://path/to/bone_map.tres \
  --rest-pose-library-path res://path/to/rest_pose.tres \
  --rest-pose-animation RESET \
  --animation-trimming false
```

引数：

| 引数 | 必須 | 内容 |
| --- | --- | --- |
| `--project-dir` | 必須 | 直下に`project.godot`がある対象Project |
| `--model-path` | 必須 | Project内のFBXまたはGLBを示す`res://` Path |
| `--bone-map-path` | 必須 | Project内のBoneMapを示す`res://` Path |
| `--rest-pose-library-path` | 任意 | Rest Fixerで使用するAnimationLibraryの`res://` Path |
| `--rest-pose-animation` | 任意 | REST Library内のAnimation名。既定値は`RESET` |
| `--animation-trimming` | 任意 | Animation trimmingを`true`または`false`で明示設定 |
| `--godot` | 任意 | Godot 4 Editor実行ファイル |

このToolは配置先の推測、Resourceのコピー、対話的確認を行いません。指定するモデル、BoneMap、
REST pose AnimationLibraryを対象Projectの`res://`配下へ配置してから実行してください。

処理内容：

1. Project、モデル、BoneMap、任意のREST pose AnimationLibraryを検証する
2. BoneMapのProfileが`SkeletonProfileHumanoid`であることを検証する
3. Import済みSceneからすべての`Skeleton3D`を検出する
4. `.fbx.import`または`.glb.import`の`retarget/bone_map`へBoneMapを設定する
5. 指定時は外部REST pose、選択Animation、trimmingを設定する
6. Import設定を保存して対象モデルをReimportする

VRM用BoneMapは[VRM Skeleton Profile](../../resources/godot/skeleton_profiles/vrm/README.md)、
具体的な配置手順は
[Import VRM to Godot Workflow](../../workflows/import-vrm-to-godot/README.md)で管理します。

Synty用BoneMapとREST poseは
[Synty Polygon Skeleton Profile](../../resources/godot/skeleton_profiles/synty_polygon/README.md)、
Multi-Take FBXの生成と配置手順は
[Synty Animation to Godot Workflow](../../workflows/synty-animation-to-godot/README.md)で管理します。
