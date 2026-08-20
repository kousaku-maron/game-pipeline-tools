# Godot Pipeline Tools

Godot向けのImport設定スクリプトと、Importに使用する参照リソースを管理します。

## VRM GLBのImport

[`scripts/configure_model_import.sh`](scripts/configure_model_import.sh)は、Godotプロジェクト内のVRM GLBにVRM用BoneMapを設定し、ReimportするためのCLIスクリプトです。[`scripts/configure_model_import.gd`](scripts/configure_model_import.gd)は、ShellスクリプトからGodot Headless Editor上で実行されるバックエンドです。

この処理には、次のファイルが必要です。

- 対象Godotプロジェクト内に配置されたVRM形式のGLB
- 対象Godotプロジェクト内に配置されたVRM用BoneMap
- このリポジトリで管理しているVRM用BoneMapの原本 [`references/bone_maps/vrm.tres`](references/bone_maps/vrm.tres)

### `vrm.tres`の配置

リポジトリ内の `references/bone_maps/vrm.tres` は、各Godotプロジェクトへ配置するための参照リソースです。リポジトリ外にあるGodotプロジェクトから、このファイルをそのまま `--bone-map-path` に指定することはできません。

スクリプトを実行する前に、`vrm.tres` を対象Godotプロジェクトの `res://` 配下へ配置してください。配置先はプロジェクト構成によって異なるため、ツール側では決め打ちしません。

呼び出し側は、次の順序で配置を処理してください。

1. 対象Godotプロジェクト内にVRM用BoneMapが配置済みか確認する
2. 配置されていなければ、ユーザーに配置先を確認する
3. 指定された配置先へ `references/bone_maps/vrm.tres` をコピーする
4. 配置先に既存ファイルがある場合は、ユーザーの許可なく上書きしない
5. 配置後の `res://` パスを `--bone-map-path` に指定する

`configure_model_import.sh` と `configure_model_import.gd` は、配置先の推測、ファイルのコピー、対話的な確認を行いません。BoneMapが指定パスに存在しない場合は、エラー終了します。

## 実行方法

対象プロジェクト、GLB、配置済みBoneMapを明示してShellスクリプトを実行します。

```bash
/path/to/game-pipeline-tools/godot/scripts/configure_model_import.sh \
  --project-dir /path/to/godot-project \
  --model-path res://path/to/model.glb \
  --bone-map-path res://path/to/vrm.tres
```

Godot実行ファイルは、`--godot`、環境変数 `GODOT`、`PATH` 上の `godot` の優先順で解決されます。明示する場合は次のように指定します。

```bash
/path/to/game-pipeline-tools/godot/scripts/configure_model_import.sh \
  --project-dir /path/to/godot-project \
  --model-path res://path/to/model.glb \
  --bone-map-path res://path/to/vrm.tres \
  --godot /path/to/godot
```

### 引数

| 引数 | 必須 | 内容 |
| --- | --- | --- |
| `--project-dir` | 必須 | 対象Godotプロジェクトのディレクトリ。直下に `project.godot` が必要 |
| `--model-path` | 必須 | 対象Godotプロジェクト内にあるVRM GLBの `res://` パス |
| `--bone-map-path` | 必須 | 対象Godotプロジェクト内に配置した `vrm.tres` の `res://` パス |
| `--godot` | 任意 | Godot 4のEditor実行ファイル |

パスの大文字と小文字を含め、実際のGodotプロジェクト内のパスを正確に指定してください。Shellスクリプトは `project.godot`、GLB、BoneMapの存在を実行前に検証しますが、パスの補正や代替ファイルの探索は行いません。

## スクリプトが行う処理

1. GLBとBoneMapが対象Godotプロジェクト内に存在することを検証する
2. BoneMapのProfileが `SkeletonProfileHumanoid` であることを検証する
3. 初回はImport済み `PackedScene` からすべての `Skeleton3D` を検出する
4. 再実行時は `.glb.import` に保存された元のSkeleton設定キーを再利用する
5. 各 `Skeleton3D` の `retarget/bone_map` へBoneMapを設定する
6. `.glb.import` を保存する
7. 対象GLBをReimportする

処理が失敗した場合、スクリプトは0以外の終了コードを返します。

## 実行時の注意

- 対象GLBそのものは変更しませんが、対応する `.glb.import` は更新します
- 既存のImport設定を意図せず変更しないよう、対象GLBのパスを実行前に確認してください
- BoneMapをプロジェクト内へ配置しただけではGLBに適用されません。必ずスクリプトを実行してください
- Godot Editorによる初回Importが進行中の場合、完了まで待機してから設定とReimportを行います

## 実行後の確認

GodotのAdvanced Import Settingsで、次を確認してください。

- 対象の `Skeleton3D` にVRM用BoneMapが設定されている
- BoneMapのProfileが `SkeletonProfileHumanoid` になっている
- VRMの主要BoneがHumanoid Boneへマッピングされている
- ImportおよびReimport時にエラーが発生していない
