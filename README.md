# Game Pipeline Tools

ゲームアセットを制作ツールからゲームエンジンへ受け渡すための、パイプライン用スクリプトと参照リソースを管理します。

## ツール

- `blender/`: Blender向けのパイプラインツール
- `godot/`: Godot向けのImport設定スクリプトと参照リソース

VRM形式のGLBをGodotへImportし、Humanoid用BoneMapを設定する場合は、[Godot Pipeline Tools](godot/README.md)を参照してください。

Blend内のモデルをAnimationなしのゲーム向けGLBへ出力する場合は、`blender/scripts/export_model_glb.sh`を使用してください。

Elden RingのHKXアニメーションをBlenderとCascadeurで利用する場合は、[Blubber515 Animation Pipeline](blender/blubber515/README.md)を参照してください。

## Blubber515 / Elden Ring Animation Pipeline

Player Animation Repositories Collectionのloose HKXを、CascadeurへImport可能な
Multi-Take FBXへ変換します。

```text
HKX Directory
  -> create_hkx_action_blend
  -> create_cascy_action_blend
  -> export_cascy_multitake_fbx
  -> Cascadeur Import Animation
```

各処理の役割は以下のとおりです。

- `create_hkx_action_blend`: 指定ディレクトリ以下の全HKXをBlender Actionとして格納する
- `create_cascy_action_blend`: 全ActionをCascy SkeletonへRetargetする
- `export_cascy_multitake_fbx`: CascyのJoint IDと階層を維持したMulti-Take FBXを生成する

このPipelineには、Blender、Soulstruct、Cascadeur、および利用者が用意したElden Ring用
アニメーションデータが必要です。

## Third-party Assets and Dependencies

このリポジトリには、以下の第三者データや生成物を含めません。

- Elden Ringのゲームデータ
- HKX、ANIBND、DCXファイル
- Player Animation Repositories Collectionの配布ファイル
- Cascy参照FBX
- Pipelineで生成したBlend、FBX、Godot Import成果物

Player Animation Repositories Collectionは、[Nexus Mods](https://www.nexusmods.com/eldenring/mods/3027)から利用者が別途取得してください。

Elden Ring Animationは、アニメーション制作やゲーム開発を検討する際の参考として利用して
ください。

## 基本方針

- 入力元と出力先は呼び出し時に明示する
- ユーザーのGodotプロジェクト構成や配置先を推測しない
- 既存ファイルを確認なく上書きしない
- 参照リソースと、Godotプロジェクトへ配置したリソースを区別する
